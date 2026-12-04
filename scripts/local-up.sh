#!/usr/bin/env bash
# Build the app image and start the full stack in Podman.
#   ./scripts/local-up.sh
set -euo pipefail
cd "$(dirname "$0")/.."

[[ -f .env ]] || { echo "Missing .env (copy .env.example)"; exit 1; }
set -a; . ./.env; set +a

# Guard: replacing the pod kills an in-progress ingest (it's resumable, but surprising).
if podman top inl-rag-app args 2>/dev/null | grep -q 'ragdemo.ingest' && [[ -z "${FORCE:-}" ]]; then
  echo "An ingest is running in inl-rag-app. Wait for it, or re-run with FORCE=1."; exit 1
fi

echo "==> Building app image (UBI9 Python)"
podman build -q -t localhost/inl-rag-app:latest app/

echo "==> Generating Secret from .env (deploy/local/.secret.yaml, gitignored)"
b64() { printf '%s' "$1" | base64 | tr -d '\n'; }
# Embedding defaults point at the in-pod Ollama unless .env overrides them.
cat > deploy/local/.secret.yaml <<EOF
apiVersion: v1
kind: Secret
metadata: {name: maas}
type: Opaque
data:
  LLM_BASE_URL: $(b64 "$LLM_BASE_URL")
  LLM_API_KEY: $(b64 "$LLM_API_KEY")
  LLM_MODEL: $(b64 "${LLM_MODEL:-llama-scout-17b}")
  EMBED_BASE_URL: $(b64 "${EMBED_BASE_URL:-http://localhost:11434/v1}")
  EMBED_API_KEY: $(b64 "${EMBED_API_KEY:-not-needed}")
  EMBED_MODEL: $(b64 "${EMBED_MODEL:-nomic-embed-text}")
EOF

echo "==> Starting pod (podman kube play)"
podman kube play --replace deploy/local/.secret.yaml >/dev/null
podman kube play --replace deploy/local/pod.yaml >/dev/null

echo "==> Waiting for services"
until podman exec inl-rag-postgres pg_isready -U rag -q 2>/dev/null; do sleep 2; done; echo "    postgres ready"
until curl -sf localhost:5001/health >/dev/null; do sleep 2; done;                    echo "    docling ready"
until curl -sf localhost:11434/api/version >/dev/null; do sleep 2; done;              echo "    ollama ready"

if [[ -z "${EMBED_BASE_URL:-}" ]]; then
  echo "==> Pulling nomic-embed-text into local Ollama (~270MB, cached in a volume)"
  podman exec inl-rag-ollama ollama pull nomic-embed-text >/dev/null 2>&1
fi

echo
echo "Stack is up:"
echo "  App:          http://localhost:8501"
echo "  Docling UI:   http://localhost:5001/ui"
echo "Next: ./scripts/ingest.sh [max_docs]"
