"""GMS에서 채팅/생성 모델이 호출되는지 확인. 실행: python scripts/test_llm.py
프로젝트 루트의 .env에 CHAT_MODEL=사이트에서 확인한 모델명 을 적어두면 그 값을 쓴다."""
import os

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

load_dotenv()
model = os.getenv("CHAT_MODEL", "")
base_url = os.getenv("OPENAI_BASE_URL") or None
if not model:
    raise SystemExit(".env에 CHAT_MODEL=모델명 을 먼저 적어주세요.")

client = OpenAI(base_url=base_url)
print(f"base_url: {base_url}\nmodel: {model}\n")

# 1) Chat Completions 방식 (LangChain ChatOpenAI 기본)
try:
    res = client.chat.completions.create(
        model=model, messages=[{"role": "user", "content": "한 문장으로 인사해줘."}]
    )
    print("[성공] chat.completions:", res.choices[0].message.content)
except OpenAIError as e:
    print(f"[실패] chat.completions: {type(e).__name__} - {str(e)[:200]}")

# 2) Responses 방식 (GMS 안내 주소가 /responses 였던 경우)
try:
    res = client.responses.create(model=model, input="한 문장으로 인사해줘.")
    print("[성공] responses:", res.output_text)
except OpenAIError as e:
    print(f"[실패] responses: {type(e).__name__} - {str(e)[:200]}")
