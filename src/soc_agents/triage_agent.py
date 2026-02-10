# In the name of GOD
import os
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)

import json
from typing import Optional
from pydantic import BaseModel, Field
from langchain_ollama import OllamaLLM,ChatOllama
from dotenv import load_dotenv, find_dotenv
from src.utils.prompt_loader import load_prompt

load_dotenv(find_dotenv())

# Structured Output Model
class Triage_Structure(BaseModel):
    """Structured output for TriageAgent decision."""
    needs_query: bool = Field(
        description="Whether this alert needs additional context from Elasticsearch."
    )
    reasoning: str = Field(
        description="Brief explanation of the decision"
    )
    alert_type: str = Field(
        description="Type of alert (e.g., 'authentication', 'malware', 'network')"
    )
    query_instruction: Optional[str] = Field(
        default=None,
        description=(
            "ONLY populated when needs_query is TRUE. "
            "A self-contained, natural-language investigation guide for the next AI Agent. "
            "CRITICAL: The next agent has ZERO access to the original alert. "
            "This field must contain ALL context it needs: exact values, index patterns, "
            "time windows, and step-by-step query logic. "
            "Structure MUST follow the 3-key format: Index → Time → Logic."
        ),
    )

# LLM with OllamaLLM
llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    base_url=os.getenv("Amin_RAAY_API_BASE"),
    temperature=0.0,
    # num_predict=1024,
    # num_ctx=8192,
    # mirostat=0,
    # repeat_penalty=1.0,
    # format="json"
)

# TriageAgent
class TriageAgent:
    def __init__(self):
        self.llm = llm
        self.system_prompt = load_prompt("triage_agent_prompt.yaml")

    def triage(self, alert_json: str) -> Triage_Structure:
        """Analyze alert and decide if Elasticsearch query is needed.
        Args:
            alert_json: Raw alert (JSON string or text).
        Returns:
            Triage_Structure (needs_query, reasoning, alert_type, query_instruction).
        """
        # Get JSON schema
        schema = Triage_Structure.model_json_schema()
        
        # Create full prompt with schema
        full_prompt = f"""{self.system_prompt}

You MUST respond with ONLY valid JSON matching this exact schema:
{json.dumps(schema, indent=2)}

Alert to analyze:
{alert_json}

Respond with JSON only, no other text."""
        
        # Get response from LLM
        response = self.llm.invoke(full_prompt)
        
        # Parse JSON response
        parsed = json.loads(response)
        
        # Validate and return as Pydantic model
        return Triage_Structure(**parsed)