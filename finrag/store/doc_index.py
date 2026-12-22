"""DB2 구축용 함수: 외부 문서(위키백과/PDF) 본문 -> 청킹 -> fin_docs 컬렉션 (F2005).

수집 파이프라인(검색어 추출 -> 후보 선별 -> 본문 수집)에서 문서 하나를 받을 때마다
index_document()를 호출하면 된다.

사용 예:
    from finrag.store.doc_index import index_document
    index_document(
        item_id="type:deposit",          # 상품 전용 문서면 상품 ID, 유형 공통 개념 문서면 "type:<유형>"
        doc_id="wiki_예금자_보호_제도",
        title="예금자 보호 제도",
        url="https://ko.wikipedia.org/wiki/예금자_보호_제도",
        text=본문,
        source_type="wikipedia",         # 또는 "pdf"
        related_title="정기예금",
        query="예금자 보호 한도",
    )
"""
from datetime import date

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from finrag import config
from finrag.store.chroma import count, get_store


def split_text(text: str) -> list[str]:
    """청크 크기/중복 길이는 config(설정)에서만 바꾼다."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
    )
    return splitter.split_text(text)


def index_document(
    *,
    item_id: str,
    doc_id: str,
    title: str,
    url: str,
    text: str,
    source_type: str,
    related_title: str = "",
    query: str = "",
    page: int = 0,
) -> int:
    """문서 1건을 청킹해서 색인하고 저장한 청크 수를 반환한다.

    청크 ID = "항목ID:문서ID:순번". 항목 ID가 앞에 붙기 때문에
    여러 항목이 같은 문서를 수집해도 서로 덮어쓰지 않고, 같은 항목·문서를 다시 색인하면 덮어쓰기만 된다.
    """
    chunks = split_text(text)
    today = date.today().isoformat()
    docs, ids = [], []
    for i, chunk in enumerate(chunks):
        docs.append(Document(
            page_content=chunk,
            metadata={
                "item_id": item_id,          # 검색 범위를 좁히는 필터 키 (빠지면 다른 항목 문서가 섞임)
                "doc_id": doc_id,
                "doc_title": title,
                "source_url": url,           # PDF면 파일명
                "page": page,                # PDF 쪽수 (위키는 0)
                "source_type": source_type,  # wikipedia / pdf (F2016: 근거에 출처 종류 표시)
                "related_title": related_title,
                "query": query,
                "collected_at": today,
            },
        ))
        ids.append(f"{item_id}:{doc_id}:{i}")

    store = get_store(config.DOCS_COLLECTION)
    store.add_documents(docs, ids=ids)  # upsert
    return len(chunks)


def docs_count() -> int:
    return count(get_store(config.DOCS_COLLECTION))
