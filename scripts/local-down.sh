#!/usr/bin/env bash
# Stop the stack. Add --volumes to also delete the database, models, and PDF cache.
set -euo pipefail
cd "$(dirname "$0")/.."
podman kube down deploy/local/pod.yaml || true
if [[ "${1:-}" == "--volumes" ]]; then
  podman volume rm -f inl-rag-pgdata inl-rag-ollama inl-rag-pdfs
fi
