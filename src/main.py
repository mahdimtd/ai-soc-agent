# src/main.py
# in the name of GOD

import os
from dotenv import load_dotenv

from src.soc_agents.graph import app  # assuming your graph file exports: app = graph.compile()


def clear_proxies() -> None:
    """Optional: clear proxy env vars (useful if Ollama/base_url routing is affected)."""
    for k in [
        "http_proxy", "https_proxy", "all_proxy",
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
        "no_proxy", "NO_PROXY",
    ]:
        os.environ.pop(k, None)


def main() -> None:
    load_dotenv()
    clear_proxies()

    # Put your SIEM alert here as a JSON/YAML-like string (whatever you currently pass to agents)
    sample_alert = """
kibanaalertseverity: high

kibanaalertrulename: Known Malware Execution (EICAR Test File)
kibanaalertruledescription: >
  Detects execution of known malware signatures based on hash and rule-based detection.

kibanaalertriskscore: 85
kibanaalertworkflowstatus: open

kibanaalertreason: >
  Process execution matched a known malware signature (EICAR test string).
  Immediate action required.

event:
  kind: signal
  category: process
  type: start
  action: executed
  outcome: success

host:
  hostname: infected-host-01
  os:
    name: Ubuntu
    version: 22.04 LTS
  ip: 10.10.5.23

user:
  name: attacker
  id: "1001"

process:
  name: eicar_test.sh
  executable: /tmp/eicar_test.sh
  pid: 31245
  commandline: "/tmp/eicar_test.sh"
  parent:
    name: bash
    executable: /bin/bash
    pid: 31100
    user:
      name: attacker
      id: "1001"

file:
  path: /tmp/eicar_test.sh
  owner: attacker
  mode: "0755"
  hash:
    sha256: 275a021bbfb6489e54d471899f7db9d7b1d3f4c9a4f6e8d9a1b2c3d4e5f67890

threat:
  indicator:
    type: file
    description: Known malware test signature (EICAR)
    confidence: high
  framework: MITRE ATT&CK
  technique:
    id: T1059
    name: Command and Scripting Interpreter

kibanaalertoriginaltime: "2026-01-04T18:12:11.220Z"

"""

    initial_state = {
        "raw_alert": sample_alert,
        "needs_query": None,
        "triage_reasoning": None,
        "alert_type": None,
        "final_report": None,
        "messages": [],
    }

    result = app.invoke(initial_state)

    # You can choose what you show to the user; typically final_report is the user-facing output.
    print("\n=== NEEDS_QUERY ===")
    print(result.get("needs_query"))

    print("\n=== TRIAGE REASONING ===")
    print(result.get("triage_reasoning"))

    print("\n=== ALERT TYPE ===")
    print(result.get("alert_type"))

    print("\n=== FINAL REPORT ===")
    print(result.get("final_report"))

    # Optional: show message trace
    print("\n=== MESSAGES TRACE ===")
    for m in result.get("messages", []):
        # m may be a LangChain message object with .content
        content = getattr(m, "content", str(m))
        print("-", content)


if __name__ == "__main__":
    main()
