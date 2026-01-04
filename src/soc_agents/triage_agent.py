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
from langchain_core.messages import HumanMessage,SystemMessage
from langchain_ollama import ChatOllama
from dotenv import load_dotenv

load_dotenv()

#output for first agent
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
            alert_json: Alert in JSON string format
            
        Returns:
            RouterDecision with needs_query, reasoning, and alert_type
        """
        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=f"Alert to Analyze:\n{alert_json}")
        ]
        decision = self.llm.invoke(messages)
        return decision


# Test function
def test_router():
    router = TriageAgent()
    
    # Test case 1: Needs query
    test_alert_1 = json.dumps({
        "rule": "Brute Force Detection",
        "user": "admin",
        "failed_attempts": 20,
        "source_ip": "192.168.1.100",
        "timestamp": "2025-01-04T10:30:00Z"
    })
    
    print("=" * 70)
    print("Test 1: Brute Force Alert")
    print("=" * 70)
    result_1 = router.triage(test_alert_1)
    print(f"Needs Query: {result_1.needs_query}")
    print(f"Alert Type: {result_1.alert_type}")
    print(f"Reasoning: {result_1.reasoning}")
    print()
    
    # Test case 2: No query needed
    test_alert_2 = json.dumps({
        "rule": "Malware Detected",
        "file_name": "malicious.exe",
        "file_hash": "5d41402abc4b2a76b9719d911017c592",
        "signature": "Trojan.Win32.Generic",
        "action_taken": "File quarantined",
        "detection_time": "2025-01-04T10:35:00Z"
    })
    
    print("=" * 70)
    print("Test 2: Malware Alert")
    print("=" * 70)
    result_2 = router.triage(test_alert_2)
    print(f"Needs Query: {result_2.needs_query}")
    print(f"Alert Type: {result_2.alert_type}")
    print(f"Reasoning: {result_2.reasoning}")
    print()


if __name__ == "__main__":
    test_router()