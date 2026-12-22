"""외부 문서 수집 단독 테스트: 검색어 추출 -> 위키백과 검색 -> 후보 선별 -> 본문 수집·색인(DB2).

사용법: python scripts/ingest_docs.py "상품명 일부" "질문"
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 루트의 finrag 패키지를 찾기 위해

from finrag import config  # noqa: E402
from finrag.products import find_product, load_products  # noqa: E402
from finrag.rag.ingest import ensure_docs  # noqa: E402
from finrag.store.doc_index import docs_count  # noqa: E402


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit('사용법: python scripts/ingest_docs.py "상품명 일부" "질문"')
    name, question = sys.argv[1], sys.argv[2]
    item = find_product(load_products(), name)
    if item is None:
        raise SystemExit(f"'{name}'이(가) 들어간 상품을 찾지 못했습니다.")
    print(f"선택한 상품: [{item['product_type']}] {item.get('kor_co_nm')} {item.get('fin_prdt_nm')}")
    print(f"질문: {question}\n")

    result = ensure_docs(item, question, on_progress=lambda m: print("  ·", m))

    print("\n검색어:", result["queries"])
    print("새로 수집한 검색어:", result["new_queries"] or "없음 (캐시 사용)")
    print("사용 가능한 문서:")
    for d in result["docs"]:
        print(f"  - {d['title']}  {d['url']}")
    print(f"\n{config.DOCS_COLLECTION} 저장된 청크 수: {docs_count()}")


if __name__ == "__main__":
    main()
