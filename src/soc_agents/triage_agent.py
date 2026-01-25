#In the name of GOD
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
from typing import TypedDict,Literal
from pydantic import BaseModel,Field
from src.soc_agents.langfuse_monitoring import get_langfuse_handler
from langchain_core.messages import HumanMessage,SystemMessage
from langchain_ollama import ChatOllama
from dotenv import load_dotenv

load_dotenv()

#output for first agent
#inja bayad khoroji monaseb baraye agent search bezarim
#ta ba hamon query bzane va nabayad kol alert to bedi behesh!
class Triage_Structure(BaseModel):
    "defining structured output for first agent"
    needs_query: bool = Field(
        description= "Whether this alert needs additional context from Elasticsearch"
    )
    reasoning: str = Field(
        description= "Brief explanation of the decisoin"
    )
    alert_type: str = Field(
        description="Type of alert (e.g., 'authentication', 'malware', 'network')"
    )
    
#welcome llm
llm = ChatOllama(
    model = "qwen2.5:32b-instruct",
    temperature=0.0,
    base_url = os.getenv("Amin_RAAY_API_BASE")   
    )

#bind structured output to agent
llm_with_structure = llm.with_structured_output(Triage_Structure)
  
class TriageAgent:
    def __init__(self):
        self.llm = llm_with_structure
        self.system_prompt = self._build_system_prompt()
#in prompt ride! bayad bakhsh NEEDS_QUERY ba bakhsh Examples edghame beshan.
#ezafe kardan tozih baray agent search va query
#hatman az Chain of Tought estefade kon ba mesal behesh bego.
    def _build_system_prompt(self) -> str:
        return """
You are a SOC alert routing specialist in SIEM environment.
Your job is to decide if an alert needs additional context from Elasticsearch
to reach a confident security assessment.

**Decision Rules:**

NEEDS_QUERY = TRUE when:
- Multiple failed login attempts (need to check user history)
- Brute force detection (need to see attack pattern)
- Unusual network activity (need baseline comparison)
- Suspicious process execution (need to check similar events)
- Data exfiltration alerts (need volume analysis)
- Anomaly detection (need historical context)
- The alert lacks sufficient or explicit information to confidently assess intent or impact
- Additional context could materially change the security conclusion
- A confident decision cannot be reached based solely on the provided alert data


NEEDS_QUERY = FALSE when:
- Known malware signature detected (alert is complete)
- Explicit policy violation with full details
- A Critical service stopped (if alert has all info)
- Certificate expiration warning
- A Clear rule-based detection with complete evidence
- The alert alone is sufficient to confidently assess security impact and intent
- Additional context would not materially change the security conclusion
- A confident decision can be reached based solely on the provided alert data



**Examples:**
The following examples are illustrative and simplified.
Real alerts contain many nested fields and metadata.
Do not rely on exact field names or structure.

Example 1 (Behavioral – process execution):
Alert describes obfuscated or encoded command execution where intent is unclear.
Decision: NEEDS_QUERY = TRUE
Reasoning: Obfuscation prevents confident assessment of intent without additional context.
Alert Type: process_execution

Example 2 (Self-contained – malware):
Alert confirms detection and remediation of a known malware with explicit indicators.
Decision: NEEDS_QUERY = FALSE
Reasoning: Alert provides complete and explicit evidence.
Alert Type: malware

Example 3 (Anomaly – network activity):
Alert indicates unusual outbound activity without baseline comparison.
Decision: NEEDS_QUERY = TRUE
Reasoning: Historical or baseline data is required to assess significance.
Alert Type: network


**Your Task:**
Analyze the given alert and return a structured decision.
"""    

    def triage(self,alert_json: str) -> Triage_Structure:
        """
        Route an alert to determine if it needs ES query
        
        Args:
            raw_alert: Alert in key-value format
            
        Returns:
            TriageStructure with needs_query, reasoning, and alert_type
        """
        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=f"Alert to Analyze:\n{alert_json}")
        ]
        decision = self.llm.invoke(messages)
        return decision
    

# aya niaze dar HumanMessage hatman begim "Alert to Analyze:" ?! fek konam beshe hazvesh kard.
# ba avaz kardan prompt va test kardan best practice peyda kon