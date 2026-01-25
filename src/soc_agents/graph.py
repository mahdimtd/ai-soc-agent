import traceback
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import HumanMessage
from src.soc_agents.state import MultiAgentState
from src.soc_agents.report_agent import ReportAgent
from src.soc_agents.triage_agent import TriageAgent

# Initialize Agents
triage_agent = TriageAgent()
report_agent = ReportAgent()


def triage_node(state: MultiAgentState) -> dict:
    """
    Node 1: passing alert into triage agent.
    """
    try:
        a = state["raw_alert"]
        triage_result = triage_agent.triage(a)

        return {
            "needs_query": triage_result.needs_query,
            "triage_reasoning": triage_result.reasoning,
            "alert_type": triage_result.alert_type,
        }
    except Exception as e:
        print(f"Error in triage_node: {e}")
        traceback.print_exc()
        
        # Fail-safe state: Default to False so it proceeds to report_node
        # to deliver the error message to the final report.
        return {
            "needs_query": False,
            "triage_reasoning": f"Triage processing error: {str(e)}",
            "alert_type": "system_error",
        }


def report_node(state: MultiAgentState) -> dict:
    """
    Node 2: passing alert into report agent without more context
    """
    try:
        alert_json = state["raw_alert"]
        report_text = report_agent.report(alert_json)

        return {
            "final_report": report_text
        }
    except Exception as e:
        # Log the full error trace for debugging
        print(f"Error in report_node: {e}")
        traceback.print_exc()
        
        return {
            "final_report": f"Report generation failed: {str(e)}"
        }


def no_report(state: MultiAgentState) -> dict:
    """
    Current phase: if needs_query=True, we stop here.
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


# Building graph
graph = StateGraph(MultiAgentState)

# Adding nodes
graph.add_node("triage", triage_node)
graph.add_node("report", report_node)
graph.add_node("no_report", no_report)

# Adding edges
graph.add_edge(START, "triage")
graph.add_conditional_edges(
    "triage",
    after_triage,
    {
        "no_query": "report",
        "needs_query": "no_report",
    },
)
#To DO: inja bayad bad az ezafe shodan agent queryzan thagir konad!
graph.add_edge("no_report", END)
graph.add_edge("report", END)

app = graph.compile()