import os
from langfuse.langchain import CallbackHandler
from dotenv import load_dotenv

load_dotenv()

def get_langfuse_handler():
    """Initialize Langfuse callback handler"""
    handler = CallbackHandler(
        secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
        public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
        host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")
    )
    return handler