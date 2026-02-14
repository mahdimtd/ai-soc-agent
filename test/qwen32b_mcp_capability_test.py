#!/usr/bin/env python3
import argparse
import asyncio
import ast
import json
import os
import sys
from pathlib import Path
from typing import Any

from dotenv import find_dotenv, load_dotenv
from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_mcp_adapters.client import MultiServerMCPClient
from langchain_ollama import ChatOllama

load_dotenv(find_dotenv(), override=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Check whether qwen2.5:32b-instruct can use a simple MCP tool."
    )
    parser.add_argument("--a", type=int, default=19, help="First integer for add_numbers.")
    parser.add_argument("--b", type=int, default=23, help="Second integer for add_numbers.")
    parser.add_argument(
        "--require-tool-call",
        action="store_true",
        help="Exit with code 1 if model does not call add_numbers tool.",
    )
    return parser.parse_args()


def coerce_tool_value(value: Any) -> Any:
    if isinstance(value, (int, float, dict, list)):
        return value
    if not isinstance(value, str):
        return value

    text = value.strip()
    if not text:
        return value

    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
            return parsed
        except Exception:
            pass

    if text.isdigit() or (text.startswith("-") and text[1:].isdigit()):
        return int(text)
    return text


def normalize_tool_result(result: Any) -> Any:
    parsed = coerce_tool_value(result)
    if isinstance(parsed, list):
        if len(parsed) == 1 and isinstance(parsed[0], dict) and "text" in parsed[0]:
            return coerce_tool_value(parsed[0]["text"])
        return parsed
    if isinstance(parsed, dict) and "text" in parsed:
        return coerce_tool_value(parsed["text"])
    return parsed


async def run_test(a: int, b: int) -> dict[str, Any]:
    base_url = os.getenv("Amin_RAAY_API_BASE")
    if not base_url:
        raise RuntimeError("Amin_RAAY_API_BASE is not set in environment.")

    llm = ChatOllama(
        model="qwen2.5:32b-instruct",
        temperature=0.0,
        base_url=base_url,
        keep_alive="1h",
    )

    server_path = Path(__file__).resolve().parent / "mcp_simple_server.py"
    if not server_path.is_file():
        raise FileNotFoundError(f"MCP server file not found: {server_path}")

    connection = {
        "transport": "stdio",
        "command": sys.executable,
        "args": [str(server_path)],
    }

    client = MultiServerMCPClient({"simple": connection})
    tools = await client.get_tools()

    add_tool = next((tool for tool in tools if tool.name == "add_numbers"), None)
    ping_tool = next((tool for tool in tools if tool.name == "ping"), None)
    if not add_tool or not ping_tool:
        raise RuntimeError(f"Expected tools not found. Available: {[tool.name for tool in tools]}")

    # 1) Direct MCP check (without model)
    ping_raw = await ping_tool.ainvoke({})
    ping_result = normalize_tool_result(ping_raw)

    direct_raw = await add_tool.ainvoke({"a": a, "b": b})
    direct_result = normalize_tool_result(direct_raw)

    # 2) Model + MCP tool calling check
    expected_sum = a + b
    llm_with_tools = llm.bind_tools([add_tool])
    prompt = f"Calculate {a} + {b} using add_numbers tool only. Return the final integer result."

    messages = [
        SystemMessage(
            content=(
                "You are a strict assistant. "
                "For arithmetic, you MUST call the provided tool and then answer with one integer only."
            )
        ),
        HumanMessage(content=prompt),
    ]

    first_response = await llm_with_tools.ainvoke(messages)
    tool_calls = first_response.tool_calls or []
    used_tool = len(tool_calls) > 0

    tool_results: list[dict[str, Any]] = []
    final_response_text = ""

    if used_tool:
        messages.append(first_response)
        for tool_call in tool_calls:
            tool_output_raw = await add_tool.ainvoke(tool_call["args"])
            tool_output = normalize_tool_result(tool_output_raw)
            tool_results.append(
                {
                    "tool_name": tool_call["name"],
                    "args": tool_call["args"],
                    "output": tool_output,
                }
            )
            messages.append(
                ToolMessage(content=str(tool_output), tool_call_id=tool_call["id"])
            )

        final_response = await llm_with_tools.ainvoke(messages)
        final_response_text = str(final_response.content).strip()
    else:
        final_response_text = str(first_response.content).strip()

    final_numeric = None
    try:
        final_numeric = int(final_response_text)
    except Exception:
        pass

    return {
        "model": "qwen2.5:32b-instruct",
        "base_url": base_url,
        "input": {"a": a, "b": b, "expected_sum": expected_sum},
        "mcp_health": {
            "tools": [tool.name for tool in tools],
            "ping_result": ping_result,
            "direct_add_result": direct_result,
            "direct_add_ok": direct_result == expected_sum,
        },
        "llm_tool_call": {
            "used_tool": used_tool,
            "tool_calls_count": len(tool_calls),
            "tool_results": tool_results,
            "final_response_text": final_response_text,
            "final_response_int": final_numeric,
            "final_answer_ok": final_numeric == expected_sum,
        },
    }


def main() -> None:
    args = parse_args()

    print("=" * 80)
    print("Qwen32B MCP Capability Test")
    print("=" * 80)

    result = asyncio.run(run_test(args.a, args.b))
    print(json.dumps(result, indent=2, ensure_ascii=False))

    if args.require_tool_call and not result["llm_tool_call"]["used_tool"]:
        print("\nRESULT: FAIL (model did not call tool)")
        sys.exit(1)

    print("\nRESULT: PASS")


if __name__ == "__main__":
    main()
