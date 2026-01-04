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
    
def test_real_alert_text():
    router = TriageAgent()

    real_alert = r"""
kibanaalertseverity: medium
agent:
  name: mahdi-ROG-Strix-G512LU-G512LU
  id: 6982da15-974e-4271-a1d5-9b33b4ce097a
  ephemeralid: 3c9f4b66-2d5b-4d52-9c19-9d1a4d8a1b22
  type: auditbeat
  version: 8.19.8
ecs:
  version: 8.0.0

kibanaalertrulename: Obfuscated Command Execution (base64 | bash)
kibanaalertruledescription: "Detects base64-decoded commands piped into a shell. This rule can be triggered by legitimate automation using base64 for configuration or payload transport."
kibanaalertruleproducer: siem
kibanaalertruleto: now
kibanaalertrulefrom: now-2m
kibanaalertriskscore: 47
kibanaalertworkflowstatus: open

kibanaalertreason: "process event with process base64, parent process backup_runner.sh, by root on mahdi-rog-strix-g512lu-g512lu triggered alert Obfuscated Command Execution (base64 | bash)."
tags[3]: "linux,auditbeat,execution,automation"
eventkind: signal

event:
  module: auditd
  action: executed
  category[1]: process
  type[1]: start
  outcome: success

host:
  hostname: mahdi-ROG-Strix-G512LU-G512LU
  os:
    name: Ubuntu
    version: 24.04.3 LTS (Noble Numbat)
  ip: 172.23.11.23

user:
  name: root
  id: "0"

# Context embedded directly in the alert (self-contained evidence)
orchestration:
  job:
    name: "nightly-backup"
    id: "backup-2026-01-04"
  change_window:
    approved: true
    ticket_id: "CHG-10421"
  owner_team: "IT-OPS"

process:
  name: base64
  executable: /usr/bin/base64
  pid: 44010
  commandline: "base64 -d /etc/backup/enc_config.b64"
  args[3]: base64,"-d","/etc/backup/enc_config.b64"
  parent:
    name: backup_runner.sh
    executable: /usr/local/bin/backup_runner.sh
    pid: 43998
    commandline: "/usr/local/bin/backup_runner.sh --job nightly-backup"
    user:
      name: root
      id: "0"

file:
  path: "/etc/backup/enc_config.b64"
  owner: root
  mode: "0640"
  hash:
    sha256: "9c1d6a0f8d7e6c5b4a3f2e1d0c9b8a7f6e5d4c3b2a1908f7e6d5c4b3a2f1e0d9"

service:
  type: auditd

kibanaalertoriginaltime: "2026-01-04T12:28:44.030Z"
esindex: .internal.alerts-security.alerts-default-000001


"""  

    result = router.triage(real_alert)
    print("Needs Query:", result.needs_query)
    print("Alert Type:", result.alert_type)
    print("Reasoning:", result.reasoning)

if __name__ == "__main__":
    test_real_alert_text()
