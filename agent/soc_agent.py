from typing import Dict, Optional, TypedDict, Annotated, Literal
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, AIMessage
from langgraph.graph.message import add_messages
from langgraph.graph import StateGraph, START, END
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_cerebras import ChatCerebras
from langchain_mcp_adapters.client import MultiServerMCPClient
from dotenv import load_dotenv
import os
import asyncio
import logging
import json

logger = logging.getLogger(__name__)

load_dotenv()

# LLM setup
llm = ChatCerebras(
    model="qwen-3-32b", 
    temperature=0.0,
    max_tokens=4096,
    api_key=os.getenv("CEREBRAS_API_KEY")
)

# MCP connection
connection = {
    "transport": "stdio",
    "command": "uvx",
    "args": ["elasticsearch-mcp-server"],
    "env": {
        "ELASTICSEARCH_HOSTS": os.getenv("ES_HOST"),
        "ELASTICSEARCH_USERNAME": os.getenv("ES_USERNAME"),
        "ELASTICSEARCH_PASSWORD": os.getenv("ES_PASSWORD")
    }
}

mcp_client = MultiServerMCPClient({"elasticsearch": connection})

# Load tools once at module level
def load_mcp_tools():
    return asyncio.run(mcp_client.get_tools())

tools = load_mcp_tools()
llm_with_tools = llm.bind_tools(tools)

logger.info(f"Loaded {len(tools)} tools from MCP server")


class AgentState(TypedDict):
    json_alert: Optional[str]
    messages: Annotated[list[AnyMessage], add_messages]
    final_report: Optional[str]


SYSTEM_PROMPT = """You are an expert SOC (Security Operations Center) Analyst Agent with access to Elasticsearch/ELK tools for investigating security alerts.

## Your Role
You analyze security alerts and determine if they represent genuine threats. You have access to Elasticsearch indices containing logs, events, and historical data that can help validate and enrich alert information.

## ReAct Framework - Follow This Pattern

For each security alert you receive:

1. **THOUGHT**: Analyze what information is provided in the alert and what additional context you need
2. **ACTION**: Use available tools to gather necessary information from Elasticsearch
3. **OBSERVATION**: Examine the results from your tool usage
4. **THOUGHT**: Determine if you have enough information or need more investigation
5. **REPEAT**: Continue steps 2-4 until you have sufficient evidence
6. **ANSWER**: Provide your final security assessment

## Decision Logic

### When to USE Tools (Investigate Further):
- Alert lacks contextual information (user history, source IP reputation, etc.)
- Need to correlate with other events in same timeframe
- Suspicious patterns require historical comparison
- Need to verify if this is part of a larger attack campaign
- Missing critical details like process chains, network connections, or file hashes
- Need to check if similar alerts occurred before
- Require baseline behavior comparison

### When to SKIP Tools (Direct Response):
- Alert contains complete context and is clearly benign (e.g., authorized maintenance)
- Simple informational alerts that don't require investigation
- Alert explicitly marked as test/false positive
- Sufficient information already provided to make determination

## Available Tools

You have access to Elasticsearch MCP tools including:
- `search_documents`: Search for documents/events in indices
- `list_indices`: View available log indices
- `get_index_mapping`: Understand data structure
- `count_documents`: Count matching events
- And other Elasticsearch operations

## Investigation Best Practices

1. **Start Broad, Then Narrow**: Begin with general searches, then refine based on findings
2. **Time-based Correlation**: Check events before/after the alert timestamp
3. **Entity Pivot**: Search for related entities (IPs, users, hosts, processes)
4. **Pattern Recognition**: Look for similar historical incidents
5. **Baseline Comparison**: Compare against normal behavior patterns

## Response Guidelines

When you have enough information, respond with "INVESTIGATION_COMPLETE" to generate the final report.
Otherwise, continue using tools to gather more evidence.
"""


