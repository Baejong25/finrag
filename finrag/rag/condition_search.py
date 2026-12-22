"""자연어 조건 기반 상품 탐색 (F2011).

DB1에서 같은 상품 유형의 후보를 의미 검색으로 모은 뒤, 프롬프트 4(조건 판정)로
상품 정보에 명시된 사실만으로 조건을 충족하는 상품을 최대 8개 고른다.
"""
import json

from langchain_chroma import Chroma

from finrag import config
from finrag.products import build_text, product_id
from finrag.rag.llm import ask
from finrag.rag.prompts import CONDITION_SYSTEM, build_condition_prompt


def select_condition_matches(raw: str, candidate_count: int) -> list[int]:
    """LLM 응답에서 후보 번호 목록을 읽고 형식(정수, 범위)을 검증한다. 중복은 제거한다."""
    response = raw.strip()
    if response.startswith("```") and response.endswith("```"):
        response = response.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    try:
        selected = json.loads(response)
    except json.JSONDecodeError as exc:
        raise RuntimeError("조건 검색 결과를 읽을 수 없습니다. 다시 시도해 주세요.") from exc
    if not isinstance(selected, list) or any(
        type(index) is not int or not 0 <= index < candidate_count for index in selected
    ):
        raise RuntimeError("조건 검색 결과 형식이 올바르지 않습니다. 다시 시도해 주세요.")
    return list(dict.fromkeys(selected))


def search_by_conditions(
    question: str, product_type: str, products: list[dict], meta_store: Chroma
) -> list[str]:
    """조건에 맞는 상품 ID 목록 (최대 8개). meta_store는 DB1(상품 메타데이터) 컬렉션."""
    docs = meta_store.similarity_search(
        question,
        k=max(config.TOP_K_META, 25),
        filter={"product_type": product_type},
    )
    items_by_id = {product_id(item): item for item in products}
    candidate_ids = []
    for doc in docs:
        pid = doc.metadata.get("product_id")
        if pid in items_by_id and pid not in candidate_ids:
            candidate_ids.append(pid)
    if not candidate_ids:
        return []

    candidates = [items_by_id[pid] for pid in candidate_ids]
    numbered = "\n\n".join(
        f"[{index}] {build_text(item)}" for index, item in enumerate(candidates)
    )
    raw = ask(build_condition_prompt(question, numbered), CONDITION_SYSTEM)
    indexes = select_condition_matches(raw, len(candidates))
    return [candidate_ids[index] for index in indexes[:8]]
