#!/usr/bin/env python3
import argparse
import json
import sys
import traceback
from pathlib import Path
from typing import Any, Dict

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(), override=False)

from src.soc_agents.report_agent import ReportAgent
from src.soc_agents.search_agent import SearchAgent


def build_instruction(args: argparse.Namespace) -> str:
    if args.instruction_file:
        return Path(args.instruction_file).read_text(encoding="utf-8").strip()
    if args.instruction_text:
        return args.instruction_text.strip()
    return (
        f"1. Index: {args.index}\n"
        f"2. Time: {args.time_range}\n"
        "3. Logic:\n"
        f"   {args.logic}"
    )


def parse_elasticsearch_context(result: Dict[str, Any]) -> Dict[str, Any]:
    context = result.get("elasticsearch_context")

    if isinstance(context, dict):
        return context

    if isinstance(context, str):
        try:
            parsed = json.loads(context)
            if isinstance(parsed, dict):
                return parsed
            return {"raw_context": parsed}
        except json.JSONDecodeError:
            return {"raw_context": context}

    return {"raw_context": context}


def compact_context(context: Dict[str, Any], max_events: int) -> Dict[str, Any]:
    compact = dict(context)
    results = compact.get("results")
    if not isinstance(results, dict):
        return compact

    events = results.get("events")
    if isinstance(events, list) and len(events) > max_events:
        results_copy = dict(results)
        results_copy["events"] = events[:max_events]
        results_copy["events_truncated_count"] = len(events) - max_events
        compact["results"] = results_copy
    return compact


def validate_result(context: Dict[str, Any], min_hits: int, require_tool_call: bool) -> None:
    status = context.get("status")
    if status not in {"success", "partial_success", "error"}:
        raise AssertionError(f"Unexpected status: {status!r}")

    queries_executed = context.get("queries_executed")
    if not isinstance(queries_executed, int):
        raise AssertionError(f"'queries_executed' must be int, got: {type(queries_executed).__name__}")
    if queries_executed < 1:
        raise AssertionError("Expected at least one query execution, got 0.")

    total_hits = (
        context.get("results", {})
        .get("total_hits", 0)
        if isinstance(context.get("results"), dict)
        else 0
    )
    if not isinstance(total_hits, int):
        total_hits = 0

    if min_hits > 0 and total_hits < min_hits:
        raise AssertionError(
            f"Expected total_hits >= {min_hits}, got {total_hits}. "
            "Check index/time/filters in instruction."
        )

    summary = str(context.get("summary", ""))
    used_fallback = "LLM returned no tool calls" in summary
    if require_tool_call and used_fallback:
        raise AssertionError(
            "Model did not produce tool calls; fallback query was used. "
            "Set --require-tool-call off or investigate model tool-calling capability."
        )


def load_alert_payload(args: argparse.Namespace, instruction: str) -> str:
    if args.alert_file:
        return Path(args.alert_file).read_text(encoding="utf-8").strip()
    if args.alert_json:
        return args.alert_json.strip()

    # Minimal synthetic alert for report generation when no alert is provided.
    synthetic = {
        "event": {"category": ["other"], "action": "manual_test"},
        "rule": {"name": "MCP E2E test alert"},
        "message": "Synthetic alert used for MCP E2E report generation.",
        "query_instruction": instruction,
    }
    return json.dumps(synthetic, ensure_ascii=False)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="End-to-end MCP test: SearchAgent query -> ELK result -> optional ReportAgent output."
    )
    parser.add_argument("--index", default="*", help="Elasticsearch index pattern for generated instruction.")
    parser.add_argument("--time-range", default="last 24 hours", help="Time range text for generated instruction.")
    parser.add_argument(
        "--logic",
        default="Find recent events and return @timestamp, event.category, event.action, host.name.",
        help="Search logic text for generated instruction.",
    )
    parser.add_argument("--instruction-text", help="Full custom instruction text (overrides generated instruction).")
    parser.add_argument("--instruction-file", help="Path to a file containing full custom instruction.")
    parser.add_argument("--min-hits", type=int, default=0, help="Fail if total_hits is lower than this value.")
    parser.add_argument(
        "--require-tool-call",
        action="store_true",
        help="Fail if model skips tool-calling and fallback query is used.",
    )
    parser.add_argument(
        "--with-report",
        action="store_true",
        help="Generate final report from alert + elasticsearch_context using ReportAgent.",
    )
    parser.add_argument("--alert-json", help="Raw alert JSON string for report stage.")
    parser.add_argument("--alert-file", help="Path to alert JSON/text file for report stage.")
    parser.add_argument("--max-events-print", type=int, default=3, help="Max events to print from results.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    print("=" * 80)
    print("MCP E2E Agent Test")
    print("=" * 80)

    try:
        instruction = build_instruction(args)
        print("\n[1] Search instruction:")
        print(instruction)

        print("\n[2] Initializing SearchAgent and executing MCP search...")
        search_agent = SearchAgent()
        search_result = search_agent.search(instruction)
        context = parse_elasticsearch_context(search_result)
        context_to_print = compact_context(context, max_events=max(0, args.max_events_print))

        print("\n[3] Parsed elasticsearch_context:")
        print(json.dumps(context_to_print, indent=2, ensure_ascii=False))

        validate_result(
            context=context,
            min_hits=max(0, args.min_hits),
            require_tool_call=args.require_tool_call,
        )
        print("\n[4] Search stage validation passed.")

        if args.with_report:
            print("\n[5] Generating final report via ReportAgent...")
            alert_payload = load_alert_payload(args, instruction)
            report_agent = ReportAgent()
            final_report = report_agent.report(
                alert_json=alert_payload,
                elasticsearch_context=json.dumps(context, indent=2, ensure_ascii=False),
            )
            print("\n[6] Final report output:")
            print(final_report)

        print("\nTEST RESULT: PASS")
        print("=" * 80)

    except Exception as exc:
        print("\nTEST RESULT: FAIL")
        print(f"Reason: {exc}")
        traceback.print_exc()
        print("=" * 80)
        sys.exit(1)


if __name__ == "__main__":
    main()
