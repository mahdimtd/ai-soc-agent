import os
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)

from src.soc_agents.graph import app
from src.soc_agents.state import MultiAgentState


def analyze_alert(alert_json: str) -> str:
    """
    Wrapper function to connect Kafka consumer with LangGraph SOC agent.
    
    Args:
        alert_json: Raw alert JSON string from Kafka
        
    Returns:
        final_report: Analysis report from SOC agent
    """
    # Prepare initial state for LangGraph
    initial_state: MultiAgentState = {
        "raw_alert": alert_json,
        "alert_uuid": None,
        "needs_query": None,
        "triage_reasoning": None,
        "alert_type": None,
        "final_report": None,
        "messages": []
    }
    
    # Run the LangGraph workflow
    result = app.invoke(initial_state)
    
    # Extract and return only final_report
    return result.get("final_report", "No report generated")