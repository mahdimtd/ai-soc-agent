#!/usr/bin/env python3
import argparse
import ast
import asyncio
import json
import os
from typing import Any

from dotenv import find_dotenv, load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama

load_dotenv(find_dotenv(), override=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Test qwen2.5:32b-instruct against official Elastic MCP server over Docker stdio."
    )
    parser.add_argument("--index-pattern", default="logs-linux*", help="Index pattern for list_indices tool.")
    parser.add_argument("--image", default="docker.elastic.co/mcp/elasticsearch", help="Elastic MCP Docker image.")
    parser.add_argument(
        "--require-tool-call",
        action="store_true",
        help="Fail if model does not call list_indices tool.",
    )
    return parser.parse_args()


def coerce_value(value: Any) -> Any:
    if isinstance(value, (dict, list, int, float, bool)) or value is None:
        return value
    if not isinstance(value, str):
        return value

    text = value.strip()
    if not text:
        return value

    for parser in (json.loads, ast.literal_eval):
        try:
            return parser(text)
        except Exception:
            continue

    return value


def normalize_mcp_payload(payload: Any) -> Any:
    parsed = coerce_value(payload)

    if isinstance(parsed, list):
        blocks = []
        for item in parsed:
            if isinstance(item, dict):
                normalized_item = dict(item)
                if "text" in normalized_item:
                    normalized_item["text"] = coerce_value(normalized_item["text"])
                blocks.append(normalized_item)
            else:
                blocks.append(coerce_value(item))
        return blocks

    if isinstance(parsed, dict):
        normalized = dict(parsed)
        if "text" in normalized:
            normalized["text"] = coerce_value(normalized["text"])
        return normalized

    return parsed


def get_es_connection_env() -> dict[str, str]:
    es_url = os.getenv("ES_URL") or os.getenv("ES_HOST2") or os.getenv("ES_HOST")
    if not es_url:
        raise RuntimeError("Missing Elasticsearch URL. Set ES_URL or ES_HOST2/ES_HOST.")

    env = {
        "ES_URL": es_url,
        # Your environment uses self-signed certs in current stack.
        "ES_SSL_SKIP_VERIFY": os.getenv("ES_SSL_SKIP_VERIFY", "true"),
    }

    es_api_key = os.getenv("ES_API_KEY")
    if es_api_key:
        env["ES_API_KEY"] = es_api_key
    else:
        es_username = os.getenv("ES_USERNAME2") or os.getenv("ES_USERNAME")
        es_password = os.getenv("ES_PASSWORD2") or os.getenv("ES_PASSWORD")
        if not es_username or not es_password:
            raise RuntimeError(
                "Missing Elasticsearch auth. Set ES_API_KEY or ES_USERNAME2/ES_PASSWORD2 (or ES_USERNAME/ES_PASSWORD)."
            )
        env["ES_USERNAME"] = es_username
        env["ES_PASSWORD"] = es_password

    return env


async def run_test(index_pattern: str, image: str) -> dict[str, Any]:
    base_url = os.getenv("Amin_RAAY_API_BASE")
    if not base_url:
        raise RuntimeError("Missing Amin_RAAY_API_BASE for qwen model endpoint.")

    llm = ChatOllama(
        model="qwen2.5:32b-instruct",
        temperature=0.0,
        base_url=base_url,
        keep_alive="1h",
    )

    es_env = get_es_connection_env()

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
            image,
            "stdio",
        ],
        "env": es_env,
    }

    client = MultiServerMCPClient({"elastic_official": connection})
    tools = await client.get_tools()
    tool_names = [tool.name for tool in tools]

    list_indices_tool = next((tool for tool in tools if tool.name == "list_indices"), None)
    if not list_indices_tool:
        raise RuntimeError(f"Tool 'list_indices' not found. Available tools: {tool_names}")

    # 1) Direct MCP tool call
    direct_raw = await list_indices_tool.ainvoke({"index_pattern": index_pattern})
    direct_result = normalize_mcp_payload(direct_raw)

    # 2) LLM tool-calling path
    llm_with_tools = llm.bind_tools([list_indices_tool])
    messages = [
        SystemMessage(
            content=(
                "You must call list_indices tool exactly once before answering. "
                "After tool response, provide a short summary."
            )
        ),
        HumanMessage(
            content=f"List indices matching pattern '{index_pattern}' using list_indices tool."
        ),
    ]

    first_response = await llm_with_tools.ainvoke(messages)
    tool_calls = first_response.tool_calls or []
    used_tool = len(tool_calls) > 0

    tool_results: list[dict[str, Any]] = []
    final_response_text = str(first_response.content).strip()

    if used_tool:
        messages.append(first_response)
        for tool_call in tool_calls:
            raw_output = await list_indices_tool.ainvoke(tool_call["args"])
            normalized_output = normalize_mcp_payload(raw_output)
            tool_results.append(
                {
                    "tool_name": tool_call["name"],
                    "args": tool_call["args"],
                    "output": normalized_output,
                }
            )
            messages.append(
                ToolMessage(content=json.dumps(normalized_output, ensure_ascii=False), tool_call_id=tool_call["id"])
            )

        final_response = await llm_with_tools.ainvoke(messages)
        final_response_text = str(final_response.content).strip()

    return {
        "model": "qwen2.5:32b-instruct",
        "model_base_url": base_url,
        "docker_image": image,
        "index_pattern": index_pattern,
        "mcp_tools": tool_names,
        "direct_call": {
            "ok": True,
            "tool": "list_indices",
            "result": direct_result,
        },
        "llm_tool_call": {
            "used_tool": used_tool,
            "tool_calls_count": len(tool_calls),
            "tool_results": tool_results,
            "final_response_text": final_response_text,
        },
    }


def main() -> None:
    args = parse_args()

    print("=" * 80)
    print("Qwen32B + Official Elastic MCP Test")
    print("=" * 80)

    result = asyncio.run(run_test(args.index_pattern, args.image))
    print(json.dumps(result, indent=2, ensure_ascii=False))

    if args.require_tool_call and not result["llm_tool_call"]["used_tool"]:
        raise SystemExit(1)

    print("\nRESULT: PASS")


if __name__ == "__main__":
    main()
