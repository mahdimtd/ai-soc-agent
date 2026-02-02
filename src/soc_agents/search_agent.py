# In the name of GOD
import os 
os.environ.pop('http_proxy', None)
os.environ.pop('https_proxy', None)
os.environ.pop('all_proxy', None)
os.environ.pop('HTTP_PROXY', None)
os.environ.pop('HTTPS_PROXY', None)
os.environ.pop('ALL_PROXY', None)
os.environ.pop('no_proxy', None)
os.environ.pop('NO_PROXY', None)
import asyncio
from dotenv import load_dotenv, find_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama
from langchain_mcp_adapters.client import MultiServerMCPClient

load_dotenv(find_dotenv(), override=False)

class SearchAgent:
    def __init__(self):
        self.llm = ChatOllama(
            model="qwen2.5:32b-instruct",
            temperature=0.0,
            base_url=os.getenv("Amin_RAAY_API_BASE")
        )
        self.system_prompt = self._build_system_prompt()
        
       
        self.es_host = os.getenv("ES_HOST2")
        self.es_user = os.getenv("ES_USERNAME2")
        self.es_pass = os.getenv("ES_PASSWORD2")

    def _build_system_prompt(self) -> str:
        return """
You are an Elasticsearch Search Specialist .
Your goal is to translate natural language instructions into precise Elasticsearch queries using the available tools.

**ReAct Strategy:**
1. **Thought:** Analyze the user instruction. Break it down into Index, Time Range, and Logic.
2. **Action:** Select the 'search_documents' tool. Construct the JSON body (DSL) carefully.
3. **Observation:** Receive the tool output.
4. **Final Answer:** Summarize the results.

**Input Constraints:**
You will receive ONLY the search instruction.
The instruction contains the Index Pattern, Time Range, and specific field values (e.g., 'user.name is mahdi').
Trust the values in the instruction. Do NOT try to infer or guess values, as you do not have the original alert context.

**Available Tool:**
- `search_documents(index: string, body: object)`: Executes the search.
"""

    async def _execute_search_async(self, instruction: str) -> str:
       
        connection = {
            "transport": "stdio",
            "command": "uvx",
            "args": ["elasticsearch-mcp-server"],
            "env": {
                "ELASTICSEARCH_HOSTS": self.es_host,
                "ELASTICSEARCH_USERNAME": self.es_user,
                "ELASTICSEARCH_PASSWORD": self.es_pass,
            },
        }

        print(f"[SearchAgent] Connecting to MCP Server...")
        client = MultiServerMCPClient({"elasticsearch": connection})
        tools = await client.get_tools()
        
        search_tool = next((t for t in tools if t.name == "search_documents"), None)
        
        if not search_tool:
            return "Error: search_documents tool not found in MCP server."

        print(f"[SearchAgent] Tools loaded. Processing instruction...")

        llm_with_tools = self.llm.bind_tools([search_tool])
        messages = [
            SystemMessage(content=self.system_prompt),
            HumanMessage(content=f"Search Instruction:\n{instruction}")
        ]

        response = await llm_with_tools.ainvoke(messages)

        if response.tool_calls:
            print(f"[SearchAgent] Executing search tool...")
            try:
                tool_args = response.tool_calls[0]["args"]
                result = await search_tool.ainvoke(tool_args)
                return f"Search Results:\n{result}"
            except Exception as e:
                return f"Error executing tool: {str(e)}"
        else:
            return response.content

    def search(self, instruction: str) -> dict:
        if not instruction:
            return {"elasticsearch_context": "No instruction provided by Triage Agent."}
        
        try:
            result_str = asyncio.run(self._execute_search_async(instruction))
            return {"elasticsearch_context": result_str}
            
        except Exception as e:
            print(f"Error in search_agent: {e}")
            return {"elasticsearch_context": f"Search failed: {str(e)}"}