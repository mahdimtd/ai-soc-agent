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
from src.soc_agents.langfuse_monitoring import get_langfuse_handler
from langfuse.decorators import observe, langfuse_context

@observe(name="analyze_alert_workflow")
def analyze_alert(alert_json: str) -> str:
    """
    Wrapper function to connect Kafka consumer with LangGraph SOC agent.
    
    Args:
        alert_json: Raw alert JSON string from Kafka
        
    Returns:
        final_report: Analysis report from SOC agent
    """
    # Add trace metadata
    langfuse_context.update_current_trace(
        name="SOC Alert Analysis",
        user_id="kafka_consumer",
        metadata={
            "source": "kafka",
            "workflow": "multi_agent_soc"
        },
        tags=["soc", "alert", "langgraph"]
    )
    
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
    with langfuse_context.observe(name="langgraph_execution"):
        result = app.invoke(initial_state)
    
    # Update trace with results
    langfuse_context.update_current_observation(
        output={
            "needs_query": result.get("needs_query"),
            "alert_type": result.get("alert_type"),
            "report_generated": bool(result.get("final_report"))
        }
    )
    
    # Extract and return only final_report
    return result.get("final_report", "No report generated")