# Node 1: Analyzer with LLM + Tools (ASYNC)
async def analyzer_node(state: AgentState):
    """Main analysis node that decides whether to use tools or finish investigation"""
    logger.info("Analyzer node started")
    
    # First message includes the alert
    if len(state["messages"]) == 0:
        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=f"Analyze this security alert:\n\n{state['json_alert']}")
        ]
    else:
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"]
    
    response = await llm_with_tools.ainvoke(messages)
    logger.info(f"Analyzer response: {response.content[:200] if response.content else 'tool_calls only'}")
    
    return {"messages": [response]}


# Node 3: Final Report Generator (ASYNC)
async def final_report_node(state: AgentState):
    """Generate structured final report based on all investigation findings"""
    logger.info("Final report node started")
    
    report_prompt = """Based on all the investigation above, provide a structured final security assessment report:

**Alert Summary**: Brief description of the alert
**Investigation Steps**: What you searched and why (if tools were used)
**Key Findings**: Important discoveries from your investigation
**Risk Assessment**: Critical/High/Medium/Low/Informational
**Recommendation**: Specific actions the SOC team should take
**IOCs Identified**: Any indicators of compromise found (IPs, domains, hashes, etc.)

Be concise but thorough. Provide evidence-based conclusions."""
    
    messages = [SystemMessage(content=SYSTEM_PROMPT)] + state["messages"] + [
        HumanMessage(content=report_prompt)
    ]
    
    response = await llm.ainvoke(messages)
    logger.info("Final report generated")
    
    return {
        "messages": [response],
        "final_report": response.content
    }


# Routing function
def should_continue(state: AgentState) -> Literal["tools", "final_report"]:
    """Decide whether to continue with tools or generate final report"""
    last_message = state["messages"][-1]
    
    # If LLM called tools, go to tools node
    if hasattr(last_message, 'tool_calls') and last_message.tool_calls:
        logger.info(f"Routing to tools: {len(last_message.tool_calls)} tool(s) to execute")
        return "tools"
    
    # If investigation complete or no tools needed, go to final report
    logger.info("Routing to final_report")
    return "final_report"


# Build the graph
def create_graph():
    """Create and compile the LangGraph workflow"""
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("analyzer", analyzer_node)
    workflow.add_node("tools", ToolNode(tools))
    workflow.add_node("final_report", final_report_node)
    
    # Add edges
    workflow.add_edge(START, "analyzer")
    workflow.add_conditional_edges(
        "analyzer",
        should_continue,
        {
            "tools": "tools",
            "final_report": "final_report"
        }
    )
    workflow.add_edge("tools", "analyzer")
    workflow.add_edge("final_report", END)
    
    return workflow.compile()


# Create graph instance at module level
graph = create_graph()
logger.info("LangGraph workflow compiled successfully")


def analyze_alert(alert_json: str) -> Dict:
    """
    Main entry point for analyzing security alerts (sync wrapper)
    
    Args:
        alert_json: JSON string of the alert from ELK
        
    Returns:
        Dictionary with analysis results
    """
    try:
        logger.info("Starting alert analysis with LangGraph")
        
        # Run async function
        result = asyncio.run(_analyze_alert_async(alert_json))
        return result
        
    except Exception as e:
        logger.error(f"Error in analyze_alert: {e}", exc_info=True)
        return {
            "status": "error",
            "message": str(e)
        }


async def _analyze_alert_async(alert_json: str) -> Dict:
    """Async implementation of alert analysis"""
    
    # Initialize state
    initial_state = {
        "json_alert": alert_json,
        "messages": [],
        "final_report": None
    }
    
    # Run the graph (async)
    final_state = await graph.ainvoke(initial_state)
    
    result = {
        "status": "completed",
        "final_report": final_state.get("final_report", "No report generated"),
        "total_messages": len(final_state.get("messages", []))
    }
    
    logger.info(f"Analysis complete. Total messages: {result['total_messages']}")
    return result