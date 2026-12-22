"""DB1 색인: data/products_merged.json -> 상품 1건당 1청크 -> fin_product_meta 컬렉션.

실행: python scripts/index_meta.py            (기존 DB 위에 덮어쓰기)
      python scripts/index_meta.py --reset    (컬렉션을 지우고 처음부터 다시 색인)
같은 명령을 여러 번 실행해도 상품 ID가 고정이라 덮어쓰기(upsert)만 일어나고 건수는 늘지 않는다.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 루트의 finrag 패키지를 찾기 위해

from finrag.store.product_index import index_products  # noqa: E402


def main():
    index_products(reset="--reset" in sys.argv)


if __name__ == "__main__":
    main()
