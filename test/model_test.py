import requests

# Point to the specific API endpoint for generation
url = "http://ai-model.aminraay.ir:11434/api/generate"

payload = {
    "model": "qwen2.5:32b-instruct",
    "prompt": "where is the capital of iran?", 
    "stream": False 
}

# Use POST instead of GET
response = requests.post(url, json=payload)

print(f"Response Status Code: {response.status_code}")

if response.status_code == 200:
    # The response comes as JSON, parse it to get the text
    response_data = response.json()
    print("Server responded with:", response_data.get("response"))
else:
    print(f"Problem: {response.status_code}")
    print("Error details:", response.text)