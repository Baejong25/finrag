"""DB1 구축: data/products_merged.json -> 상품 1건당 1개 텍스트 -> 임베딩 -> fin_product_meta 컬렉션 (F2002).

실행은 scripts/index_meta.py에서 한다.
같은 명령을 여러 번 실행해도 상품 ID가 고정이라 덮어쓰기(upsert)만 일어나고 건수는 늘지 않는다.
"""
from langchain_core.documents import Document

from finrag import config
from finrag.products import build_metadata, build_text, load_products, product_id
from finrag.store.chroma import count, get_store


def index_products(reset: bool = False, batch_size: int = 100) -> int:
    """상품 메타데이터를 색인하고 컬렉션의 청크 수를 반환한다. reset이면 컬렉션을 비운 뒤 다시 만든다."""
    products = load_products()
    print(f"로드한 상품 수: {len(products)}")

    # 같은 ID가 두 번 나오면 마지막 것만 남긴다 (여러 권역에서 중복 응답 방지)
    unique = {product_id(p): p for p in products}
    if len(unique) != len(products):
        print(f"중복 제거: {len(products)} -> {len(unique)}")

    docs, ids = [], []
    for pid, p in unique.items():
        docs.append(Document(page_content=build_text(p), metadata=build_metadata(p)))
        ids.append(pid)

    print("[확인용] 색인 텍스트 1건 예시:\n" + docs[0].page_content + "\n")

    store = get_store(config.META_COLLECTION)
    if reset:
        # 상품 ID 규칙을 바꾼 뒤에는 옛 ID의 청크가 남아 건수가 늘어나므로, 컬렉션을 비우고 다시 만든다.
        store.delete_collection()
        store = get_store(config.META_COLLECTION)
        print(f"{config.META_COLLECTION} 컬렉션을 초기화했습니다.")

    for i in range(0, len(docs), batch_size):
        store.add_documents(docs[i:i + batch_size], ids=ids[i:i + batch_size])  # upsert
        print(f"  색인 {min(i + batch_size, len(docs))}/{len(docs)}")

    total = count(store)
    print(f"\n{config.META_COLLECTION} 저장된 청크 수: {total} (로드 {len(unique)}건과 일치해야 함)")
    return total
