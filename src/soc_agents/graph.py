# src/soc_agents/graph.py
import traceback
from langgraph.graph import StateGraph, START, END
from .state import MultiAgentState
from .report_agent import ReportAgent
from .triage_agent import TriageAgent
from .search_agent import SearchAgent
import time
# Initialize Agents
triage_agent = TriageAgent()
report_agent = ReportAgent()
search_agent = SearchAgent()

# --- Nodes ---

def triage_node(state: MultiAgentState) -> dict:
    """
    Node 1: Analyzes alert and decides routing.
    """
    start_time = time.time()
    try:
        raw_alert = state["raw_alert"]
        
        triage_result = triage_agent.triage(raw_alert)
        end_time = time.time()
        print(f"Triage time: {end_time - start_time} seconds")
        return {
            "needs_query": triage_result.needs_query,
            "triage_reasoning": triage_result.reasoning,
            "alert_type": triage_result.alert_type,
            "query_instruction": triage_result.query_instruction,
        }
    except Exception as e:
        print(f"Error in triage_node: {e}")
        traceback.print_exc()
        return {
            "needs_query": False, 
            "triage_reasoning": f"Triage processing error: {str(e)}",
            "alert_type": "system_error",
            "query_instruction": None,
        }


def search_node(state: MultiAgentState) -> dict:
    """
    Node 2: Connects to ELK via MCP to fetch context.
    """
    start_time = time.time()
    try:
        instruction = state.get("query_instruction")
        
        if not instruction:
            return {"elasticsearch_context": "Error: No search instruction provided."}
            
        print(f"--- Search Agent executing query... ---")
        result_dict = search_agent.search(instruction)
        end_time = time.time()
        print(f"Search time: {end_time - start_time} seconds")
        return result_dict # {"elasticsearch_context": "..."}
        
    except Exception as e:
        print(f"Error in search_node: {e}")
        traceback.print_exc()
        return {
            "elasticsearch_context": f"Search failed: {str(e)}"
        }


def report_node(state: MultiAgentState) -> dict:
    """
    Node 3: Generates the final security report.
    """
    start_time = time.time()
    try:
        raw_alert = state["raw_alert"]
  
        es_context = state.get("elasticsearch_context")
        
        print(f"--- Report Agent generating analysis... (Context: {'Yes' if es_context else 'No'}) ---")

        report_text = report_agent.report(raw_alert, es_context)
        end_time = time.time()
        print(f"Report time: {end_time - start_time} seconds")
        return {
            "final_report": report_text
        }
    except Exception as e:  
        # print(f"Error in report_node: {e}"
        print(f"Error in report_node: {e}")
        traceback.print_exc()
        return {
            "final_report": f"Report generation failed: {str(e)}"
        }


# --- Conditional Edge ---

def after_triage(state: MultiAgentState) -> str:
    """
    Decide next step based on triage output.
    """
    if state.get("needs_query") is True:
        return "go_search"
    return "go_report"


# --- Building Graph ---

graph = StateGraph(MultiAgentState)


graph.add_node("triage", triage_node)
graph.add_node("search", search_node)
graph.add_node("report", report_node)


graph.add_edge(START, "triage")


graph.add_conditional_edges(
    "triage",
    after_triage,
    {
        "go_search": "search",
        "go_report": "report",
    },
)


graph.add_edge("search", "report")
graph.add_edge("report", END)

app = graph.compile()