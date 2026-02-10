import os
import time
from langchain_ollama import ChatOllama

# Remove any proxy environment variables
for var in ['http_proxy', 'https_proxy', 'all_proxy', 'HTTP_PROXY', 
            'HTTPS_PROXY', 'ALL_PROXY', 'no_proxy', 'NO_PROXY']:
    os.environ.pop(var, None)

# Initialize the model
llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    base_url="http://ai-model.aminraay.ir:11434",    # without /v1
    temperature=0.8,
    # api_key="ollama" is not needed → ChatOllama ignores it anyway
)

# Prepare messages (ChatOllama accepts list of messages)
messages = [
    {"role": "system", "content": "You are a helpful assistant."},
    {"role": "user", "content": "tell me about the last supper Mural story"}
]

start_time = time.time()

# Get response
response = llm.invoke(messages)

end_time = time.time()

# Print result
print(response.content)
print(f"\nTime taken: {end_time - start_time:.2f} seconds")