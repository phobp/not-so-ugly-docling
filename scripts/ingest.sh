#!/usr/bin/env bash
# Run the ingestion pipeline inside the app container (on OpenShift this is a Job).
#   ./scripts/ingest.sh [max_docs]
set -euo pipefail
podman exec inl-rag-app python -m ragdemo.ingest --max-docs "${1:-10}" "${@:2}"
