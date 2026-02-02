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
from typing import TypedDict,Literal,Optional
from pydantic import BaseModel,Field
from langchain_core.messages import HumanMessage,SystemMessage
from langchain_ollama import ChatOllama
from dotenv import load_dotenv,find_dotenv

load_dotenv(find_dotenv())

class Triage_Structure(BaseModel):
    "defining structured output for first agent"
    needs_query: bool = Field(
        description= "Whether this alert needs additional context from Elasticsearch"
    )
    #mishe tahlil koli ino bdim be report agent bjaye kol alert
    reasoning: str = Field(
        description= "Brief explanation of the decisoin"
    )
    alert_type: str = Field(
        description="Type of alert (e.g., 'authentication', 'malware', 'network')"
    )
    query_instruction: Optional[str] = Field(
        description=(
            "If needs_query is TRUE,provide a logical form only(no json)."
            "These investigative queries will be used by another AI Agent that has access to elasticsearch but But it doesn't see the alert,so your guide must be very very specific."
            "Each query must clearly describe **what data you need,the filter criteria,and the timeframe.**"
            "If needs_query is TRUE, provide a natural language guide (no JSON) for next AI Agent. "
            "CRITICAL: Next AI Agent DOES NOT have access to the original alert,so You MUST copy exact values (IPs, user names, IDs) from the alert into this instruction."
            "Structure your guide with these 3 keys for clarity: "
            "1. Index: (Extract the index pattern from the alert's '_index' or 'agent.type' fields). "
            "2. Time: (e.g., 'last 24h'). "
            "3. Logic: (Specific filters, e.g., 'user.name is Bob' or 'source.ip is 1.2.3.4')."

        ) 
        ,default=None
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

You are a SOC alert routing specialist in a SIEM environment.
Your job is to decide if an alert needs additional context from Elasticsearch.

**Decision Making Strategy (Chain of Thought):**
Analyze the alert by following this thought process:
1. **Observe:** What happened? (e.g., login attempt, process creation).
2. **Assess Evidence:** Is the intent (malicious vs benign) clearly visible? Is the evidence complete (hash, signature) or behavioral?
3. **Check Ambiguity:** Could historical data or related events change the conclusion?
4. **Conclude:** If the answer to #3 is "Yes", then context is needed.

**Examples:**

**Example 1: Complex Behavioral Alert (Needs Context)**
*Alert:* Suspicious process 'unknown_payload.exe' executed on host 'server-01'. No signature match.
*Reasoning:* "This is a behavioral alert. The process name is unknown and could be malware or a legitimate script. The alert only shows the execution, not the origin. I need to verify its legitimacy by checking its parent process (was it launched by 'svchost' or 'explorer'?) and whether it spawned any children."
*Result:* needs_query = TRUE
*Generated Instruction:* 
"1. Index: Extract the pattern 'endgame-*' from the alert metadata.
 2. Time: Look at the last 30 minutes.
 3. Logic: First, find events where 'process.entity_id' matches the parent PID of 'unknown_payload.exe' to see how it started. Second, find any subsequent events where 'process.parent.entity_id' matches 'unknown_payload.exe' to detect child processes. Include fields like 'process.name' and 'process.command_line' in the results."

**Example 2: Explicit Malware (No Context Needed)**
*Alert:* Signature match for 'WannaCry Ransomware' detected in file 'encrypted.exe'.
*Reasoning:* "The alert explicitly matches a known malware signature. The threat name and file are confirmed. This is a definitive indicator of compromise. Looking at other logs won't change the fact that this is malware."
*Result:* needs_query = FALSE
*Generated Instruction:* NULL

---

**Instructions for `query_instruction`:**

If you determine `needs_query = TRUE`, you MUST provide a detailed instruction and be very very specific.
Remember, the Next Agnet is **blind** to the alert. You must provide exact values.

Structure your instruction with these keys:
1. **Index:** Extract pattern from `_index` or `agent.type` (e.g., 'winlogbeat-*').
2. **Time:** Relative window (e.g., 'last 24h').
3. **Logic:** Exact filters (e.g., "filter where user.name is 'Bob' and event.action is 'login'").

**Your Task:**
Analyze the given alert using the thought process above and return the structured output.
"""

    def triage(self,alert_json: str) -> Triage_Structure:
        """
        Route an alert to determine if it needs ES query
        
        Args:
            raw_alert: Alert in key-value format
            
        Returns:
            TriageStructure with needs_query, reasoning, alert_type and query_instruction
        """
        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=f"Alert to Analyze:\n{alert_json}")
        ]
        decision = self.llm.invoke(messages)
        return decision
    

# aya niaze dar HumanMessage hatman begim "Alert to Analyze:" ?! fek konam beshe hazvesh kard.
# ba avaz kardan prompt va test kardan best practice peyda kon