# In the name of GOD
import os
# os.environ.pop('http_proxy', None)
# os.environ.pop('https_proxy', None)
# os.environ.pop('all_proxy', None)
# os.environ.pop('HTTP_PROXY', None)
# os.environ.pop('HTTPS_PROXY', None)
# os.environ.pop('ALL_PROXY', None)
# os.environ.pop('no_proxy', None)
# os.environ.pop('NO_PROXY', None)

import asyncio
import json
import logging
import sys
from pathlib import Path
from typing import Dict, Any, List, Optional

from dotenv import load_dotenv, find_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage, ToolMessage
from langchain_ollama import ChatOllama
from langchain_mcp_adapters.client import MultiServerMCPClient

from src.utils.prompt_loader import load_prompt

load_dotenv(find_dotenv(), override=False)

logger = logging.getLogger(__name__)

llm = ChatOllama(
    model="qwen2.5:32b-instruct",
    temperature=0.0,
    base_url=os.getenv("Amin_RAAY_API_BASE"),   
    keep_alive="1h",
)


class SearchAgent:
    """
    Elasticsearch Search Agent that translates natural language instructions
    into Elasticsearch DSL queries and executes them.
    
    Supports:
    - Single and multi-query execution
    - Structured JSON output
    - Error handling and retry logic
    - Aggregations and complex queries
    """
    
    def __init__(self):
        self.llm = llm
        self.max_retries = 2
        self.max_queries_per_instruction = 5  # safety limit
        
        try:
            self.system_prompt = load_prompt("search_agent_prompt.yaml")
        except Exception as e:
            logger.error(f"Failed to load search prompt: {e}")
            raise

        # Required env vars
        self.es_host = os.getenv("ES_HOST2")
        self.es_user = os.getenv("ES_USERNAME2")
        self.es_pass = os.getenv("ES_PASSWORD2")

        if not all([self.es_host, self.es_user, self.es_pass]):
            raise ValueError("Missing required Elasticsearch env vars (ES_HOST2, ES_USERNAME2, ES_PASSWORD2)")

        # Find elasticsearch-mcp-server directory automatically
        current_dir = Path(__file__).resolve().parent  # src/soc_agents

        mcp_server_dir = self._find_mcp_server_dir(current_dir)
        logger.info(f"Using MCP server directory: {mcp_server_dir}")

        python_executable = sys.executable

        connection = {
            "transport": "stdio",
            "command": python_executable,
            "args": [
                "-m",
                "uv",
                "run",
                "--directory", str(mcp_server_dir),
                "src/server.py",
                "elasticsearch-mcp-server",
            ],
            "env": {
                "ELASTICSEARCH_HOSTS": self.es_host,
                "ELASTICSEARCH_USERNAME": self.es_user,
                "ELASTICSEARCH_PASSWORD": self.es_pass,
                "VERIFY_CERTS": "false",
            },
        }

        self.client = MultiServerMCPClient({"elasticsearch": connection})
        logger.info("SearchAgent initialized with MCP client (stdio transport via uv run)")

    def _find_mcp_server_dir(self, start_dir: Path) -> Path:
        """
        Automatically locate the elasticsearch-mcp-server directory by walking upwards.
        Returns the resolved path when found.
        Raises FileNotFoundError if not found.
        """
        current = start_dir
        max_levels = 8

        for _ in range(max_levels):
            candidates = [
                current / "src" / "vendor" / "elasticsearch-mcp-server",
                current / "vendor" / "elasticsearch-mcp-server",
                current.parent / "src" / "vendor" / "elasticsearch-mcp-server",
            ]

            for candidate in candidates:
                server_py = candidate / "src" / "server.py"
                if candidate.is_dir() and server_py.is_file():
                    return candidate.resolve()

            current = current.parent
            if current == current.parent:
                break

        # Fallback
        fallback = Path(
            "/home/mahdi/Desktop/projects/AI-Cybersecurity/AI_Agent/AI_SOC_Agent/src/vendor/elasticsearch-mcp-server"
        )
        if fallback.is_dir() and (fallback / "src" / "server.py").is_file():
            logger.warning("Using fallback hardcoded path for MCP server")
            return fallback.resolve()

        raise FileNotFoundError(
            "Could not find elasticsearch-mcp-server directory.\n"
            "Expected structure: .../src/vendor/elasticsearch-mcp-server/src/server.py"
        )

    async def _execute_single_query(
        self, 
        search_tool: Any, 
        tool_args: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Execute a single Elasticsearch query via MCP tool.
        
        Returns:
            Dict with 'success', 'data', and optional 'error' keys
        """
        try:
            result = await search_tool.ainvoke(tool_args)
            
            # Try to parse result as JSON if it's a string
            if isinstance(result, str):
                try:
                    result = json.loads(result)
                except json.JSONDecodeError:
                    pass
            
            return {
                "success": True,
                "data": result,
                "index": tool_args.get("index", "unknown"),
                "query": tool_args.get("body", {})
            }
            
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "index": tool_args.get("index", "unknown"),
                "query": tool_args.get("body", {})
            }

    async def _execute_search_async(self, instruction: str) -> Dict[str, Any]:
        """
        Execute search instruction using ReAct pattern.
        Supports multi-query execution for complex instructions.
        
        Returns:
            Structured dict with status, results, summary, errors
        """
        try:
            tools = await self.client.get_tools()
            search_tool = next((t for t in tools if t.name == "search_documents"), None)

            if not search_tool:
                return {
                    "status": "error",
                    "queries_executed": 0,
                    "results": {},
                    "summary": "search_documents tool not available",
                    "errors": ["MCP tool 'search_documents' not found"]
                }

            logger.info("Tools loaded. Processing search instruction...")

            # Bind tools to LLM
            llm_with_tools = self.llm.bind_tools([search_tool])
            
            # Initialize conversation
            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=f"Search Instruction:\n{instruction}")
            ]

            # ReAct loop - support multiple query iterations
            query_results = []
            iteration = 0
            max_iterations = self.max_queries_per_instruction
            
            while iteration < max_iterations:
                iteration += 1
                logger.info(f"ReAct iteration {iteration}/{max_iterations}")
                
                # Get LLM response
                response = await llm_with_tools.ainvoke(messages)
                
                # Check if LLM wants to use tool
                if not response.tool_calls:
                    # No more tool calls - LLM is done
                    logger.info("LLM completed search (no more tool calls)")
                    
                    # Extract final answer from response
                    final_summary = response.content or "Search completed"
                    
                    # Build final output
                    return self._build_final_output(
                        query_results=query_results,
                        final_summary=final_summary,
                        instruction=instruction
                    )
                
                # Execute all tool calls in this iteration
                for tool_call in response.tool_calls:
                    logger.info(f"Executing tool call: {tool_call['name']}")
                    
                    tool_args = tool_call["args"]
                    
                    # Execute query
                    query_result = await self._execute_single_query(search_tool, tool_args)
                    query_results.append(query_result)
                    
                    # Add tool result to conversation
                    tool_message = ToolMessage(
                        content=json.dumps(query_result, indent=2),
                        tool_call_id=tool_call["id"]
                    )
                    messages.append(AIMessage(content="", tool_calls=[tool_call]))
                    messages.append(tool_message)
                
                # Check if we should continue
                if iteration >= max_iterations:
                    logger.warning(f"Reached max iterations ({max_iterations})")
                    break
            
            # If we exit loop without final response, build output from what we have
            return self._build_final_output(
                query_results=query_results,
                final_summary="Search completed (max iterations reached)",
                instruction=instruction
            )

        except Exception as e:
            logger.error(f"Search execution failed: {e}", exc_info=True)
            return {
                "status": "error",
                "queries_executed": 0,
                "results": {},
                "summary": f"Search failed: {str(e)}",
                "errors": [str(e)]
            }

    def _build_final_output(
        self,
        query_results: List[Dict[str, Any]],
        final_summary: str,
        instruction: str
    ) -> Dict[str, Any]:
        """
        Build structured output from query results.
        
        Returns:
            {
                "status": "success" | "partial_success" | "error",
                "queries_executed": int,
                "results": {
                    "total_hits": int,
                    "events": [...],
                    "aggregations": {...}
                },
                "summary": str,
                "errors": [...]
            }
        """
        if not query_results:
            return {
                "status": "error",
                "queries_executed": 0,
                "results": {},
                "summary": "No queries were executed",
                "errors": ["No query results available"]
            }
        
        # Count successes and failures
        successful_queries = [r for r in query_results if r.get("success")]
        failed_queries = [r for r in query_results if not r.get("success")]
        
        # Determine status
        if not successful_queries:
            status = "error"
        elif failed_queries:
            status = "partial_success"
        else:
            status = "success"
        
        # Aggregate results
        all_events = []
        all_aggregations = {}
        total_hits = 0
        
        for query_result in successful_queries:
            data = query_result.get("data", {})
            
            # Handle different response formats
            if isinstance(data, dict):
                # Extract hits
                hits = data.get("hits", {})
                if isinstance(hits, dict):
                    total_hits += hits.get("total", {}).get("value", 0)
                    
                    for hit in hits.get("hits", []):
                        source = hit.get("_source", {})
                        all_events.append(source)
                
                # Extract aggregations
                aggs = data.get("aggregations", {})
                if aggs:
                    all_aggregations.update(aggs)
        
        # Build final output
        output = {
            "status": status,
            "queries_executed": len(query_results),
            "results": {
                "total_hits": total_hits,
                "events": all_events[:100],  # limit to first 100 events
                "aggregations": all_aggregations
            },
            "summary": final_summary,
            "errors": [r.get("error") for r in failed_queries]
        }
        
        logger.info(f"Search completed: {status}, {len(query_results)} queries, {total_hits} hits")
        
        return output

    def search(self, instruction: str) -> Dict[str, Any]:
        """
        Main entry point for search operations.
        
        Args:
            instruction: Natural language search instruction from RoutingAgent
            
        Returns:
            Dict containing elasticsearch_context with structured results
        """
        if not instruction or not instruction.strip():
            return {
                "elasticsearch_context": json.dumps({
                    "status": "error",
                    "queries_executed": 0,
                    "results": {},
                    "summary": "No valid instruction provided",
                    "errors": ["Empty instruction"]
                }, indent=2)
            }

        try:
            # Execute async search
            result = asyncio.run(self._execute_search_async(instruction))
            
            # Convert to JSON string for downstream agents
            return {
                "elasticsearch_context": json.dumps(result, indent=2)
            }
            
        except Exception as e:
            logger.error(f"SearchAgent error: {e}", exc_info=True)
            error_output = {
                "status": "error",
                "queries_executed": 0,
                "results": {},
                "summary": f"Search failed: {str(e)}",
                "errors": [str(e)]
            }
            return {
                "elasticsearch_context": json.dumps(error_output, indent=2)
            }


# Example usage for testing
if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )
    
    agent = SearchAgent()
    
    # Test instruction
    test_instruction = """
    1. Index: winlogbeat-*
    2. Time: last 30 minutes
    3. Logic:
        Find all failed login attempts where user.name = 'admin'
        Return: user.name, source.ip, event.outcome, @timestamp
    """
    
    result = agent.search(test_instruction)
    print("\n" + "="*80)
    print("SEARCH RESULT:")
    print("="*80)
    print(result["elasticsearch_context"])