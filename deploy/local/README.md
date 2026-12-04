# Stage 2 — The Pretty (Podman + RAG)

The "not-so-ugly" stage: Docling is now a **service**, feeding a grounded,
cited RAG assistant over the INL corpus — all running on your laptop in one
Podman pod. No cloud for documents or embeddings; only the generation call
goes to MaaS (and in Phase 2 that moves in-boundary too).

## Components (one pod, talking over localhost)

| Container | Image | Role |
|---|---|---|
| `postgres` | `pgvector/pgvector:pg17` | vector + keyword hybrid search |
| `docling` | `docling-serve-cpu:latest` | convert + chunk PDFs over REST |
| `ollama` | `ollama/ollama:latest` | local `nomic-embed-text` embeddings |
| `app` | `localhost/inl-rag-app` (UBI9) | Streamlit UI + ingest entrypoint |

## Prereqs

- Podman with a VM of **~8 GiB / 6 CPUs** (`podman machine set --memory 8192 --cpus 6`).
- A `.env` (copy `.env.example`) with your MaaS `LLM_BASE_URL` / `LLM_API_KEY`.
  Never paste the key into chat; `.env` is gitignored.

## Run

```bash
cd ~/not-so-ugly-docling
./scripts/local-up.sh        # build UBI image, make Secret from .env, start the pod
./scripts/ingest.sh 10       # fetch 10 INL papers -> docling chunk -> embed -> load
open http://localhost:8501   # Ask / Search Showdown / Docling live / Corpus
./scripts/local-down.sh      # stop (add --volumes to wipe DB, models, PDFs)
```

Endpoints: UI `:8501` · docling-serve UI `:5001/ui` · Postgres `:5432` · Ollama `:11434`.

## Talk track

> "Same Docling as the ugly stage — but now it's a service, and everything you
> see runs on this laptop. I ask about `TRISO` fuel: keyword search nails the
> exact term that meaning-search alone would rank lower; hybrid gets both. The
> answer comes back **with citations to the page and section**. Now I ask
> something outside the corpus — and it **refuses** instead of inventing an
> answer. For a lab where a wrong number matters, that refusal is the feature.
> And note: we didn't train the model — this is **RAG**. Update it by dropping in
> a new PDF, not by a retraining run."

## Known gotchas

- `local-up.sh` uses `kube play --replace`, which **kills a running ingest**
  (there's a guard; override with `FORCE=1`).
- First `ingest` run pulls `nomic-embed-text` (~270 MB) into the Ollama volume.
- docling-serve wants memory; if a long paper OOM-kills it, the ingest waits and
  retries. Keep the Podman VM at ~8 GiB.
- Embeddings run locally because the MaaS key is scoped to `llama-scout-17b`.
  To move them to MaaS: set `EMBED_*` in `.env`, then `./scripts/ingest.sh 10 --reembed`.
