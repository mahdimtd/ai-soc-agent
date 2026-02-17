#!/usr/bin/env bash
set -euo pipefail

SOURCE_IMAGE="${1:-docker.elastic.co/mcp/elasticsearch:0.4.6}"
TARGET_IMAGE="${2:-${SOURCE_IMAGE}}"

echo "[1/3] Pulling official Elastic MCP image: ${SOURCE_IMAGE}"
if ! docker pull "${SOURCE_IMAGE}"; then
  if docker image inspect "${SOURCE_IMAGE}" >/dev/null 2>&1; then
    echo "[WARN] Pull failed, but local cached image exists. Continuing with cached image."
  else
    echo "[ERROR] Pull failed and no local cached image found for ${SOURCE_IMAGE}."
    exit 1
  fi
fi

if [[ "${TARGET_IMAGE}" != "${SOURCE_IMAGE}" ]]; then
  echo "[2/3] Tagging image for runtime alias: ${TARGET_IMAGE}"
  docker tag "${SOURCE_IMAGE}" "${TARGET_IMAGE}"
else
  echo "[2/3] Skipping retag (using canonical image tag only)"
fi

echo "[3/3] Verifying local image exists"
docker image inspect "${TARGET_IMAGE}" >/dev/null

echo "Done. Local image ready: ${TARGET_IMAGE}"
echo "Set ELASTIC_MCP_DOCKER_IMAGE=${TARGET_IMAGE}"
