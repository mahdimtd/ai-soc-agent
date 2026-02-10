import os
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)

from langfuse.langchain import CallbackHandler
from langfuse import get_client
from .graph import app
from .state import MultiAgentState
langfuse = get_client()
langfuse_handler = CallbackHandler()

#Args need change! 
def analyze_alert(alert_json: str, alert_uuid: str = "unknown") -> str:
    """
    Wrapper function to connect Kafka consumer with LangGraph SOC agent.
    
    Args:
        alert_json: Raw alert JSON string from Kafka
        alert_uuid: Unique identifier for the alert (for better tracing)
        
    Returns:
        final_report: Analysis report from SOC agent
    """
 
    initial_state: MultiAgentState = {
        "raw_alert": alert_json,
        "alert_uuid": alert_uuid,
        "needs_query": None,
        "triage_reasoning": None,
        "alert_type": None,
        "final_report": None,
        "messages": []
    }
    
    result = app.invoke(initial_state, config={"callbacks": [langfuse_handler]})
    # result = app.invoke(initial_state, config={"callbacks": []})
    
    return result.get("final_report", "No report generated")