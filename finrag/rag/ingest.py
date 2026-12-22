"""외부 문서 수집 파이프라인 (F2003 ~ F2005, NF2002).

질문 -> [프롬프트 1] 검색어 추출 -> 위키백과 검색 -> [프롬프트 2] 후보 선별 -> 본문 수집 -> 청킹/색인(DB2)

앱에서는 ensure_docs(item, question, on_progress)를 호출한다.
단독 테스트: python scripts/ingest_docs.py "상품명 일부" "질문"
"""
import json

from finrag import config
from finrag.products import TYPE_NAMES
from finrag.rag.llm import ask, parse_json_list
from finrag.rag.prompts import QUERY_SYSTEM, SELECT_SYSTEM, build_query_prompt, build_select_prompt
from finrag.sources import wiki
from finrag.store.doc_index import index_document

# 선택한 항목 자체를 다룬 문서: 상품 유형의 기본 개념 문서는 선별·길이 규칙보다 우선해 항상 색인한다 (F2004)
BASE_QUERIES = {
    "deposit": "정기예금",
    "saving": "적금",
    "annuity": "연금저축",
    "mortgage": "주택담보대출",
    "rent": "전세자금대출",
    "credit": "신용대출",
}


# ---- 수집 캐시 (NF2002) ----------------------------------------------------
def _load_cache() -> dict:
    if config.CACHE_PATH.exists():
        return json.loads(config.CACHE_PATH.read_text(encoding="utf-8"))
    return {"queries": {}, "indexed": [], "docs": {}}


def _save_cache(cache: dict) -> None:
    config.CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
    config.CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")


# ---- 프롬프트 1 / 2 ----------------------------------------------------------
def extract_queries(item: dict, question: str) -> list[str]:
    type_name = TYPE_NAMES.get(item["product_type"], item["product_type"])
    item_desc = f"{type_name} / {item.get('kor_co_nm', '')} {item.get('fin_prdt_nm', '')}"
    raw = ask(build_query_prompt(item_desc, question), QUERY_SYSTEM)
    queries = [str(q).strip() for q in parse_json_list(raw) if str(q).strip()]
    return queries[:4]


def select_candidates(question: str, candidates: list[dict]) -> list[int]:
    """후보 중 색인할 문서의 pageid 목록. 파싱 실패 시 앞의 2개를 쓴다."""
    if not candidates:
        return []
    raw = ask(build_select_prompt(question, candidates, config.WIKI_MAX_SELECT), SELECT_SYSTEM)
    picked = [i for i in parse_json_list(raw) if isinstance(i, int) and 0 <= i < len(candidates)]
    if not picked and "[]" not in raw.replace(" ", ""):
        picked = list(range(min(2, len(candidates))))  # 형식이 깨진 경우의 안전장치
    return [candidates[i]["pageid"] for i in picked[: config.WIKI_MAX_SELECT]]


# ---- 메인 --------------------------------------------------------------------
def ensure_docs(item: dict, question: str, on_progress=None) -> dict:
    """질문에 필요한 위키 문서를 수집·색인한다. 이미 수집한 검색어는 다시 수집하지 않는다.

    반환: {"queries": 전체 검색어, "new_queries": 새로 수집한 검색어,
           "docs": [{"doc_id", "title", "url"}...], "skipped": 전부 캐시였는지}
    """
    def say(msg: str) -> None:
        if on_progress:
            on_progress(msg)

    ptype = item["product_type"]
    type_name = TYPE_NAMES.get(ptype, ptype)
    item_id = f"type:{ptype}"  # 위키 개념 문서는 상품 유형 단위로 연결한다
    cache = _load_cache()

    say("검색어를 추출하는 중...")
    base = BASE_QUERIES.get(ptype)
    queries = ([base] if base else []) + [q for q in extract_queries(item, question) if q != base]
    new_queries = [q for q in queries if f"{item_id}|{q}" not in cache["queries"]]

    if not new_queries:
        say("이미 수집한 검색어입니다. 새로 수집하지 않고 기존 문서를 사용합니다.")
        docs = {d["doc_id"]: d for q in queries for d in cache["queries"][f"{item_id}|{q}"]}
        return {"queries": queries, "new_queries": [], "docs": list(docs.values()), "skipped": True}

    # 1) 검색 -> 후보 모으기
    pool: dict[int, dict] = {}
    mandatory: set[int] = set()
    for q in new_queries:
        say(f"위키백과에서 '{q}' 검색 중...")
        for rank, r in enumerate(wiki.search(q)):
            pool.setdefault(r["pageid"], {**r, "query": q})
            if q == base and rank == 0:
                mandatory.add(r["pageid"])  # 항목 자체를 다룬 문서는 선별 없이 포함

    # 2) 프롬프트 2: 제목+요약만 보고 색인할 문서 선별
    say("후보 문서를 선별하는 중...")
    optional_ids = [pid for pid in pool if pid not in mandatory]
    sums = wiki.summaries(optional_ids)
    candidates = [{"pageid": pid, "title": pool[pid]["title"], "summary": sums.get(pid, "")} for pid in optional_ids]
    final_ids = list(mandatory) + select_candidates(question, candidates)

    # 3) 본문 수집 -> 청킹 -> DB2 색인
    per_query: dict[str, list[dict]] = {q: [] for q in new_queries}
    for pid in final_ids:
        doc_id = f"wiki_{pid}"
        key = f"{item_id}|{doc_id}"
        q = pool[pid]["query"]
        if key in cache["indexed"]:
            per_query[q].append(cache["docs"][doc_id])
            continue
        say(f"문서 수집·색인 중: {pool[pid]['title']}")
        doc = wiki.fetch_fulltext(pid)
        if not doc or (len(doc["text"]) < 100 and pid not in mandatory):
            continue
        index_document(
            item_id=item_id, doc_id=doc_id, title=doc["title"], url=doc["url"], text=doc["text"],
            source_type="wikipedia", related_title=type_name, query=q,
        )
        info = {"doc_id": doc_id, "title": doc["title"], "url": doc["url"]}
        cache["indexed"].append(key)
        cache["docs"][doc_id] = info
        per_query[q].append(info)

    # 4) 검색어 기록 (결과가 0건이어도 다시 수집하지 않도록 남긴다)
    for q, docs in per_query.items():
        cache["queries"][f"{item_id}|{q}"] = docs
    _save_cache(cache)

    all_docs = {d["doc_id"]: d for q in queries for d in cache["queries"].get(f"{item_id}|{q}", [])}
    say("문서 수집이 끝났습니다.")
    return {"queries": queries, "new_queries": new_queries, "docs": list(all_docs.values()), "skipped": False}
