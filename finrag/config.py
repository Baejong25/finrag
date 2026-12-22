"""프로젝트 공통 설정. 경로, 컬렉션 이름, 청킹/검색 값은 코드가 아니라 여기(또는 .env)에서만 바꾼다."""
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

# 프로젝트 루트 (이 파일은 finrag/ 안에 있다)
BASE_DIR = Path(__file__).resolve().parent.parent

# 입력 데이터 (scripts/collect_fss.py 결과)
DATA_PATH = BASE_DIR / "data" / "products_merged.json"
RAW_DIR = BASE_DIR / "data" / "raw"   # 금감원 API 원본 응답 (유형·권역별)

# 이미 수집·색인한 검색어 기록 (NF2002: 같은 검색어는 다시 수집하지 않는다)
CACHE_PATH = BASE_DIR / "data" / "collected_cache.json"

# Vector DB 저장 위치와 컬렉션 이름
CHROMA_DIR = str(BASE_DIR / "chroma_db")
META_COLLECTION = "fin_product_meta"   # DB1: 상품 메타데이터 (상품 1건 = 1청크)
DOCS_COLLECTION = "fin_docs"           # DB2: 외부 문서 근거 (위키백과/PDF 청크)

# 금융감독원 '금융상품 한눈에' Open API (데이터 재수집 시에만 필요)
FSS_API_KEY = os.getenv("FSS_API_KEY", "")

# 임베딩 (키는 OPENAI_API_KEY 환경변수에서 읽힘. GMS 등 프록시를 쓰면 OPENAI_BASE_URL 지정)
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "")

# 채팅/생성 모델 (프롬프트 1~4에 사용). 임베딩 모델과는 다른 모델이다.
CHAT_MODEL = os.getenv("CHAT_MODEL", "")

# 청킹 설정 (F2005: 코드가 아니라 설정으로 조정)
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1000"))
CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "200"))

# 검색 설정 (F2006, F2014)
TOP_K_META = int(os.getenv("TOP_K_META", "5"))
TOP_K_DOCS = int(os.getenv("TOP_K_DOCS", "5"))
SEARCH_MODE = os.getenv("SEARCH_MODE", "similarity")      # similarity 또는 mmr (F2014)
MMR_FETCH_K = int(os.getenv("MMR_FETCH_K", "20"))         # MMR에서 먼저 넉넉히 가져올 후보 수

# 한국어 위키백과 수집 설정 (NF2006: 호출 간격, 재시도, 연락처가 들어간 User-Agent)
WIKI_API_URL = "https://ko.wikipedia.org/w/api.php"
WIKI_CONTACT = os.getenv("WIKI_CONTACT", "")        # 이메일 또는 깃 저장소 주소 (필수, .env에 직접 적기)
WIKI_DELAY = float(os.getenv("WIKI_DELAY", "1.0"))  # 호출 간격(초)
WIKI_SEARCH_LIMIT = int(os.getenv("WIKI_SEARCH_LIMIT", "3"))  # 검색어당 후보 수
WIKI_MAX_SELECT = int(os.getenv("WIKI_MAX_SELECT", "3"))      # 프롬프트 2가 고를 최대 문서 수
WIKI_MAX_CHARS = int(os.getenv("WIKI_MAX_CHARS", "15000"))    # 문서 1건당 최대 본문 길이
