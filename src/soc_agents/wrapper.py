import os
# os.environ.pop('http_proxy', None)
# os.environ.pop('https_proxy', None)
# os.environ.pop('all_proxy', None)
# os.environ.pop('HTTP_PROXY', None)
# os.environ.pop('HTTPS_PROXY', None)
# os.environ.pop('ALL_PROXY', None)
# os.environ.pop('no_proxy', None)
# os.environ.pop('NO_PROXY', None)
# os.environ.pop('no_proxy', None)
# os.environ.pop('NO_PROXY', None)

from langfuse.langchain import CallbackHandler
from langfuse import Langfuse
from dotenv import load_dotenv, find_dotenv
from .graph import app
from .state import MultiAgentState

load_dotenv(find_dotenv(), override=False)


def _get_langfuse_timeout_seconds(default: int = 15) -> int:
    """Read LANGFUSE_TIMEOUT safely and fall back to a network-friendly default."""
    raw_timeout = os.getenv("LANGFUSE_TIMEOUT")
    if not raw_timeout:
        return default
    try:
        parsed = int(float(raw_timeout))
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _get_langfuse_base_url() -> str | None:
    raw_base_url = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST")
    if not raw_base_url:
        return None
    base_url = raw_base_url.strip()
    return base_url or None


_langfuse_kwargs = {"timeout": _get_langfuse_timeout_seconds()}
_langfuse_base_url = _get_langfuse_base_url()
if _langfuse_base_url:
    _langfuse_kwargs["base_url"] = _langfuse_base_url

langfuse = Langfuse(**_langfuse_kwargs)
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
    
    invoke_config = {
        "run_name": "soc_alert_graph",
        "metadata": {"alert_uuid": alert_uuid},
        "tags": ["soc-agent", "langgraph", "alert-analysis"],
        "callbacks": [langfuse_handler],
    }
    result = app.invoke(initial_state, config=invoke_config)

    # Flush traces to backend so they appear quickly in Langfuse UI.
    try:
        langfuse.flush()
    except Exception:
        pass
    
    return result.get("final_report", "No report generated")
