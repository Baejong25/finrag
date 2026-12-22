"""GMS(OpenAI 호환) LLM 호출 헬퍼.

Chat Completions 방식을 먼저 시도하고 실패하면 Responses 방식으로 시도한다.
한 번 성공한 방식은 기억해서 이후에는 그 방식만 사용한다.
"""
import json
import re

from openai import OpenAI, OpenAIError

from finrag import config

_client = None
_method = None  # "chat" 또는 "responses"


def _get_client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=config.OPENAI_BASE_URL or None)
    return _client


def ask(prompt: str, system: str = "") -> str:
    """LLM에 질문하고 답변 텍스트를 돌려준다."""
    global _method
    if not config.CHAT_MODEL:
        raise RuntimeError(".env에 CHAT_MODEL이 없습니다. 사용할 채팅 모델명을 적어주세요.")

    client = _get_client()
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}
    ]

    errors = []
    for method in ([_method] if _method else ["chat", "responses"]):
        try:
            if method == "chat":
                res = client.chat.completions.create(model=config.CHAT_MODEL, messages=messages)
                text = res.choices[0].message.content
            else:
                kwargs = {"model": config.CHAT_MODEL, "input": prompt}
                if system:
                    kwargs["instructions"] = system
                text = client.responses.create(**kwargs).output_text
            _method = method
            return (text or "").strip()
        except OpenAIError as e:
            errors.append(f"{method}: {type(e).__name__}")
    # NF2004: 화면에는 내부 오류 추적을 노출하지 않으므로 요약만 남긴다
    raise RuntimeError("LLM 호출에 실패했습니다 (" + ", ".join(errors) + ")")


def parse_json_list(text: str) -> list:
    """LLM 출력에서 JSON 배열만 뽑아낸다. 파싱에 실패하면 빈 리스트."""
    text = re.sub(r"```(?:json)?", "", text or "")
    match = re.search(r"\[.*\]", text, re.S)
    if not match:
        return []
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return []
    return data if isinstance(data, list) else []
