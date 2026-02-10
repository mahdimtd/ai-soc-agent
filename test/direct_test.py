import requests
import time

start_time = time.time()

payload = {
    "model": "qwen2.5:32b-instruct",
    "prompt": "tell me about the last supper Mural story",
    "options": {
        "temperature": 0.8
    },
    "stream": False          # این خط را حتما اضافه کن
}

response = requests.post(
    "http://ai-model.aminraay.ir:11434/api/generate",
    json=payload,
    timeout=180
)

response.raise_for_status()  # اگر 4xx/5xx بود خطا بده

# Print raw response for debugging
print("Raw response:", repr(response.text[:400]))  # اول 400 کاراکتر رو ببین

result = response.json()
print(result["response"])

print(f"\nTime taken: {time.time() - start_time:.3f} seconds")