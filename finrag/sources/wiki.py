"""한국어 위키백과 API 수집기 (검색 / 요약 / 본문).

NF2006: 호출 간격(WIKI_DELAY), 재시도, 연락처가 들어간 User-Agent를 지킨다.
"""
import time
from urllib.parse import quote

import requests

from finrag import config


def _headers() -> dict:
    if not config.WIKI_CONTACT:
        raise RuntimeError(
            ".env에 WIKI_CONTACT를 적어주세요 (이메일 또는 깃 저장소 주소). "
            "위키백과 API는 User-Agent에 연락처를 요구합니다."
        )
    return {"User-Agent": f"FinRagStudyBot/1.0 (SSAFY study project; {config.WIKI_CONTACT})"}


def _get(params: dict) -> dict:
    params = {**params, "format": "json", "formatversion": 2, "utf8": 1}
    last_error = None
    for attempt in range(3):
        try:
            time.sleep(config.WIKI_DELAY)  # 호출 간격
            res = requests.get(config.WIKI_API_URL, params=params, headers=_headers(), timeout=15)
            if res.status_code == 429 or res.status_code >= 500:
                raise requests.RequestException(f"status {res.status_code}")
            res.raise_for_status()
            return res.json()
        except requests.RequestException as e:
            last_error = e
            time.sleep(2 * (attempt + 1))  # 재시도 간격을 늘린다
    raise RuntimeError(f"위키백과 API 호출에 실패했습니다: {last_error}")


def search(query: str, limit: int | None = None) -> list[dict]:
    """검색어로 후보 문서를 찾는다. 반환: [{"pageid", "title"}, ...]"""
    data = _get({
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": limit or config.WIKI_SEARCH_LIMIT, "srnamespace": 0,
    })
    return [{"pageid": x["pageid"], "title": x["title"]} for x in data.get("query", {}).get("search", [])]


def summaries(pageids: list[int]) -> dict[int, str]:
    """후보 문서들의 도입부 요약(약 300자). 프롬프트 2에서 선별에 쓴다."""
    if not pageids:
        return {}
    data = _get({
        "action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1,
        "exchars": 300, "exlimit": len(pageids), "pageids": "|".join(map(str, pageids)),
    })
    return {p["pageid"]: (p.get("extract") or "").strip() for p in data.get("query", {}).get("pages", [])}


def fetch_fulltext(pageid: int) -> dict | None:
    """문서 본문과 원문 URL. 반환: {"pageid", "title", "url", "text"}"""
    data = _get({
        "action": "query", "prop": "extracts|info", "explaintext": 1,
        "inprop": "url", "pageids": pageid,
    })
    pages = data.get("query", {}).get("pages", [])
    if not pages or pages[0].get("missing"):
        return None
    p = pages[0]
    url = p.get("fullurl") or f"https://ko.wikipedia.org/wiki/{quote(p['title'].replace(' ', '_'))}"
    return {
        "pageid": pageid,
        "title": p["title"],
        "url": url,
        "text": (p.get("extract") or "").strip()[: config.WIKI_MAX_CHARS],
    }
