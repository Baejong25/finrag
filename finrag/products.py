"""금융상품 도메인 규칙: 상품 데이터 로드, 상품 ID, 검색 텍스트(F2001), 필터용 메타데이터.

도메인에 묶인 부분(필드 이름, 상품 유형)은 이 파일에 모은다 (NF2005).
상품 JSON의 필드명은 금감원 응답 기준(fin_prdt_nm, join_member 등)이다.
"""
import hashlib
import json

from finrag import config

# (JSON 필드명, 텍스트에 쓸 라벨). 없는 필드는 자동으로 건너뛴다.
FIELD_LABELS = [
    ("join_member", "가입대상"),
    ("join_way", "가입방법"),
    ("mtrt_int", "만기 후 이자율"),
    ("spcl_cnd", "우대조건"),
    ("join_deny", "가입제한"),
    ("max_limit", "최고한도"),
    ("etc_note", "기타 유의사항"),
    # 대출/연금 상품에서 쓰이는 필드
    ("rpay_type_nm", "상환방식"),
    ("lend_rate_type_nm", "금리방식"),
    ("erly_rpay_fee", "중도상환수수료"),
    ("dly_rate", "연체이자율"),
    ("loan_lmt", "대출한도"),
    ("loan_inci_expn", "대출부대비용"),
    ("pnsn_kind_nm", "연금종류"),
    ("prdt_type_nm", "상품유형"),
]

TYPE_NAMES = {
    "deposit": "정기예금",
    "saving": "적금",
    "annuity": "연금저축",
    "mortgage": "주택담보대출",
    "rent": "전세자금대출",
    "credit": "개인신용대출",
}


def load_products() -> list[dict]:
    """data/products_merged.json을 읽는다. 파일이 없거나 형식이 다르면 안내 메시지와 함께 예외를 낸다."""
    if not config.DATA_PATH.exists():
        raise FileNotFoundError(
            "상품 데이터가 없습니다. scripts/collect_fss.py를 실행해 data/products_merged.json을 준비하세요."
        )
    products = json.loads(config.DATA_PATH.read_text(encoding="utf-8"))
    if not isinstance(products, list):
        raise ValueError("상품 데이터 형식이 올바르지 않습니다.")
    return products


def find_product(products: list[dict], name: str) -> dict | None:
    """상품명에 name이 들어간 첫 상품 (CLI 테스트용)."""
    return next((p for p in products if name in p.get("fin_prdt_nm", "")), None)


def product_id(p: dict) -> str:
    """청크 ID = 상품 ID. 고정 규칙이라 재색인해도 덮어쓰기만 된다.

    같은 회사의 서로 다른 상품이 같은 상품 코드로 내려오는 경우가 있어서
    (예: 아이엠뱅크 마이너스한도대출 / 장기카드대출) 상품명 해시를 붙여 구분한다.
    """
    name_hash = hashlib.md5(p.get("fin_prdt_nm", "").encode("utf-8")).hexdigest()[:6]
    return f"{p['product_type']}:{p.get('fin_co_no')}:{p.get('fin_prdt_cd')}:{name_hash}"


def _option_line(o: dict) -> str:
    if "save_trm" in o:  # 예금/적금
        return (f"- {o.get('save_trm')}개월 ({o.get('intr_rate_type_nm', '')}): "
                f"기본 {o.get('intr_rate')}% / 최고 {o.get('intr_rate2')}%")
    if "lend_rate_min" in o:  # 대출
        return (f"- {o.get('rpay_type_nm', '')} {o.get('lend_rate_type_nm', '')}: "
                f"금리 {o.get('lend_rate_min')}% ~ {o.get('lend_rate_max')}%")
    return "- " + ", ".join(f"{k}={v}" for k, v in o.items() if v not in (None, ""))


def build_text(p: dict) -> str:
    """F2001: 사용자가 '무엇으로 상품을 찾을지'를 기준으로 속성을 한 텍스트로 묶는다."""
    type_name = TYPE_NAMES.get(p["product_type"], p["product_type"])
    lines = [f"[{type_name}] {p.get('kor_co_nm', '')} {p.get('fin_prdt_nm', '')}"]
    for key, label in FIELD_LABELS:
        value = p.get(key)
        if value not in (None, ""):
            lines.append(f"{label}: {str(value).strip()}")
    options = p.get("options", [])
    if options:
        lines.append("금리 정보:")
        lines += [_option_line(o) for o in options]
    lines.append(f"기준일: {p.get('collected_at', '')}")
    return "\n".join(lines)


def _max_rate(p: dict):
    rates = []
    for o in p.get("options", []):
        for key in ("intr_rate2", "lend_rate_max"):
            try:
                rates.append(float(o[key]))
            except (KeyError, TypeError, ValueError):
                pass
    return max(rates) if rates else None


def build_metadata(p: dict) -> dict:
    """필터링용 필드. Chroma는 str/int/float/bool만 허용하고 None은 안 된다."""
    meta = {
        "product_id": product_id(p),
        "product_type": p["product_type"],
        "company": p.get("kor_co_nm", ""),
        "product_name": p.get("fin_prdt_nm", ""),
        "collected_at": p.get("collected_at", ""),
        "source": "금융감독원 금융상품한눈에",
    }
    max_rate = _max_rate(p)
    if max_rate is not None:
        meta["max_rate"] = max_rate
    return meta
