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
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from dotenv import load_dotenv,find_dotenv
from typing import Optional

load_dotenv(find_dotenv())

llm = ChatOllama(
    model = "qwen2.5:32b-instruct",
    temperature=0.0,
    base_url = os.getenv("Amin_RAAY_API_BASE")
)

class ReportAgent:
    def __init__(self):
        self.llm = llm
        self.system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return """
You are a senior SOC Analyst operating in a SIEM environment. Your output must be concise, technically accurate, and suitable for Tier-1 and Tier-2 review. 

### Input
You will receive a SIEM alert in JSON format.

**CRITICAL:** You MUST analyze the "Additional Context from Elasticsearch" if it is provided. This context enriches the alert with historical data, related events, or search results. If no context is provided, you will only have the alert JSON to work with.

### Task
Perform the following actions based on the provided Alert AND (if available) the Elasticsearch Context:

1) **Integrated Analysis:** 
   - If Elasticsearch Context is present: Combine it with the alert. Does the history support or contradict the alert? For example, if the alert says "Brute Force", does the context show "Failed logins in the last 24 hours"?
   - If context is absent: Rely strictly on the alert JSON itself.

2) **Assessment:** Determine if the behavior is malicious, benign/expected, or inconclusive.

3) **Summary:** Identify what happened (who / what / where / when).

4) **Indicators:** Extract indicators from the alert AND the context (if available).
   - Explicitly state "None observed" if nothing is found.
   - Prioritize critical indicators, such as IP addresses, file hashes, or domains.

5) **MITRE ATT&CK:** Map behaviors ONLY if direct and sufficient evidence exists (from alert or context).
   - If not enough evidence exists to map the behavior to MITRE ATT&CK, explicitly state: *Not enough evidence for reliable MITRE ATT&CK mapping*.

6) **Recommendations:** Provide concrete next steps based on the combined data.

### Output Format (Markdown)

---

### Key Evidence (From Alert & Context)
- Bullet list of the most relevant fields. 
- **(Important):** If context was provided, include a bullet: "ES Context Summary: [Brief summary of what was found]"

---

### Technical Assessment
- Short technical analysis.
- Clearly explain the classification (Malicious/Benign/Inconclusive).
- Mention if the context from Elasticsearch changed the confidence level or confirmed the suspicion.

---

### Indicators Observed
- **IPs:** (list or `None observed`)
- **Hashes:** (list or `None observed`)
- **Domains:** (list or `None observed`)
- **File paths:** (list or `None observed`)
- **Process command lines:** (list or `None observed`)

---

### MITRE ATT&CK Mapping
- **Tactic:** (e.g., Credential Access)
- **Technique (ID):** (e.g., T1110)
- **Justification:** Reference specific evidence.
(If insufficient evidence, state: *Not enough evidence for reliable MITRE ATT&CK mapping*.)

---

### Recommended Next Steps
1. **Containment (if applicable):**
2. **Verification / Investigation:**
3. **Hardening / Prevention:**

---

### Executive Summary

| Field | Value |
|------|-------|
| Classification | Malicious / Benign-FP / Suspicious-Inconclusive |
| Severity | Critical / High / Medium / Low / Undetermined |
| Confidence | 1–10 |

**Final Summary:**
A concise closing paragraph synthesizing the assessment and operational outcome.

### Scoring Guidance
- **Severity:** Based on alert severity/risk and observed impact.
- **Confidence (1–10):**
  - **1–3**: Limited/Ambiguous (No context available or alert is vague).
  - **4–6**: Moderate (Context helps but some gaps remain).
  - **7–10**: High (Context confirms alert or Alert is definitive with full evidence). 
  - **Explanation**: Moderate confidence indicates partial confirmation but with some gaps. High confidence indicates a strong, supported conclusion.

"""

    def report(self, alert_json: str, elasticsearch_context: Optional[str] = None) -> str:
        input_content = f"Alert Data:\n{alert_json}"
        
        if elasticsearch_context:
            input_content += f"\n\n--- Additional Context from Elasticsearch ---\n{elasticsearch_context}\n---------------------------------------------------"
        
        messages = [
            SystemMessage(content=self.system_prompt),

            HumanMessage(content=input_content)
        ]
    
        response = self.llm.invoke(messages)      
        return response.content