"""ChromaDB 컬렉션 생성/조회. 두 컬렉션이 같은 DB 폴더(config.CHROMA_DIR)를 공유한다."""
from langchain_chroma import Chroma
from langchain_openai import OpenAIEmbeddings

from finrag import config


def get_embeddings() -> OpenAIEmbeddings:
    kwargs = {"model": config.EMBEDDING_MODEL}
    if config.OPENAI_BASE_URL:
        kwargs["base_url"] = config.OPENAI_BASE_URL
    return OpenAIEmbeddings(**kwargs)


def get_store(collection_name: str) -> Chroma:
    """컬렉션이 없으면 만들고, 있으면 그대로 연다 (앱 실행 시에도 이 함수로 열기만 하면 됨)."""
    return Chroma(
        collection_name=collection_name,
        embedding_function=get_embeddings(),
        persist_directory=config.CHROMA_DIR,
    )


def count(store: Chroma) -> int:
    """저장된 청크 수 (F2002: 색인 건수 확인, 화면 사이드바 표시용)."""
    return store._collection.count()
