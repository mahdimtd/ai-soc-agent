#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
import asyncio
import json
import re
from typing import Any, List, Optional

from dotenv import load_dotenv, find_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient

# Load .env
load_dotenv(find_dotenv(), override=False)


def require_env(name: str) -> str:
    v = os.getenv(name)
    if v is None or str(v).strip() == "":
        raise RuntimeError(f"Missing env var: {name} (is .env loaded?)")
    return v


def extract_text(result: Any) -> str:
    """
    Normalize MCP tool output to text.
    Often: [{"type":"text","text":"..."}]
    """
    if isinstance(result, list) and result:
        first = result[0]
        if isinstance(first, dict) and "text" in first:
            return first["text"] or ""
    if isinstance(result, dict) and "text" in result:
        return result["text"] or ""
    return "" if result is None else str(result)


def normalize_cat_text(raw_text: str) -> str:
    """
    Your MCP server returns cat output as a JSON-quoted string, e.g.
      "green open ...\nyellow open ...\n..."
    We decode it so \n becomes real newlines and quotes are removed.
    """
    t = raw_text.strip()
    if not t:
        return t

    # If it's a JSON string (starts with " and contains \n), decode it.
    if (t.startswith('"') and t.endswith('"')) or (t.startswith("'") and t.endswith("'")):
        try:
            return json.loads(t)
        except Exception:
            # Fallback: strip quotes crudely
            return t.strip('"').strip("'")

    # Sometimes it might be JSON object/array; try parse:
    if t.startswith("{") or t.startswith("["):
        try:
            obj = json.loads(t)
            # If it contains a string field, return it; else return original
            if isinstance(obj, str):
                return obj
        except Exception:
            pass

    return t


def parse_indices_from_cat(cat_text: str) -> List[str]:
    """
    Parse index names from _cat/indices text.
    Expected line format begins with health status and then index name:
      green open <index> <uuid> ...
    """
    indices: List[str] = []

    for raw in cat_text.splitlines():
        line = raw.strip()
        if not line:
            continue

        parts = line.split()
        if len(parts) < 3:
            continue

        # Typical: <health> <status> <index>
        if parts[0] in {"green", "yellow", "red"} and parts[1] in {"open", "close"}:
            idx = parts[2]
            indices.append(idx)
            continue

        # If format differs, best-effort: find token that looks like an index
        # (avoid health/status words)
        for tok in parts:
            if tok in {"green", "yellow", "red", "open", "close"}:
                continue
            # crude index-name heuristics
            if re.match(r"^[a-zA-Z0-9._-]+$", tok):
                indices.append(tok)
                break

    # unique preserve order
    seen = set()
    uniq = []
    for i in indices:
        if i not in seen:
            uniq.append(i)
            seen.add(i)
    return uniq


def choose_log_index(indices: List[str]) -> Optional[str]:
    """
    Prefer data streams / log indices commonly used for Elastic Agent/Auditbeat/Filebeat.
    """
    preferred_substrings = [
        ".ds-logs-",          # Elastic Agent logs data streams
        "logs-",
        "filebeat-",
        "auditbeat-",
        "winlogbeat-",
        "elastic-agent-",
        "logstash-",
        "syslog",
    ]

    # 1) Prefer non-system first (not starting with .) EXCEPT .ds-logs- (data streams are dot-prefixed)
    for s in preferred_substrings:
        for idx in indices:
            if s in idx.lower():
                return idx

    # 2) Fallback to first non-dot
    for idx in indices:
        if not idx.startswith("."):
            return idx

    # 3) Last resort: first index
    return indices[0] if indices else None


async def main():
    es_host = require_env("ES_HOST2")
    es_user = require_env("ES_USERNAME2")
    es_pass = require_env("ES_PASSWORD2")

    connection = {
        "transport": "stdio",
        "command": "uvx",
        "args": ["elasticsearch-mcp-server"],
        "env": {
            "ELASTICSEARCH_HOSTS": es_host,
            "ELASTICSEARCH_USERNAME": es_user,
            "ELASTICSEARCH_PASSWORD": es_pass,
        },
    }

    print("== Connecting MCP client ==")
    client = MultiServerMCPClient({"elasticsearch": connection})
    tools = await client.get_tools()
    tool_names = [t.name for t in tools]
    print(f"Tools ({len(tool_names)}): {tool_names}")

    def tool(name: str):
        t = next((x for x in tools if x.name == name), None)
        if not t:
            raise RuntimeError(f"Tool not found: {name} | available={tool_names}")
        return t

    # 1) list_indices
    print("\n== 1) list_indices ==")
    list_indices = tool("list_indices")
    indices_result = await list_indices.ainvoke({})

    raw = extract_text(indices_result)
    cat_text = normalize_cat_text(raw)

    print("\n--- RAW(list_indices) first 400 chars ---")
    print(raw[:400])
    print("--- END RAW ---")

    print("\n--- DECODED cat text first 1200 chars ---")
    print(cat_text[:1200])
    print("--- END DECODED ---\n")

    indices = parse_indices_from_cat(cat_text)
    print(f"Parsed indices count: {len(indices)}")
    for i in indices[:50]:
        print(" -", i)

    chosen = choose_log_index(indices)
    print("\nChosen index for query:", chosen)
    if not chosen:
        print("No indices found. Stop.")
        return

    # 2) search_documents expects: index + body  (NOT query)
    print("\n== 2) search_documents (last 5 docs) ==")
    search_documents = tool("search_documents")

    body = {
        "size": 5,
        "sort": [{"@timestamp": {"order": "desc", "unmapped_type": "date"}}],
        "_source": [
            "@timestamp",
            "message",
            "event.action",
            "event.category",
            "event.type",
            "agent.name",
            "host.name",
            "host.hostname",
            "host.ip",
            "user.name",
            "process.name",
            "process.executable",
            "log.level",
        ],
        "query": {"match_all": {}},
    }

    # IMPORTANT FIX: body (required) instead of query (unexpected)
    search_payload = {"index": chosen, "body": body}

    search_result = await search_documents.ainvoke(search_payload)
    search_raw = extract_text(search_result)
    search_text = normalize_cat_text(search_raw)  # sometimes also comes as JSON-quoted

    print("\n--- RAW(search_documents) first 600 chars ---")
    print(search_raw[:600])
    print("--- END RAW ---\n")

    # Best-effort parse JSON
    try:
        data = json.loads(search_text)
    except Exception:
        # If it's already dict-like text, just print decoded
        print("--- DECODED(search_documents) first 2000 chars ---")
        print(search_text[:2000])
        print("--- END ---")
        return

    hits = data.get("hits", {}).get("hits", [])
    print(f"Hits: {len(hits)}\n")
    for h in hits:
        src = h.get("_source", {}) or {}
        ts = src.get("@timestamp")
        msg = src.get("message")
        host = src.get("host", {}).get("name") or src.get("host", {}).get("hostname") or src.get("host.name") or src.get("host.hostname")
        agent = src.get("agent", {}).get("name") or src.get("agent.name")
        print(f"- [{ts}] host={host} agent={agent} message={str(msg)[:200] if msg else None}")


if __name__ == "__main__":
    asyncio.run(main())
