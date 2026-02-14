#!/usr/bin/env bash
set -euo pipefail

SOURCE_IMAGE="${1:-docker.elastic.co/mcp/elasticsearch:0.4.6}"
LOCAL_IMAGE="${2:-ai-soc-elastic-mcp:0.4.6}"

echo "[1/3] Pulling official Elastic MCP image: ${SOURCE_IMAGE}"
docker pull "${SOURCE_IMAGE}"

echo "[2/3] Tagging local runtime image: ${LOCAL_IMAGE}"
docker tag "${SOURCE_IMAGE}" "${LOCAL_IMAGE}"

echo "[3/3] Verifying local image exists"
docker image inspect "${LOCAL_IMAGE}" >/dev/null

echo "Done. Local image ready: ${LOCAL_IMAGE}"
echo "Set ELASTIC_MCP_DOCKER_IMAGE=${LOCAL_IMAGE} (default already uses this tag)."
