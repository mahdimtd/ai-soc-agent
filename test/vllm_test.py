import os
import time

from langchain_core.messages import HumanMessage
from langchain_openai import ChatOpenAI

BASE_URL = os.getenv("VLLM_BASE_URL", "http://185.213.165.58:8000/v1")
MODEL_NAME = os.getenv("VLLM_MODEL", "fdtn-ai/Foundation-Sec-1.1-8B-Instruct")
API_KEY = os.getenv("VLLM_API_KEY", "dummy-key")
PROMPT = os.getenv("VLLM_PROMPT", "Reply with only one word: OK")
TIMEOUT_SECONDS = float(os.getenv("VLLM_TIMEOUT", "12"))


def main() -> int:
    llm = ChatOpenAI(
        model=MODEL_NAME,
        openai_api_base=BASE_URL,
        openai_api_key=API_KEY,
        temperature=0,
        request_timeout=TIMEOUT_SECONDS,
        max_retries=0,
    )

    start = time.time()
    try:
        response = llm.invoke([HumanMessage(content=PROMPT)])
        latency = time.time() - start
        print("STATUS: OK")
        print(f"MODEL: {MODEL_NAME}")
        print(f"BASE_URL: {BASE_URL}")
        print(f"LATENCY_SEC: {latency:.2f}")
        print(f"RESPONSE: {response.content}")
        return 0
    except Exception as exc:
        latency = time.time() - start
        print("STATUS: FAIL")
        print(f"MODEL: {MODEL_NAME}")
        print(f"BASE_URL: {BASE_URL}")
        print(f"LATENCY_SEC: {latency:.2f}")
        print(f"ERROR_TYPE: {type(exc).__name__}")
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
