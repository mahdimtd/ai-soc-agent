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
import logging
import sys
from pathlib import Path
from typing import Dict

from dotenv import load_dotenv, find_dotenv
from langchain_core.messages import HumanMessage, SystemMessage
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
    def __init__(self):
        self.llm = llm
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

        # Log the detected path (helpful for debugging)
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
                "VERIFY_CERTS": "false",  # disable SSL verification if self-signed cert
                # Uncomment if you have VIRTUAL_ENV warning issues
                # "VIRTUAL_ENV": os.environ.get("VIRTUAL_ENV", ""),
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
        max_levels = 8  # safety limit

        for _ in range(max_levels):
            # Possible locations relative to project root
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
            if current == current.parent:  # reached filesystem root
                break

        # Fallback - last chance hardcoded path (change if needed)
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

    async def _execute_search_async(self, instruction: str) -> str:
        try:
            tools = await self.client.get_tools()
            search_tool = next((t for t in tools if t.name == "search_documents"), None)

            if not search_tool:
                return "Error: search_documents tool not found in MCP server."

            logger.info("Tools loaded. Processing search instruction...")

            llm_with_tools = self.llm.bind_tools([search_tool])
            messages = [
                SystemMessage(content=self.system_prompt),
                HumanMessage(content=f"Search Instruction:\n{instruction}")
            ]

            response = await llm_with_tools.ainvoke(messages)

            if response.tool_calls:
                logger.info("Executing search tool...")
                tool_args = response.tool_calls[0]["args"]
                result = await search_tool.ainvoke(tool_args)
                return f"Search Results:\n{result}"
            else:
                return response.content or "No tool call and no content returned."

        except Exception as e:
            logger.error(f"Search execution failed: {e}", exc_info=True)
            return f"Search failed: {str(e)}"

    def search(self, instruction: str) -> Dict[str, str]:
        if not instruction or not instruction.strip():
            return {"elasticsearch_context": "No valid instruction provided by Triage Agent."}

        try:
            result_str = asyncio.run(self._execute_search_async(instruction))
            return {"elasticsearch_context": result_str}
        except Exception as e:
            logger.error(f"SearchAgent error: {e}", exc_info=True)
            return {"elasticsearch_context": f"Search failed: {str(e)}"}