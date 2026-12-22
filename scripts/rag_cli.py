"""터미널에서 RAG 전체 흐름 시험: 외부 문서 수집(필요할 때만) -> 검색 -> 답변 -> 근거 표시.

사용법:
  python scripts/rag_cli.py "상품명 일부" "질문"
  python scripts/rag_cli.py "상품명 일부" "질문" --mmr        # MMR 검색으로 비교 (F2014)
  python scripts/rag_cli.py "상품명 일부" "질문" --no-collect  # 위키 수집 단계 건너뛰기
  python scripts/rag_cli.py --graph                           # 그래프 구조 출력 (검증 4.3용)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 루트의 finrag 패키지를 찾기 위해

from finrag import config  # noqa: E402
from finrag.products import find_product, load_products  # noqa: E402
from finrag.rag.graph import DISCLAIMER, build_graph  # noqa: E402
from finrag.rag.ingest import ensure_docs  # noqa: E402


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}

    graph = build_graph()
    if "--graph" in flags:
        print(graph.get_graph().draw_mermaid())  # retrieve -> generate 두 노드 구조
        return
    if len(args) < 2:
        raise SystemExit('사용법: python scripts/rag_cli.py "상품명 일부" "질문" [--mmr] [--no-collect]')
    if "--mmr" in flags:
        config.SEARCH_MODE = "mmr"

    name, question = args[0], args[1]
    item = find_product(load_products(), name)
    if item is None:
        raise SystemExit(f"'{name}'이(가) 들어간 상품을 찾지 못했습니다.")
    print(f"상품: [{item['product_type']}] {item.get('kor_co_nm')} {item.get('fin_prdt_nm')}")
    print(f"질문: {question}  (검색 방식: {config.SEARCH_MODE})\n")

    if "--no-collect" not in flags:
        ensure_docs(item, question, on_progress=lambda m: print("  ·", m))
        print()

    result = graph.invoke({"item": item, "question": question})

    print("=== 답변 ===")
    print(result["answer"])
    print("\n=== 답변에 사용한 근거 ===")
    for e in result["cited"]:
        print(f"[근거 {e['n']}] ({e['source']}) {e['title']} - {e['url']}")
    if result["notice"]:
        print("\n※", result["notice"])
    print("\n(검색된 전체 근거 수:", len(result["evidences"]), ")")
    print("\n※", DISCLAIMER)


if __name__ == "__main__":
    main()
