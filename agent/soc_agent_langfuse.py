import os
import re
import asyncio
from typing import TypedDict, Annotated, Any
from dotenv import load_dotenv
from langfuse.langchain import CallbackHandler
from langchain_core.messages import (
    AnyMessage,
    SystemMessage,
    HumanMessage,
)
from langchain_core.output_parsers import StrOutputParser
from langchain_ollama import ChatOllama
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_cerebras import ChatCerebras
from langchain_mcp_adapters.client import MultiServerMCPClient


# ------------------------------------------------------------------
# Environment & Langfuse
# ------------------------------------------------------------------

load_dotenv()

langfuse_handler = CallbackHandler()

if not os.getenv("LANGFUSE_SECRET_KEY"):
    raise RuntimeError("Langfuse environment variables are not loaded")


# ------------------------------------------------------------------
# LLM
# ------------------------------------------------------------------

llm = ChatOllama(
#ChatCerebras
    model="qwen2.5:32b-instruct",
    temperature=0.0,
    max_tokens=4096,
    #api_key=os.getenv("CEREBRAS_API_KEY2"),
    base_url=os.getenv("Amin_RAAY_API_BASE")
)
# Quick sanity check
test = llm.invoke("ping")
print("LLM test response:", test.content)


# ------------------------------------------------------------------
# MCP Elasticsearch Tools
# ------------------------------------------------------------------

connection = {
    "transport": "stdio",
    "command": "uvx",
    "args": ["elasticsearch-mcp-server"],
    "env": {
        "ELASTICSEARCH_HOSTS": os.getenv("ES_HOST2"),
        "ELASTICSEARCH_USERNAME": os.getenv("ES_USERNAME2"),
        "ELASTICSEARCH_PASSWORD": os.getenv("ES_PASSWORD2"),
    },
}

if not all(connection["env"].values()):
    raise RuntimeError("Elasticsearch environment variables are missing")

mcp_client = MultiServerMCPClient({"elasticsearch": connection})


async def load_tools():
    return await mcp_client.get_tools()


tools = asyncio.run(load_tools())
print(f"Loaded {len(tools)} MCP tools")

for t in tools:
    print(f"- {t.name}")


# ------------------------------------------------------------------
# Agent State
# ------------------------------------------------------------------

class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    iteration_count: int


# ------------------------------------------------------------------
# Output parser (user-facing only)
# ------------------------------------------------------------------

class CleanThinkTagsParser(StrOutputParser):
    def parse(self, text: str) -> str:
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned


parser = CleanThinkTagsParser()


# ------------------------------------------------------------------
# Assistant Node
# ------------------------------------------------------------------

llm_with_tools = llm.bind_tools(tools)


def assistant(state: AgentState):
    system_prompt = """
    
You are a SOC analyst specialized in SIEM systems using the ELK Stack.

You receive security alerts and have direct access to Elasticsearch tools.

Follow a ReAct-style workflow:
- Reason about the alert
- Use tools when needed
- Observe the results
- Provide a final conclusion based on evidence

"""

    messages = [SystemMessage(content=system_prompt)] + state["messages"]

    response = llm_with_tools.invoke(messages)

    return {
        "messages": [response],
        "iteration_count": state.get("iteration_count", 0) + 1,
    }


# ------------------------------------------------------------------
# Graph
# ------------------------------------------------------------------

builder = StateGraph(AgentState)

builder.add_node("assistant", assistant)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "assistant")
builder.add_conditional_edges("assistant", tools_condition)
builder.add_edge("tools", "assistant")
builder.add_edge("assistant", END)

graph = builder.compile()


# ------------------------------------------------------------------
# Public API
# ------------------------------------------------------------------

def analyze_alert(alert_json: str) -> str:
    async def _run():
        initial_state = {
            "messages": [
                HumanMessage(content=alert_json)
            ],
            "iteration_count": 0,
        }

        final_state = await graph.ainvoke(
            initial_state,
            config={"callbacks": [langfuse_handler]},
        )

        final_message = final_state["messages"][-1].content
        return parser.parse(final_message)

    return asyncio.run(_run())


