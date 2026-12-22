"""금융감독원 '금융상품 한눈에' OpenAPI 수집 스크립트 (건수 확인 + 원본 저장 + 상품 단위 병합).

사용법
1) pip install -r requirements.txt
2) 프로젝트 루트의 .env 파일에 FSS_API_KEY=발급받은키 를 적는다 (.env는 .gitignore에 포함)
3) python scripts/collect_fss.py
   -> data/raw/<유형>_<권역>_raw.json, data/products_merged.json 생성
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # 프로젝트 루트의 finrag 패키지를 찾기 위해

from finrag import config  # noqa: E402
from finrag.sources.fss import collect_all  # noqa: E402


def main():
    if not config.FSS_API_KEY:
        raise SystemExit("FSS_API_KEY가 없습니다. .env 파일을 확인하세요.")
    summary, all_products = collect_all()
    print("\n=== 수집 요약 (100건 확보 증빙용으로 캡처) ===")
    for k, v in summary.items():
        print(f"{k:>16}: {v}")
    print(f"{'전체 상품 수':>16}: {len(all_products)}")


if __name__ == "__main__":
    main()
