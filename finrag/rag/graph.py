"""RAG 파이프라인: LangGraph의 retrieve -> generate 두 노드 (F2006 ~ F2008).

retrieve: 선택한 상품의 메타데이터 청크는 검색 없이 항상 넣고, 외부 문서(DB2)는 질문과의 의미 유사도로 검색한다.
          두 결과를 병합하고 중복 청크를 제거해 근거 목록(근거 번호, 출처 유형 포함)을 만든다.
generate: 프롬프트 3으로 근거만 사용해 답하고, 답변 본문에 인용된 [근거 N]만 골라 화면에 보여줄 목록을 만든다.
"""
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from finrag import config
from finrag.products import build_text, product_id
from finrag.rag.llm import ask
from finrag.rag.prompts import ANSWER_SYSTEM, build_answer_prompt
from finrag.store.chroma import get_store

# F2012: 금융 도메인은 답변이 전문가 조언을 대신하지 않는다는 안내를 항상 표시한다
DISCLAIMER = (
    "본 서비스는 정보 제공 목적이며 전문가 상담을 대신하지 않습니다. "
    "금리와 조건은 기준일 이후 변경될 수 있으므로 가입 전 해당 금융회사에서 반드시 확인하세요."
)

SOURCE_LABELS = {"wikipedia": "위키백과", "pdf": "PDF"}


class RAGState(TypedDict, total=False):
    item: dict          # 선택한 상품
    question: str
    evidences: list     # [{"n", "source", "title", "url", "text"}]
    answer: str
    cited: list         # 답변에서 실제로 인용된 근거
    notice: str         # 인용된 근거가 없을 때의 안내


def _meta_evidence(item: dict, pid: str) -> dict:
    """선택한 상품의 메타데이터 청크 (DB1에서 ID로 바로 가져온다. 없으면 원본 JSON으로 만든다)."""
    got = get_store(config.META_COLLECTION).get(ids=[pid])
    docs = got.get("documents") or []
    text = docs[0] if docs else build_text(item)
    return {
        "n": 1,
        "source": "상품 메타데이터",
        "title": f"{item.get('kor_co_nm', '')} {item.get('fin_prdt_nm', '')}".strip(),
        "url": "금융감독원 금융상품한눈에 (finlife.fss.or.kr)",
        "text": text,
    }


def _search_docs(question: str, item_ids: list[str]) -> list:
    """DB2 검색. 선택한 상품과 그 상품 유형의 문서로 범위를 좁힌다 (다른 상품의 문서가 섞이지 않게)."""
    store = get_store(config.DOCS_COLLECTION)
    flt = {"item_id": {"$in": item_ids}}
    try:
        if config.SEARCH_MODE == "mmr":  # F2014: 넉넉히 가져온 뒤 다양성 기준으로 선별
            return store.max_marginal_relevance_search(
                question, k=config.TOP_K_DOCS, fetch_k=config.MMR_FETCH_K, filter=flt
            )
        return store.similarity_search(question, k=config.TOP_K_DOCS, filter=flt)
    except Exception:
        return []  # 색인이 비어 있는 경우 등. 근거 없음으로 처리한다


def retrieve(state: RAGState) -> dict:
    item, question = state["item"], state["question"]
    pid = product_id(item)

    evidences = [_meta_evidence(item, pid)]
    seen = set()
    for doc in _search_docs(question, [pid, f"type:{item['product_type']}"]):
        key = doc.page_content.strip()
        if key in seen:  # 중복 청크 제거
            continue
        seen.add(key)
        meta = doc.metadata
        evidences.append({
            "n": len(evidences) + 1,
            "source": SOURCE_LABELS.get(meta.get("source_type"), "외부 문서"),
            "title": meta.get("doc_title", ""),
            "url": meta.get("source_url", ""),
            "text": doc.page_content,
        })
    return {"evidences": evidences}


def _cited_numbers(answer: str) -> set[int]:
    """답변 본문의 [근거 3], [근거 1, 2] 같은 표기에서 번호를 찾는다."""
    numbers = set()
    for group in re.findall(r"\[근거\s*([\d,\s]+)\]", answer):
        numbers.update(int(n) for n in re.findall(r"\d+", group))
    return numbers


def generate(state: RAGState) -> dict:
    evidences = state["evidences"]
    answer = ask(build_answer_prompt(state["question"], evidences), ANSWER_SYSTEM)

    numbers = _cited_numbers(answer)
    cited = [e for e in evidences if e["n"] in numbers]  # 실제로 인용된 근거만 남긴다
    notice = "" if cited else "이 답변에는 인용된 근거가 없습니다. 내용을 그대로 믿지 말고 원문을 확인하세요."
    return {"answer": answer, "cited": cited, "notice": notice}


def build_graph():
    graph = StateGraph(RAGState)
    graph.add_node("retrieve", retrieve)
    graph.add_node("generate", generate)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "generate")
    graph.add_edge("generate", END)
    return graph.compile()
