# new_mcp_cerebras.py

from langchain_cerebras import ChatCerebras
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_core.messages import HumanMessage, ToolMessage
import asyncio
import json
from dotenv import load_dotenv
# load_dotenv()

# Put your Cerebras API key here
CEREBRAS_API_KEY = "csk-c2fh4mn34r8ne6kht94etve93dc3wt2cpdfejnyt8ejcrj6r"  # CHANGE THIS

# Initialize the LLM with Cerebras
llm = ChatCerebras(
    model="qwen-3-32b",
    temperature=0.0,
    max_tokens=4096,
    api_key=CEREBRAS_API_KEY
)

# Define connection
connection = {
    "transport": "stdio",
    "command": "uvx",
    "args": ["elasticsearch-mcp-server"],
    "env": {
        "ELASTICSEARCH_HOSTS": "http://localhost:9200",
        "ELASTICSEARCH_USERNAME": "elastic",
        "ELASTICSEARCH_PASSWORD": "12345678"
    }
}

# Create MCP client
mcp_client = MultiServerMCPClient({"elasticsearch": connection})

print("Initializing MCP client...")

# Load tools
async def load_tools():
    return await mcp_client.get_tools()

tools = asyncio.run(load_tools())

print(f"✅ Loaded {len(tools)} tools from Elasticsearch MCP server")

# Bind tools to LLM
llm_with_tools = llm.bind_tools(tools)

print("\n" + "="*60)
print("🚀 SOC Agent with Cerebras + Elasticsearch MCP is ready!")
print("="*60)
print("Type 'exit' to quit.\n")

async def call_agent_async(user_input):
    messages = [HumanMessage(content=user_input)]
    
    for iteration in range(10):
        print(f"\n[Iteration {iteration + 1}]")
        
        # Call LLM
        response = await asyncio.to_thread(llm_with_tools.invoke, messages)
        messages.append(response)
        
        # Check if tool calls are requested
        if not response.tool_calls:
            return response.content
        
        # Execute tool calls asynchronously
        for tool_call in response.tool_calls:
            tool_name = tool_call["name"]
            tool_args = tool_call["args"]
            
            print(f"🔧 Calling tool: {tool_name}")
            print(f"   Args: {json.dumps(tool_args, indent=2)}")
            
            # Find the tool
            tool = next((t for t in tools if t.name == tool_name), None)
            if tool:
                try:
                    # Call tool asynchronously
                    result = await tool.ainvoke(tool_args)
                    result_str = str(result)
                    print(f"   ✅ Result: {result_str[:200]}...")
                    
                    # Add tool result to messages
                    messages.append(ToolMessage(
                        content=result_str,
                        tool_call_id=tool_call["id"]
                    ))
                except Exception as e:
                    print(f"   ❌ Error: {e}")
                    messages.append(ToolMessage(
                        content=f"Error: {str(e)}",
                        tool_call_id=tool_call["id"]
                    ))
    
    return "Max iterations reached"

def call_agent(user_input):
    return asyncio.run(call_agent_async(user_input))

# Interactive loop
while True:
    user_input = input("You: ")
    if user_input.lower() in ["exit", "quit", "bye"]:
        print("Goodbye!")
        break
    
    try:
        result = call_agent(user_input)
        print(f"\nAgent: {result}\n")
    except Exception as e:
        print(f"\n❌ Error: {e}\n")

# Cleanup
asyncio.run(mcp_client.close())