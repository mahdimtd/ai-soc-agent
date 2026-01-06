#in the name of GOD
from langgraph.graph import StateGraph,START,END
from langchain_core.messages import HumanMessage
from src.soc_agents.state import MultiAgentState
from src.soc_agents.report_agnet import ReportAgent
from src.soc_agents.triage_agent import TriageAgent
from typing import Dict, Any

import re
from typing import Optional
from toon_format import decode

#TO DO:
#adding think remover from output. if we can added to nodes its great!
triage_agent = TriageAgent()
report_agent = ReportAgent()


def extract_alert_uuid(toon_text: str) -> Optional[str]:
    """Extract kibanaalertuuid from TOON format"""
    try:
        alert_dict = decode(toon_text)
        return alert_dict.get("kibanaalertuuid")
    except:
        return None
# def extract_alert_uuid(state: MultiAgentState) -> Dict[str, Any]:
#     """
#     First node: Extract alert UUID from raw alert.
    
#     This node:
#     1. Extracts alert UUID (kibanaalertuuid)
#     2. Updates state with extracted information
    
#     Args:
#         state: Current workflow state
        
#     Returns:
#         Updated state with alert_uuid and alert_metadata
#     """
    
#     raw_alert = state.get("raw_alert", "")
    
#     if not raw_alert:
#         logger.warning("extract_alert_metadata_no_raw_alert")
#         return {
#             "alert_uuid": None,
#             "alert_metadata": {}
#         }
    
#     alert_uuid = AlertIDExtractor.extract_alert_id(raw_alert)
        
    
#     return {
#         "alert_uuid": alert_uuid,
#     }


def triage_node(state: MultiAgentState) -> dict:
    """
    Node 1:passing alert into triage agent.
    """
    
    a = state["raw_alert"]

    triage_result = triage_agent.triage(a)

     
    return {
        "needs_query": triage_result.needs_query,
        "triage_reasoning": triage_result.reasoning,
        "alert_type": triage_result.alert_type,
    }

def report_node(state: MultiAgentState) -> dict:
    """
    Node 2: passing alert into report agent without more context
    
    """
    alert_json = state["raw_alert"]
    report_text = report_agent.report(alert_json)

    return {
        "final_report": report_text
    }


def no_report(state: MultiAgentState) -> dict:
    """
    Current phase: if needs_query=True, we stop here (next version we can solve this).
    """
    return {
        "final_report": "For analysing this alert we need more context from SIEM. Currently, I am working on it. ",
        "messages": [HumanMessage(content="Stopped: needs_query=True (query pipeline not implemented).")],
    }
def after_triage(state: MultiAgentState) -> str:
    """
    Decide next step based on triage output.
    """
    if state.get("needs_query") is True:
        return "needs_query"
    return "no_query"

#building graph
graph = StateGraph(MultiAgentState)

#adding nodes
graph.add_node("extract_uuid", extract_alert_uuid)
graph.add_node("triage",triage_node)
graph.add_node("report",report_node)
graph.add_node("no_report",no_report)

graph.add_edge(START, "extract_uuid")
graph.add_edge("extract_uuid", "triage") 
graph.add_conditional_edges("triage",
        after_triage,
        {
            "no_query": "report",
            "needs_query": "no_report",
        },
    )

graph.add_edge("no_report",END)
graph.add_edge("report",END)

app = graph.compile()
