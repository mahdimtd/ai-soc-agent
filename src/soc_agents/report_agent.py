# In the name of GOD
import os
# os.environ.pop('http_proxy', None)
# os.environ.pop('https_proxy', None)
# os.environ.pop('all_proxy', None)
# os.environ.pop('HTTP_PROXY', None)
# os.environ.pop('HTTPS_PROXY', None)
# os.environ.pop('ALL_PROXY', None)
# os.environ.pop('no_proxy', None)
# os.environ.pop('NO_PROXY', None)

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from dotenv import load_dotenv, find_dotenv
from typing import Optional
from src.utils.prompt_loader import load_prompt

load_dotenv(find_dotenv())

llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    temperature=0.0,
    base_url=os.getenv("Amin_RAAY_API_BASE"),
    keep_alive="1h",
)

class ReportAgent:
    def __init__(self):
        self.llm = llm
        try:
            self.system_prompt = load_prompt("report_agent_prompt.yaml")
        except Exception as e:
            raise RuntimeError(f"Failed to load report prompt: {str(e)}")

    def report(self, alert_json: str, elasticsearch_context: Optional[str] = None) -> str:
        """
        Generate a final human-readable report from alert data and optional Elasticsearch context.

        Args:
            alert_json: Raw alert data (usually JSON string).
            elasticsearch_context: Optional additional context from search.

        Returns:
            Formatted report as string (markdown or plain text).
        """
        if not alert_json or not alert_json.strip():
            return "No alert data provided - cannot generate report."

        input_content = f"Alert Data:\n{alert_json.strip()}"

        if elasticsearch_context and elasticsearch_context.strip():
            input_content += f"\n\n--- Additional Elasticsearch Context ---\n{elasticsearch_context.strip()}\n---------------------------------------"

        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=input_content)
        ]
#changed for live response print,if it does not work,use the old code
        try:
            full_response = ""
            
            print("\n--- Generating Report (Live) ---\n", flush=True)
            
            for chunk in self.llm.stream(messages):
                if chunk.content:
                    token = chunk.content
                    print(token, end="", flush=True)
                    full_response += token
            
            print("\n--- Report Finished ---\n", flush=True) 
            
            return full_response if full_response else "No report generated."
            
        except Exception as e:
            error_msg = f"Report generation failed: {str(e)}"
            print(error_msg)
            return error_msg