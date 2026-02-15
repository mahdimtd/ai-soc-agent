import os
from urllib.parse import urlparse


def _split_csv(value: str | None) -> list[str]:
    if not value:
        return []
    return [item.strip() for item in value.split(",") if item.strip()]


def configure_no_proxy_for_local(base_url_env: str = "Amin_RAAY_API_BASE") -> None:
    """
    Keep local model endpoints out of HTTP proxy routing.

    This preserves proxy usage for internet destinations (e.g. Langfuse cloud),
    while preventing localhost/loopback calls from being sent through V2Ray.
    """
    local_targets = {"localhost", "127.0.0.1", "::1", "host.docker.internal"}

    base_url = os.getenv(base_url_env)
    if base_url:
        try:
            hostname = urlparse(base_url).hostname
        except Exception:
            hostname = None
        if hostname and (
            hostname in {"localhost", "127.0.0.1", "::1"}
            or hostname.endswith(".local")
        ):
            local_targets.add(hostname)

    current = set(_split_csv(os.getenv("NO_PROXY"))) | set(_split_csv(os.getenv("no_proxy")))
    merged = sorted(current | local_targets)
    merged_value = ",".join(merged)

    os.environ["NO_PROXY"] = merged_value
    os.environ["no_proxy"] = merged_value
