import os
import re
import asyncio
import threading
import queue
from typing import TypedDict, Annotated, Any

from dotenv import load_dotenv
from langfuse.langchain import CallbackHandler
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage
from langchain_core.output_parsers import StrOutputParser
from langchain_ollama import ChatOllama
from langgraph.graph import START, END, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_cerebras import ChatCerebras
from langchain_mcp_adapters.client import MultiServerMCPClient


load_dotenv()

langfuse_handler = CallbackHandler()

if not os.getenv("LANGFUSE_SECRET_KEY"):
    raise RuntimeError("Langfuse environment variables are not loaded")


llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    temperature=0.0,
    max_tokens=4096,
    base_url=os.getenv("Amin_RAAY_API_BASE"),
)

test = llm.invoke("ping")
print("LLM test response:", test.content)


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


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    iteration_count: int


class CleanThinkTagsParser(StrOutputParser):
    def parse(self, text: str) -> str:
        # Remove <think> tags and their content
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL)
        # Remove excessive newlines
        cleaned = re.sub(r"\n{3,}", "\n\n", cleaned).strip()
        return cleaned


parser = CleanThinkTagsParser()

llm_with_tools = llm.bind_tools(tools)


def assistant(state: AgentState):
    system_prompt = """
You are a SOC analyst specialized in SIEM systems using the ELK Stack.

When an alert arrives, first decide whether you need additional context
from Elasticsearch to produce a reliable final report.

Rules:
- If the alert is sufficient, do NOT call any tools. Produce the final report directly.
- If more context is required, call the necessary Elasticsearch tools, gather evidence,
  and only then produce the final report.
- Always combine the alert + any retrieved evidence into a single, coherent final report.

Output format:
- Summary
- Evidence (from alert and tools, if used)
- Analysis
- Recommended Actions
"""
    messages = [SystemMessage(content=system_prompt)] + state["messages"]
    response = llm_with_tools.invoke(messages)
    return {
        "messages": [response],
        "iteration_count": state.get("iteration_count", 0) + 1,
    }


builder = StateGraph(AgentState)
builder.add_node("assistant", assistant)
builder.add_node("tools", ToolNode(tools))

builder.add_edge(START, "assistant")
builder.add_conditional_edges("assistant", tools_condition)
builder.add_edge("tools", "assistant")
builder.add_edge("assistant", END)

graph = builder.compile()


async def analyze_alert_async(alert_json: str) -> str:
    initial_state = {
        "messages": [HumanMessage(content=alert_json)],
        "iteration_count": 0,
    }

    final_state = await graph.ainvoke(
        initial_state,
        config={"callbacks": [langfuse_handler]},
    )

    final_message = final_state["messages"][-1].content
    return parser.parse(final_message)


def _run_async_in_thread(coro):
    q: "queue.Queue[object]" = queue.Queue()

    def runner():
        try:
            q.put(asyncio.run(coro))
        except Exception as e:
            q.put(e)

    t = threading.Thread(target=runner, daemon=True)
    t.start()
    result = q.get()
    if isinstance(result, Exception):
        raise result
    return result


def analyze_alert(alert_json: str) -> str:
    try:
        asyncio.get_running_loop()
        return _run_async_in_thread(analyze_alert_async(alert_json))
    except RuntimeError:
        return asyncio.run(analyze_alert_async(alert_json))


if __name__ == "__main__":
    test_alert = """{ "hello": "world" }"""
    result = analyze_alert(test_alert)
    print("SOC Agent Result:")
    print(result)
