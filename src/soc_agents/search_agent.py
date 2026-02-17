# In the name of GOD
import ast
import asyncio
import json
import logging
import os
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from dotenv import find_dotenv, load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama

from src.utils.prompt_loader import load_prompt

load_dotenv(find_dotenv(), override=False)

logger = logging.getLogger(__name__)


class SearchAgent:
    """
    Elasticsearch Search Agent using official Elastic MCP server over Docker (stdio).
    """

    def __init__(self):
        # FIXED: Create fresh LLM instance per agent (fixes connection pool issue)
        self.llm = ChatOllama(
            model="qwen2.5:32b-instruct",
            temperature=0.0,
            base_url=os.getenv("Amin_RAAY_API_BASE"),
            keep_alive="1h",
        )
        self.max_queries_per_instruction = 5

        try:
            self.system_prompt = load_prompt("search_agent_prompt.yaml")
        except Exception as e:
            logger.error(f"Failed to load search prompt: {e}")
            raise

        # Elasticsearch connection config
        self.es_url = os.getenv("ES_URL") or os.getenv("ES_HOST2") or os.getenv("ES_HOST")
        self.es_api_key = os.getenv("ES_API_KEY")
        self.es_user = os.getenv("ES_USERNAME2") or os.getenv("ES_USERNAME")
        self.es_pass = os.getenv("ES_PASSWORD2") or os.getenv("ES_PASSWORD")
        self.es_ssl_skip_verify = os.getenv("ES_SSL_SKIP_VERIFY", "true")

        if not self.es_url:
            raise ValueError("Missing Elasticsearch URL. Set ES_URL or ES_HOST2/ES_HOST.")
        if not self.es_api_key and not (self.es_user and self.es_pass):
            raise ValueError(
                "Missing Elasticsearch credentials. Set ES_API_KEY or ES_USERNAME2/ES_PASSWORD2 (or ES_USERNAME/ES_PASSWORD)."
            )

        # Default to canonical official image to avoid tag duplication/confusion.
        self.elastic_mcp_image = os.getenv(
            "ELASTIC_MCP_DOCKER_IMAGE",
            "docker.elastic.co/mcp/elasticsearch:0.4.6",
        )
        self.elastic_mcp_source_image = os.getenv(
            "ELASTIC_MCP_SOURCE_IMAGE",
            "docker.elastic.co/mcp/elasticsearch:0.4.6",
        )
        self.auto_pull_image = self._as_bool(
            os.getenv("ELASTIC_MCP_AUTO_PULL", "true"), default=True
        )
        self.enforce_local_image = self._as_bool(
            os.getenv("ELASTIC_MCP_ENFORCE_LOCAL_IMAGE", "false"), default=False
        )

        if shutil.which("docker") is None:
            raise RuntimeError("Docker is required for official Elastic MCP server but `docker` was not found.")

        self._ensure_mcp_image_available()

        mcp_env = {
            "ES_URL": self.es_url,
            "ES_SSL_SKIP_VERIFY": self.es_ssl_skip_verify,
        }
        if self.es_api_key:
            mcp_env["ES_API_KEY"] = self.es_api_key
        else:
            mcp_env["ES_USERNAME"] = self.es_user or ""
            mcp_env["ES_PASSWORD"] = self.es_pass or ""

        connection = {
            "transport": "stdio",
            "command": "docker",
            "args": [
                "run",
                "-i",
                "--rm",
                "-e",
                "ES_URL",
                "-e",
                "ES_SSL_SKIP_VERIFY",
                "-e",
                "ES_API_KEY",
                "-e",
                "ES_USERNAME",
                "-e",
                "ES_PASSWORD",
                self.elastic_mcp_image,
                "stdio",
            ],
            "env": mcp_env,
        }

        self.client = MultiServerMCPClient({"elasticsearch": connection})
        logger.info(
            "SearchAgent initialized with official Elastic MCP (docker stdio). image=%s",
            self.elastic_mcp_image,
        )

    @staticmethod
    def _as_bool(raw: str | None, default: bool = False) -> bool:
        if raw is None:
            return default
        normalized = str(raw).strip().lower()
        if normalized in {"1", "true", "yes", "y", "on"}:
            return True
        if normalized in {"0", "false", "no", "n", "off"}:
            return False
        return default

    @staticmethod
    def _docker_image_exists(image: str) -> bool:
        result = subprocess.run(
            ["docker", "image", "inspect", image],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0

    @staticmethod
    def _docker_pull_image(image: str) -> bool:
        result = subprocess.run(
            ["docker", "pull", image],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0

    @staticmethod
    def _docker_tag_image(source: str, target: str) -> bool:
        result = subprocess.run(
            ["docker", "tag", source, target],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        return result.returncode == 0

    def _ensure_mcp_image_available(self) -> None:
        if self._docker_image_exists(self.elastic_mcp_image):
            return

        if self.enforce_local_image:
            raise RuntimeError(
                f"Docker image `{self.elastic_mcp_image}` not found locally.\n"
                "This runtime enforces local-only MCP image.\n"
                "Preload once with:\n"
                f"  bash scripts/setup_elastic_mcp_image.sh {self.elastic_mcp_source_image} {self.elastic_mcp_image}\n"
                "or set ELASTIC_MCP_DOCKER_IMAGE to an existing local image tag."
            )

        if not self.auto_pull_image:
            raise RuntimeError(
                f"Docker image `{self.elastic_mcp_image}` is missing and ELASTIC_MCP_AUTO_PULL=false.\n"
                "Either set ELASTIC_MCP_AUTO_PULL=true or preload image using:\n"
                f"  bash scripts/setup_elastic_mcp_image.sh {self.elastic_mcp_source_image} {self.elastic_mcp_image}"
            )

        logger.info(
            "MCP image `%s` missing locally; trying automatic docker pull/setup.",
            self.elastic_mcp_image,
        )

        # First try pulling requested image directly.
        if self._docker_pull_image(self.elastic_mcp_image) and self._docker_image_exists(self.elastic_mcp_image):
            return

        # If requested tag is custom/local alias, pull canonical image and retag.
        if self.elastic_mcp_source_image != self.elastic_mcp_image:
            pulled_source = self._docker_image_exists(self.elastic_mcp_source_image) or self._docker_pull_image(
                self.elastic_mcp_source_image
            )
            if pulled_source and self._docker_tag_image(self.elastic_mcp_source_image, self.elastic_mcp_image):
                if self._docker_image_exists(self.elastic_mcp_image):
                    return

        raise RuntimeError(
            "Failed to prepare Docker image for Elastic MCP server.\n"
            f"Tried requested image: `{self.elastic_mcp_image}`\n"
            f"Fallback source image: `{self.elastic_mcp_source_image}`\n"
            "Check Docker/network access or preload manually:\n"
            f"  bash scripts/setup_elastic_mcp_image.sh {self.elastic_mcp_source_image} {self.elastic_mcp_image}"
        )

    @staticmethod
    def _parse_possible_json(payload: Any) -> Any:
        if not isinstance(payload, str):
            return payload

        candidate: Any = payload.strip()
        if not candidate:
            return payload

        for _ in range(3):
            if not isinstance(candidate, str):
                break
            try:
                parsed = json.loads(candidate)
            except json.JSONDecodeError:
                break
            if parsed == candidate:
                break
            candidate = parsed

        if not isinstance(candidate, str):
            return candidate

        try:
            return ast.literal_eval(candidate)
        except (ValueError, SyntaxError):
            return candidate

    def _normalize_mcp_result(self, result: Any) -> Any:
        parsed = self._parse_possible_json(result)

        if isinstance(parsed, list):
            normalized_blocks: List[Any] = []
            for item in parsed:
                if isinstance(item, dict) and "text" in item:
                    block = dict(item)
                    block["text"] = self._parse_possible_json(block.get("text"))
                    normalized_blocks.append(block)
                else:
                    normalized_blocks.append(self._parse_possible_json(item))
            return normalized_blocks

        if isinstance(parsed, dict) and "text" in parsed:
            normalized = dict(parsed)
            normalized["text"] = self._parse_possible_json(normalized.get("text"))
            return normalized

        return parsed

    @staticmethod
    def _normalize_index(index_value: Any) -> str:
        if isinstance(index_value, (list, tuple, set)):
            parts = [str(part).strip() for part in index_value if str(part).strip()]
            return ",".join(parts) if parts else "*"
        index_text = str(index_value).strip() if index_value is not None else ""
        if "," in index_text:
            parts = [part.strip() for part in index_text.split(",") if part.strip()]
            return ",".join(parts) if parts else "*"
        return index_text or "*"

    @staticmethod
    def _extract_requested_fields(instruction: str) -> List[str]:
        fields: List[str] = []
        pattern = re.compile(
            r"(?:return|required output fields?)\s*:\s*([^\n]+)",
            flags=re.IGNORECASE,
        )
        for match in pattern.finditer(instruction):
            raw_fields = match.group(1)
            for part in raw_fields.split(","):
                field = part.strip().strip(".")
                if not field:
                    continue
                if re.fullmatch(r"[a-zA-Z0-9_.@-]+", field):
                    fields.append(field)

        deduped: List[str] = []
        for field in fields:
            if field not in deduped:
                deduped.append(field)
        return deduped[:50]

    def _normalize_tool_args(self, tool_args: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert model-produced args into official Elastic MCP search schema:
        search(index, query_body, fields?)
        """
        if not isinstance(tool_args, dict):
            return {
                "index": "*",
                "query_body": {"query": {"match_all": {}}, "size": 100},
            }

        index = self._normalize_index(tool_args.get("index"))

        raw_query_body = tool_args.get("query_body")
        if isinstance(raw_query_body, dict):
            query_body = dict(raw_query_body)
        elif isinstance(tool_args.get("body"), dict):
            query_body = dict(tool_args["body"])
        else:
            query_body = {}

        flattened_body_keys = {
            "query",
            "aggs",
            "aggregations",
            "size",
            "from",
            "sort",
            "_source",
            "runtime_mappings",
            "track_total_hits",
            "highlight",
            "search_after",
            "timeout",
        }
        for key in flattened_body_keys:
            if key in tool_args and key not in query_body:
                query_body[key] = tool_args[key]

        if "query" not in query_body:
            if isinstance(tool_args.get("bool"), dict):
                query_body["query"] = {"bool": tool_args["bool"]}
            elif isinstance(tool_args.get("term"), dict):
                query_body["query"] = {"term": tool_args["term"]}
            elif isinstance(tool_args.get("match"), dict):
                query_body["query"] = {"match": tool_args["match"]}
            elif isinstance(tool_args.get("range"), dict):
                query_body["query"] = {"range": tool_args["range"]}

        if "query" not in query_body:
            query_body["query"] = {"match_all": {}}
        if "size" not in query_body:
            query_body["size"] = 100

        fields = tool_args.get("fields")
        if fields is None and isinstance(tool_args.get("_source"), list):
            fields = tool_args.get("_source")
        if fields is None and isinstance(query_body.get("_source"), list):
            fields = query_body.get("_source")

        normalized_args: Dict[str, Any] = {
            "index": index,
            "query_body": query_body,
        }

        if isinstance(fields, list):
            normalized_fields = [
                str(field).strip() for field in fields if str(field).strip()
            ]
            if normalized_fields:
                normalized_args["fields"] = normalized_fields

        return normalized_args

    @staticmethod
    def _extract_index_from_instruction(instruction: str) -> str:
        for raw_line in instruction.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            lowered = line.lower()
            if lowered.startswith("1. index:") or lowered.startswith("index:"):
                candidate = line.split(":", 1)[1].strip()
                if candidate:
                    return candidate
        return "*"

    @staticmethod
    def _extract_time_gte(instruction: str) -> str:
        lowered = instruction.lower()
        match = re.search(
            r"last\s+(\d+)\s*(minute|minutes|min|hour|hours|day|days|week|weeks)",
            lowered,
        )
        if not match:
            return "now-24h"

        value = int(match.group(1))
        unit = match.group(2)
        suffix_map = {
            "minute": "m",
            "minutes": "m",
            "min": "m",
            "hour": "h",
            "hours": "h",
            "day": "d",
            "days": "d",
            "week": "w",
            "weeks": "w",
        }
        return f"now-{value}{suffix_map[unit]}"

    @staticmethod
    def _build_exact_filter(field: str, value: str) -> Dict[str, Any]:
        field = field.strip()
        value = value.strip()
        if not field or not value:
            return {}

        exact_fields = (".keyword", ".ip", ".id", "@timestamp")
        if field.endswith(exact_fields):
            return {"term": {field: value}}
        return {
            "bool": {
                "should": [
                    {"term": {field: value}},
                    {"term": {f"{field}.keyword": value}},
                ],
                "minimum_should_match": 1,
            }
        }

    def _build_fallback_tool_args(self, instruction: str) -> Dict[str, Any]:
        index = self._extract_index_from_instruction(instruction)
        gte = self._extract_time_gte(instruction)

        instruction_without_excluding = re.sub(
            r"excluding\s+[a-zA-Z0-9_.@-]+\s*=\s*['\"][^'\"]+['\"]",
            "",
            instruction,
            flags=re.IGNORECASE,
        )

        include_matches = re.findall(
            r"([a-zA-Z0-9_.@-]+)\s*=\s*['\"]([^'\"]+)['\"]",
            instruction_without_excluding,
        )
        exclude_matches = re.findall(
            r"excluding\s+([a-zA-Z0-9_.@-]+)\s*=\s*['\"]([^'\"]+)['\"]",
            instruction,
            flags=re.IGNORECASE,
        )

        filters: List[Dict[str, Any]] = []
        must_not: List[Dict[str, Any]] = []

        for field, value in include_matches:
            clause = self._build_exact_filter(field, value)
            if clause:
                filters.append(clause)

        for field, value in exclude_matches:
            clause = self._build_exact_filter(field, value)
            if clause:
                must_not.append(clause)

        bool_query: Dict[str, Any] = {
            "must": [{"range": {"@timestamp": {"gte": gte, "lte": "now"}}}],
        }
        if filters:
            bool_query["filter"] = filters
        if must_not:
            bool_query["must_not"] = must_not

        query_body = {
            "query": {"bool": bool_query},
            "size": 100,
            "sort": [{"@timestamp": {"order": "desc"}}],
            "track_total_hits": True,
        }

        args: Dict[str, Any] = {
            "index": index,
            "query_body": query_body,
        }

        fields = self._extract_requested_fields(instruction)
        if fields:
            args["fields"] = fields

        return args

    def _extract_result_stats(self, data: Any) -> tuple[int, List[Dict[str, Any]], Dict[str, Any]]:
        total_hits = 0
        inferred_total: int | None = None
        events: List[Dict[str, Any]] = []
        aggregations: Dict[str, Any] = {}

        def parse_es_dict(value: Dict[str, Any]) -> None:
            nonlocal total_hits, events, aggregations
            hits = value.get("hits", {})
            if isinstance(hits, dict):
                hits_total = hits.get("total", 0)
                if isinstance(hits_total, dict):
                    total_hits += int(hits_total.get("value", 0) or 0)
                elif isinstance(hits_total, int):
                    total_hits += hits_total

                for hit in hits.get("hits", []):
                    if isinstance(hit, dict):
                        source = hit.get("_source")
                        if isinstance(source, dict):
                            events.append(source)

            aggs = value.get("aggregations", {})
            if isinstance(aggs, dict) and aggs:
                aggregations.update(aggs)

        if isinstance(data, dict):
            parse_es_dict(data)
        elif isinstance(data, list):
            for block in data:
                if isinstance(block, dict) and "text" in block:
                    payload = block.get("text")
                else:
                    payload = block

                parsed = self._parse_possible_json(payload)

                if isinstance(parsed, str):
                    match = re.search(r"Total results:\s*([0-9]+)", parsed)
                    if match:
                        inferred_total = int(match.group(1))
                    continue

                if isinstance(parsed, list):
                    if parsed and all(isinstance(item, dict) for item in parsed):
                        events.extend(parsed)
                    continue

                if isinstance(parsed, dict):
                    parse_es_dict(parsed)

        if total_hits == 0 and inferred_total is not None:
            total_hits = inferred_total
        if total_hits == 0 and events:
            total_hits = len(events)

        return total_hits, events, aggregations

    async def _execute_single_query(
        self,
        search_tool: Any,
        tool_args: Dict[str, Any],
        callbacks: Optional[Any] = None,
    ) -> Dict[str, Any]:
        normalized_tool_args = self._normalize_tool_args(tool_args)
        invoke_config = {"callbacks": callbacks} if callbacks is not None else None
        try:
            if invoke_config:
                result = await search_tool.ainvoke(normalized_tool_args, config=invoke_config)
            else:
                result = await search_tool.ainvoke(normalized_tool_args)
            normalized_result = self._normalize_mcp_result(result)

            if isinstance(normalized_result, dict) and normalized_result.get("error"):
                return {
                    "success": False,
                    "error": str(normalized_result.get("error")),
                    "index": normalized_tool_args.get("index", "unknown"),
                    "query": normalized_tool_args.get("query_body", {}),
                }

            return {
                "success": True,
                "data": normalized_result,
                "index": normalized_tool_args.get("index", "unknown"),
                "query": normalized_tool_args.get("query_body", {}),
            }
        except Exception as e:
            logger.error(f"Query execution failed: {e}")
            return {
                "success": False,
                "error": str(e),
                "index": normalized_tool_args.get("index", "unknown"),
                "query": normalized_tool_args.get("query_body", {}),
            }

    async def _execute_search_async(
        self,
        instruction: str,
        callbacks: Optional[Any] = None,
    ) -> Dict[str, Any]:
        # FIXED: Add retry logic for connection pool issues
        max_retries = 2
        last_error = None
        
        for attempt in range(max_retries):
            try:
                invoke_config = {"callbacks": callbacks} if callbacks is not None else None
                tools = await self.client.get_tools()
                search_tool = next((tool for tool in tools if tool.name == "search"), None)

                if not search_tool:
                    return {
                        "status": "error",
                        "queries_executed": 0,
                        "results": {},
                        "summary": "search tool not available",
                        "errors": ["MCP tool 'search' not found"],
                    }

                llm_with_tools = self.llm.bind_tools([search_tool])
                messages = [
                    SystemMessage(content=self.system_prompt),
                    HumanMessage(content=f"Search Instruction:\n{instruction}"),
                ]

                query_results = []
                iteration = 0

                while iteration < self.max_queries_per_instruction:
                    iteration += 1
                    logger.info("ReAct iteration %s/%s", iteration, self.max_queries_per_instruction)
                    if invoke_config:
                        response = await llm_with_tools.ainvoke(messages, config=invoke_config)
                    else:
                        response = await llm_with_tools.ainvoke(messages)

                    if not response.tool_calls:
                        if not query_results:
                            logger.warning("LLM returned no tool calls; executing fallback query from instruction")
                            fallback_args = self._build_fallback_tool_args(instruction)
                            fallback_result = await self._execute_single_query(
                                search_tool,
                                fallback_args,
                                callbacks=callbacks,
                            )
                            query_results.append(fallback_result)

                            if fallback_result.get("success"):
                                return self._build_final_output(
                                    query_results=query_results,
                                    final_summary="LLM returned no tool calls; executed fallback query built from instruction.",
                                )

                        return self._build_final_output(
                            query_results=query_results,
                            final_summary=str(response.content or "Search completed"),
                        )

                    messages.append(response)

                    for tool_call in response.tool_calls:
                        tool_args = tool_call.get("args", {})
                        query_result = await self._execute_single_query(
                            search_tool,
                            tool_args,
                            callbacks=callbacks,
                        )
                        query_results.append(query_result)

                        tool_message = ToolMessage(
                            content=json.dumps(query_result, ensure_ascii=False, indent=2),
                            tool_call_id=tool_call["id"],
                        )
                        messages.append(tool_message)

                return self._build_final_output(
                    query_results=query_results,
                    final_summary="Search completed (max iterations reached)",
                )
                
            except RuntimeError as e:
                error_str = str(e)
                if "TCPTransport closed" in error_str or "handler is closed" in error_str:
                    last_error = e
                    logger.warning(f"Connection pool error on attempt {attempt + 1}/{max_retries}: {e}")
                    
                    if attempt < max_retries - 1:
                        # Recreate LLM client for next attempt
                        logger.info("Recreating LLM client...")
                        self.llm = ChatOllama(
                            model="qwen2.5:32b-instruct",
                            temperature=0.0,
                            base_url=os.getenv("Amin_RAAY_API_BASE"),
                            keep_alive="1h",
                        )
                        await asyncio.sleep(0.5)  # Brief pause before retry
                        continue
                    else:
                        # Last attempt failed
                        logger.error(f"Search execution failed after {max_retries} attempts: {e}", exc_info=True)
                        return {
                            "status": "error",
                            "queries_executed": 0,
                            "results": {},
                            "summary": f"Search failed after retries: {str(e)}",
                            "errors": [str(e)],
                        }
                else:
                    # Different RuntimeError, don't retry
                    raise
                    
            except Exception as e:
                logger.error(f"Search execution failed: {e}", exc_info=True)
                return {
                    "status": "error",
                    "queries_executed": 0,
                    "results": {},
                    "summary": f"Search failed: {str(e)}",
                    "errors": [str(e)],
                }

    def _build_final_output(self, query_results: List[Dict[str, Any]], final_summary: str) -> Dict[str, Any]:
        if not query_results:
            return {
                "status": "error",
                "queries_executed": 0,
                "results": {},
                "summary": "No queries were executed",
                "errors": ["No query results available"],
            }

        successful_queries = [result for result in query_results if result.get("success")]
        failed_queries = [result for result in query_results if not result.get("success")]

        if not successful_queries:
            status = "error"
        elif failed_queries:
            status = "partial_success"
        else:
            status = "success"

        all_events: List[Dict[str, Any]] = []
        all_aggregations: Dict[str, Any] = {}
        total_hits = 0

        for query_result in successful_queries:
            data = query_result.get("data")
            query_hits, query_events, query_aggs = self._extract_result_stats(data)
            total_hits += query_hits
            all_events.extend(query_events)
            all_aggregations.update(query_aggs)

        output = {
            "status": status,
            "queries_executed": len(query_results),
            "results": {
                "total_hits": total_hits,
                "events": all_events[:100],
                "aggregations": all_aggregations,
            },
            "summary": final_summary,
            "errors": [result.get("error") for result in failed_queries if result.get("error")],
        }

        logger.info("Search completed: %s, %s queries, %s hits", status, len(query_results), total_hits)
        return output

    def search(
        self,
        instruction: str,
        callbacks: Optional[Any] = None,
    ) -> Dict[str, Any]:
        if not instruction or not instruction.strip():
            return {
                "elasticsearch_context": json.dumps(
                    {
                        "status": "error",
                        "queries_executed": 0,
                        "results": {},
                        "summary": "No valid instruction provided",
                        "errors": ["Empty instruction"],
                    },
                    indent=2,
                )
            }

        try:
            result = asyncio.run(self._execute_search_async(instruction, callbacks=callbacks))
            return {"elasticsearch_context": json.dumps(result, indent=2, ensure_ascii=False)}
        except Exception as e:
            logger.error(f"SearchAgent error: {e}", exc_info=True)
            error_output = {
                "status": "error",
                "queries_executed": 0,
                "results": {},
                "summary": f"Search failed: {str(e)}",
                "errors": [str(e)],
            }
            return {"elasticsearch_context": json.dumps(error_output, indent=2, ensure_ascii=False)}


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    agent = SearchAgent()
    test_instruction = """
    1. Index: logs-linux*
    2. Time: last 1 hour
    3. Logic:
       Find latest logs for user 'mahdi'
       Return: @timestamp, user.name, host.name, event.action, event.outcome, message
    """
    result = agent.search(test_instruction)
    print("\n" + "=" * 80)
    print("SEARCH RESULT:")
    print("=" * 80)
    print(result["elasticsearch_context"])
