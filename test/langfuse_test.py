import requests
import os


try:
    print("Testing connection to Langfuse...")
    response = requests.get("https://cloud.langfuse.com", timeout=10)
    print(f"Status Code: {response.status_code}")
    print("Connection OK")
except Exception as e:
    print(f"Connection Failed: {e}")