"""금융감독원 '금융상품 한눈에' OpenAPI 수집 (건수 확인 + 원본 저장 + 상품 단위 병합).

실행은 scripts/collect_fss.py에서 한다.

주의: 엔드포인트 이름, 권역 코드(topFinGrpNo), 응답 필드명은 금감원 OpenAPI 명세 페이지에서
      한 번 더 확인하세요. 응답 구조가 다르면 아래 PRODUCT_TYPES / merge_products만 고치면 됩니다.
"""
import json
import time
from collections import defaultdict
from datetime import date

import requests

from finrag import config

BASE_URL = "https://finlife.fss.or.kr/finlifeapi"

# 상품 유형 -> (엔드포인트, 시도할 권역 코드 목록)
# 020000 은행 / 030300 저축은행 / 030200 여신전문 / 050000 보험 / 060000 금융투자
PRODUCT_TYPES = {
    "deposit": ("depositProductsSearch", ["020000", "030300"]),
    "saving": ("savingProductsSearch", ["020000", "030300"]),
    "annuity": ("annuitySavingProductsSearch", ["020000", "050000", "060000"]),
    "mortgage": ("mortgageLoanProductsSearch", ["020000", "030300", "050000"]),
    "rent": ("rentHouseLoanProductsSearch", ["020000", "050000"]),
    "credit": ("creditLoanProductsSearch", ["020000", "030300"]),
}


def fetch_page(endpoint: str, group: str, page: int) -> dict:
    url = f"{BASE_URL}/{endpoint}.json"
    params = {"auth": config.FSS_API_KEY, "topFinGrpNo": group, "pageNo": page}
    for attempt in range(3):  # 간단한 재시도
        try:
            resp = requests.get(url, params=params, timeout=10)
            resp.raise_for_status()
            return resp.json().get("result", {})
        except requests.RequestException as e:
            print(f"  재시도 {attempt + 1}/3: {e}")
            time.sleep(1.5)
    return {}


def fetch_all(endpoint: str, group: str) -> dict:
    """한 유형·권역의 모든 페이지를 모아 baseList/optionList로 반환."""
    first = fetch_page(endpoint, group, 1)
    if not first or first.get("err_cd") not in (None, "000"):
        print(f"  건너뜀 ({endpoint}, {group}): {first.get('err_msg') if first else '응답 없음'}")
        return {"total_count": 0, "baseList": [], "optionList": []}

    total = int(first.get("total_count", 0) or 0)
    max_page = int(first.get("max_page_no", 1) or 1)
    base, option = list(first.get("baseList", [])), list(first.get("optionList", []))

    for page in range(2, max_page + 1):
        time.sleep(0.3)  # 서버 부담 줄이기
        data = fetch_page(endpoint, group, page)
        base += data.get("baseList", [])
        option += data.get("optionList", [])
    return {"total_count": total, "baseList": base, "optionList": option}


def merge_products(base_list: list, option_list: list) -> list:
    """상품 1건 = base 1행 + 해당 상품의 option 여러 행 (회사코드+상품코드로 연결)."""
    options = defaultdict(list)
    for opt in option_list:
        options[(opt.get("fin_co_no"), opt.get("fin_prdt_cd"))].append(opt)
    products = []
    for b in base_list:
        key = (b.get("fin_co_no"), b.get("fin_prdt_cd"))
        products.append({**b, "options": options.get(key, [])})
    return products


def collect_all() -> tuple[dict, list]:
    """모든 유형·권역을 수집해 원본(data/raw)과 병합본(data/products_merged.json)을 저장한다.

    반환: (유형/권역별 건수 요약, 전체 상품 목록)
    """
    config.RAW_DIR.mkdir(parents=True, exist_ok=True)
    today = date.today().isoformat()

    summary, all_products = {}, []
    for ptype, (endpoint, groups) in PRODUCT_TYPES.items():
        for group in groups:
            print(f"[{ptype}] 권역 {group} 수집 중...")
            result = fetch_all(endpoint, group)
            (config.RAW_DIR / f"{ptype}_{group}_raw.json").write_text(
                json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            products = merge_products(result["baseList"], result["optionList"])
            for p in products:
                p.update({"product_type": ptype, "group_code": group, "collected_at": today})
            all_products += products
            summary[f"{ptype}/{group}"] = {
                "total_count(API)": result["total_count"],
                "상품 수(병합 후)": len(products),
            }

    config.DATA_PATH.write_text(
        json.dumps(all_products, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return summary, all_products
