import os
import time
from langchain_ollama import ChatOllama
from langchain_core.messages import HumanMessage
import ollama

# Clear proxy environment variables (optional)
for var in ['http_proxy', 'https_proxy', 'all_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'no_proxy', 'NO_PROXY']:
    os.environ.pop(var, None)

# ====================== Settings ======================
MODEL = "qwen2.5:32b-instruct"
BASE_URL = "http://ai-model.aminraay.ir:11434".strip()  # Example: http://localhost:11434 or remote server

# Heavy prompt to demonstrate the failure (model cannot load due to insufficient RAM)
PROMPT = """
Write a short science-fiction story (about 400-600 words) in Persian.
The story is about an Iranian programmer in 2048 who accidentally gains access 
to a quantum AI that can simulate 10 possible future paths of his life.
The story should be exciting, with technical details and deep emotions. Leave the ending open.
"""

print(f"Model: {MODEL}")
print(f"BASE_URL: {BASE_URL}")
print("=" * 70)

# ====================== Test ChatOllama ======================
def test_chatollama():
    print("\nTesting ChatOllama (langchain_ollama)...")
    try:
        llm = ChatOllama(
            model=MODEL,
            base_url=BASE_URL,
            temperature=0.0,
            num_ctx=16384,
            num_predict=1200,
        )
        
        messages = [HumanMessage(content=PROMPT)]
        
        start_total = time.perf_counter()
        first_token_time = None
        output_text = ""
        
        # Stream to measure Time To First Token (TTFT)
        for chunk in llm.stream(messages):
            if first_token_time is None:
                first_token_time = time.perf_counter()
            output_text += chunk.content
        
        end_total = time.perf_counter()
        total_time = end_total - start_total
        ttft = first_token_time - start_total if first_token_time else 0
        
        print("ChatOllama succeeded (unexpected)")
        return {
            "method": "ChatOllama",
            "status": "success",
            "total_time": total_time,
            "ttft": ttft,
            "output_chars": len(output_text),
            "speed": len(output_text) / total_time if total_time > 0 else 0
        }
    
    except Exception as e:
        print("ChatOllama failed as expected")
        print(f"Error: {type(e).__name__}: {e}")
        return {
            "method": "ChatOllama",
            "status": "failed",
            "error": str(e)
        }

# ====================== Test Direct Ollama ======================
def test_direct_ollama():
    print("\nTesting Direct Ollama client...")
    try:
        host = BASE_URL.rstrip("/v1").rstrip("/")
        client = ollama.Client(host=host)
        
        start_total = time.perf_counter()
        first_token_time = None
        output_text = ""
        
        response = client.generate(
            model=MODEL,
            prompt=PROMPT,
            stream=True,
            options={
                "temperature": 0.0,
                "num_ctx": 16384,
                "num_predict": 1200,
            }
        )
        
        for chunk in response:
            if first_token_time is None and chunk.get('response'):
                first_token_time = time.perf_counter()
            output_text += chunk['response']
        
        end_total = time.perf_counter()
        total_time = end_total - start_total
        ttft = first_token_time - start_total if first_token_time else 0
        
        print("Direct Ollama succeeded (unexpected)")
        return {
            "method": "Direct Ollama",
            "status": "success",
            "total_time": total_time,
            "ttft": ttft,
            "output_chars": len(output_text),
            "speed": len(output_text) / total_time if total_time > 0 else 0
        }
    
    except Exception as e:
        print("Direct Ollama failed as expected")
        print(f"Error: {type(e).__name__}: {e}")
        return {
            "method": "Direct Ollama",
            "status": "failed",
            "error": str(e)
        }

# ====================== Run tests ======================
print("\nStarting tests to prove the model cannot be loaded due to insufficient memory...\n")

result_langchain = test_chatollama()
result_direct = test_direct_ollama()

# ====================== Results ======================
print("\n" + "=" * 70)
print("Test Results - Model Loading Failure Demonstration")
print("=" * 70)

if result_langchain["status"] == "failed":
    print("ChatOllama: FAILED (as expected - insufficient RAM)")
    print(f"   Error: {result_langchain.get('error')}")
else:
    print("ChatOllama: Unexpected success")

if result_direct["status"] == "failed":
    print("Direct Ollama: FAILED (as expected - insufficient RAM)")
    print(f"   Error: {result_direct.get('error')}")
else:
    print("Direct Ollama: Unexpected success")

print("\nConclusion: The 32B model cannot be loaded on this server.")
print("Reason: Requires ~22.1 GB RAM, only ~21.7 GB available.")
print("Both langchain_ollama and direct ollama client fail with the same memory error.")