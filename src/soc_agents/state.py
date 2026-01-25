#in the name of GOD
from typing import TypedDict, Optional,Annotated
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
class MultiAgentState(TypedDict):
    """state of multiagent workflow"""
    raw_alert : str
    alert_uuid: Optional[str]
    needs_query: Optional[bool]
    triage_reasoning: Optional[str]
    alert_type: Optional[str]
    final_report: Optional[str]
    messages: Annotated[list[AnyMessage], add_messages]


#baraye search agent ham bayad mavaredi gharar bedim.input & output.shayad niaz bashe AI message triage agent ro bzrim.
