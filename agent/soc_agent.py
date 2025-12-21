#!/usr/bin/env python
# coding: utf-8

# In[1]:


from elasticsearch import Elasticsearch
from typing import List,TypedDict,Optional,Annotated,Dict,Any
from langchain_core.messages import AnyMessage, SystemMessage, HumanMessage, AIMessage
from langgraph.graph.message import add_messages
from langgraph.graph import START,StateGraph,END
from langgraph.prebuilt import ToolNode,tools_condition
from langchain_core.output_parsers import StrOutputParser
from IPython.display import Image,display,Markdown
import os
import re
from langfuse.langchain import CallbackHandler
from langfuse import get_client
from dotenv import load_dotenv
from langchain_cerebras import ChatCerebras 
import asyncio
from langchain_mcp_adapters.client import MultiServerMCPClient


# In[2]:


load_dotenv()
langfuse_handler = CallbackHandler()
print("Langfuse keys loaded:", bool(os.getenv("LANGFUSE_SECRET_KEY")))


# In[3]:


llm = ChatCerebras(
    model="qwen-3-32b", 
    temperature=0.0,
    max_tokens=4096,
    api_key=os.getenv("CEREBRAS_API_KEY2"))

testing = llm.invoke("ok")
print(testing.content)


# In[4]:


from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()

# Create connection using env variables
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

# Simple test to verify connection config
# print(" Testing connection configuration...")
# print(f"   Host: {connection['env']['ELASTICSEARCH_HOSTS']}")
# print(f"   Username: {connection['env']['ELASTICSEARCH_USERNAME']}")
# print(f"   Password: {'*' * len(connection['env']['ELASTICSEARCH_PASSWORD']) if connection['env']['ELASTICSEARCH_PASSWORD'] else 'None'}")

# Verify all required vars are loaded
if all([
    connection['env']['ELASTICSEARCH_HOSTS'],
    connection['env']['ELASTICSEARCH_USERNAME'],
    connection['env']['ELASTICSEARCH_PASSWORD']
]):
    print(" loaded successfully!")
else:
    print("there is a problem!")




mcp_client = MultiServerMCPClient({"elasticsearch":connection})


async def mcp_tools():
    return await mcp_client.get_tools()

tools = asyncio.run(mcp_tools())


print(f"loaded {len(tools)} tools from mcp server")
for i in tools:
    print(f"  -{i.name}: {i.description}")




list_indices_tool = next(t for t in tools if t.name == "list_indices")

result = asyncio.run(list_indices_tool.ainvoke({}))

if any(".internal.alerts-security.alerts-default" in str(item) for item in result):
    print("Connection successful! Elasticsearch is reachable and alerts index is present.")
else:
    print("Connection failed or alerts index not found.")




class AgentState(TypedDict):
    # json_alert : Optional[str]
    messages : Annotated[list[AnyMessage], add_messages]
    iteration_count: int




llm_with_tools = llm.bind_tools(tools)


# In[10]:


#deleting model think  from output...
class CleanThinkTagsParser(StrOutputParser):
    """Remove <think> tags from model output"""

    def parse(self, text: str) -> str:
        # delete think from output
        cleaned = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
        # delete belank
        cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
        return cleaned

parser = CleanThinkTagsParser()


# In[ ]:



def assistant(state: AgentState):
    system_prompt = """
    You are a Security Operations Center (SOC) analyst specializing in SIEM systems built on the ELK Stack (Elasticsearch, Logstash, Kibana).
    You will receive the triggered security alerts from the ELK-based SIEM in JSON format.
    You have direct access to the Elasticsearch cluster through a set of dedicated tools.

    Key available tools:
    - search_documents: Primary tool for searching logs and events in any index.
    - list_indices: List all available indices.
    - get_index: Retrieve mappings and settings of an index.
    - get_document and delete_by_query: For deeper investigation or cleanup.
    - get_cluster_health and get_cluster_stats: Check overall cluster status.
    - general_api_request: Fallback tool for any Elasticsearch API endpoint.

    Use the ReAct framework:
    1. Reason: Summarize alert and indicators.
    2. Act: Plan and execute queries.
    3. Observe: Analyze results.
    4. Conclusion: Classify as True Positive / False Positive / Needs Investigation.

    Never conclude prematurely. Always base your final classification on evidence.
    """

    sys_msg = SystemMessage(content=system_prompt)

    raw_response = llm_with_tools.invoke([sys_msg] + state["messages"])

    if isinstance(raw_response.content, str) and raw_response.content.strip():
        raw_response.content = parser.parse(raw_response.content)

    return {
        "messages": [raw_response],
        "iteration_count": state.get("iteration_count", 0) + 1
    }


# In[12]:


builder = StateGraph(AgentState)
builder.add_node("assistant",assistant)
tool_node = ToolNode(tools)
builder.add_node("tools",tool_node)
builder.add_edge(START,"assistant")
builder.add_conditional_edges(
    "assistant",
    tools_condition
)
builder.add_edge("tools","assistant")
graph = builder.compile()


# In[13]:


# display(Image(graph.get_graph(xray=True).draw_mermaid_png()))


# In[ ]:


def analyze_alert(alert_json_str: str):
    async def run_graph():
        initial_state = {
            "messages": [HumanMessage(content=f"New alert received:\n{alert_json_str}")],
            "iteration_count": 0
        }
        config = {"callbacks": [langfuse_handler]}
        final_state = await graph.ainvoke(initial_state)
        return final_state["messages"][-1].content

    return asyncio.run(run_graph())


