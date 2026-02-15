import json
import os
from functools import lru_cache
from typing import Any, Optional

from dotenv import find_dotenv, load_dotenv
from langfuse import Langfuse
from langfuse.langchain import CallbackHandler
from langfuse.types import TraceContext

load_dotenv(find_dotenv(), override=False)


def _get_langfuse_timeout_seconds(default: int = 15) -> int:
    raw_timeout = os.getenv("LANGFUSE_TIMEOUT")
    if not raw_timeout:
        return default
    try:
        parsed = int(float(raw_timeout))
        return parsed if parsed > 0 else default
    except ValueError:
        return default


def _get_langfuse_base_url() -> Optional[str]:
    raw_base_url = os.getenv("LANGFUSE_BASE_URL") or os.getenv("LANGFUSE_HOST")
    if not raw_base_url:
        return None
    base_url = raw_base_url.strip()
    return base_url or None


def is_langfuse_configured() -> bool:
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


@lru_cache(maxsize=1)
def get_langfuse_client() -> Optional[Langfuse]:
    if not is_langfuse_configured():
        return None
    try:
        base_url = _get_langfuse_base_url()
        kwargs = {"timeout": _get_langfuse_timeout_seconds()}
        if base_url:
            kwargs["base_url"] = base_url
        return Langfuse(**kwargs)
    except Exception:
        return None


def get_langfuse_callback_handler(
    *,
    update_trace: bool = True,
    inherit_current_context: bool = True,
) -> Optional[CallbackHandler]:
    client = get_langfuse_client()
    if client is None:
        return None

    trace_context: Optional[TraceContext] = None
    if inherit_current_context:
        trace_id = client.get_current_trace_id()
        if trace_id:
            trace_context = {"trace_id": trace_id}
            parent_span_id = client.get_current_observation_id()
            if parent_span_id:
                trace_context["parent_span_id"] = parent_span_id

    try:
        return CallbackHandler(update_trace=update_trace, trace_context=trace_context)
    except Exception:
        return None


def flush_langfuse() -> None:
    client = get_langfuse_client()
    if client is None:
        return
    try:
        client.flush()
    except Exception:
        pass


def safe_preview(value: Any, max_chars: int = 2000) -> Any:
    if value is None:
        return None
    if isinstance(value, str):
        return value[:max_chars]
    try:
        serialized = json.dumps(value, ensure_ascii=False, default=str)
    except Exception:
        serialized = str(value)
    return serialized[:max_chars]
