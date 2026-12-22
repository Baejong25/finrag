"""FinRAG: 금융상품 근거 기반 질의응답 RAG 서비스.

패키지 구성
- config.py        경로, 컬렉션 이름, 청킹·검색·API 설정
- products.py      금융상품 도메인 규칙 (유형명, 필드 라벨, 상품 ID, 검색 텍스트, 메타데이터)
- sources/         외부 데이터 수집 (금융감독원 Open API, 한국어 위키백과 API)
- store/           Vector DB (Chroma 연결, 상품 색인 DB1, 외부 문서 색인 DB2)
- rag/             LLM 호출, 프롬프트, 문서 수집 파이프라인, LangGraph 그래프, 조건 탐색
"""
