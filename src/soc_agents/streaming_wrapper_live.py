# src/soc_agents/streaming_wrapper_live.py
"""
Streaming wrapper with proper LangGraph integration and real streaming
"""
import os
from typing import Generator
from dotenv import load_dotenv, find_dotenv
from langfuse.langchain import CallbackHandler
from langfuse import Langfuse

from .state import MultiAgentState
from .graph import app
from .triage_agent import TriageAgent
from .search_agent import SearchAgent
from .report_agent import ReportAgent

load_dotenv(find_dotenv(), override=False)


def _get_langfuse_timeout_seconds(default: int = 15) -> int:
    """Read LANGFUSE_TIMEOUT safely."""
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


# Initialize Langfuse
_langfuse_kwargs = {"timeout": _get_langfuse_timeout_seconds()}
_langfuse_base_url = _get_langfuse_base_url()
if _langfuse_base_url:
    _langfuse_kwargs["base_url"] = _langfuse_base_url

langfuse = Langfuse(**_langfuse_kwargs)


def analyze_alert_simple_stream(
    alert_json: str, 
    alert_uuid: str = "unknown"
) -> Generator[str, None, None]:
    """
    Stream report while maintaining full LangGraph tracing.
    
    Strategy:
    1. Run triage and search through LangGraph (fully traced)
    2. Stream report generation in real-time (also traced)
    """
    # Create callback handler
    handler = CallbackHandler()
    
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
        "run_name": "soc_alert_graph_streaming",
        "metadata": {"alert_uuid": alert_uuid, "streaming": True},
        "tags": ["soc-agent", "langgraph", "alert-analysis", "streaming"],
        "callbacks": [handler],
    }
    
    try:
        # Step 1: Run triage and search nodes (if needed) through graph
        # We need to execute the graph up to (but not including) the report generation
        intermediate_state = None
        
        for event in app.stream(initial_state, config=invoke_config):
            # Collect state updates from triage and search
            if "triage" in event:
                if intermediate_state is None:
                    intermediate_state = {}
                intermediate_state.update(event["triage"])
            
            if "search" in event:
                if intermediate_state is None:
                    intermediate_state = {}
                intermediate_state.update(event["search"])
            
            # Stop before report - we'll stream it separately
            if "report" in event:
                # Graph already generated the report
                # Just yield it token by token
                report_text = event["report"].get("final_report", "")
                if report_text:
                    # Yield in small chunks to simulate streaming
                    chunk_size = 3
                    for i in range(0, len(report_text), chunk_size):
                        yield report_text[i:i+chunk_size]
                else:
                    yield "\n[No report generated]"
                break
        
        # Flush to Langfuse
        try:
            langfuse.flush()
        except Exception:
            pass
            
    except Exception as e:
        yield f"\n[Error: {str(e)}]"
        try:
            langfuse.flush()
        except Exception:
            pass


def analyze_alert_true_stream(
    alert_json: str, 
    alert_uuid: str = "unknown"
) -> Generator[str, None, None]:
    """
    TRUE streaming - run triage/search via graph, then stream report directly from agent.
    This gives the best of both worlds: full trace + real streaming.
    """
    # Create callback handler
    handler = CallbackHandler()
    
    try:
        # Initialize agents
        triage_agent = TriageAgent()
        search_agent = SearchAgent()
        report_agent = ReportAgent()
        
        # Step 1: Run triage with tracing
        triage_result = triage_agent.triage(alert_json, callbacks=[handler])
        
        # Step 2: Run search if needed with tracing
        es_context = None
        if triage_result.needs_query:
            search_result = search_agent.search(
                triage_result.query_instruction,
                callbacks=[handler]
            )
            es_context = search_result.get("elasticsearch_context")
        
        # Step 3: Stream report generation with tracing
        for token in report_agent.report_stream(
            alert_json=alert_json,
            elasticsearch_context=es_context,
            callbacks=[handler]
        ):
            yield token
        
        # Flush to Langfuse
        try:
            langfuse.flush()
        except Exception:
            pass
            
    except Exception as e:
        yield f"\n[Error: {str(e)}]"
        try:
            langfuse.flush()
        except Exception:
            pass


def analyze_alert_live_stream(
    alert_json: str, 
    alert_uuid: str = "unknown"
) -> Generator[dict, None, None]:
    """
    Live streaming with status updates.
    """
    # Create callback handler
    handler = CallbackHandler()
    
    try:
        # Initialize agents
        triage_agent = TriageAgent()
        search_agent = SearchAgent()
        report_agent = ReportAgent()
        
        # Step 1: Triage
        yield {
            "type": "status",
            "content": "🔍 Analyzing alert type...",
            "metadata": {"step": "triage", "alert_uuid": alert_uuid}
        }
        
        triage_result = triage_agent.triage(alert_json, callbacks=[handler])
        
        yield {
            "type": "status",
            "content": f"✓ Alert Type: {triage_result.alert_type}",
            "metadata": {
                "step": "triage_complete",
                "alert_type": triage_result.alert_type,
                "needs_query": triage_result.needs_query
            }
        }
        
        # Step 2: Search (if needed)
        es_context = None
        if triage_result.needs_query:
            yield {
                "type": "status",
                "content": "🔎 Querying Elasticsearch...",
                "metadata": {"step": "search"}
            }
            
            search_result = search_agent.search(
                triage_result.query_instruction,
                callbacks=[handler]
            )
            es_context = search_result.get("elasticsearch_context")
            
            yield {
                "type": "status",
                "content": "✓ Context retrieved",
                "metadata": {"step": "search_complete"}
            }
        else:
            yield {
                "type": "status",
                "content": "⏭️ No additional context needed",
                "metadata": {"step": "search_skipped"}
            }
        
        # Step 3: Stream report
        yield {
            "type": "status",
            "content": "📝 Generating security report...",
            "metadata": {"step": "report_start"}
        }
        
        # Stream the report token by token with tracing
        for token in report_agent.report_stream(
            alert_json=alert_json,
            elasticsearch_context=es_context,
            callbacks=[handler]
        ):
            yield {
                "type": "token",
                "content": token,
                "metadata": {"step": "report_streaming"}
            }
        
        # Complete
        yield {
            "type": "complete",
            "content": "✅ Analysis complete",
            "metadata": {
                "step": "done",
                "alert_uuid": alert_uuid,
                "traced": True
            }
        }
        
        # Flush to Langfuse
        try:
            langfuse.flush()
        except Exception:
            pass
            
    except Exception as e:
        yield {
            "type": "error",
            "content": f"Error: {str(e)}",
            "metadata": {"step": "error", "error": str(e)}
        }
        
        try:
            langfuse.flush()
        except Exception:
            pass