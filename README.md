# The Not So Ugly Docling

A three-stage pre-sales demo for **Idaho National Laboratory (INL / DOE)** that
turns real INL research papers into a grounded, cited, self-hostable AI assistant —
starting with the *ugly* command-line way and ending *pretty* and portable.

Full design, rationale, talk track, and architecture diagrams: **[`docs/spec.md`](docs/spec.md)**.

| Stage | Nickname | What it is |
|---|---|---|
| **1** | **The Ugly** | CLI Python: fetch INL papers from OSTI, run Docling, show naive extraction vs. Docling. |
| **2** | **The Pretty** | Docling-serve + pgvector hybrid RAG + Llama 4 Scout (MaaS), on Podman, with citations. |
| **3** | **The Portable** | The same pod, redeployed to any OpenShift cluster. |

## Quickstart — Stage 1 (the ugly)

```bash
cd ~/not-so-ugly-docling
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt
source .venv/bin/activate

python stages/01_ugly/fetch_inl.py --rows 10 --out data/pdfs
python stages/01_ugly/naive_vs_docling.py data/pdfs/<id>.pdf data/out/<id>   # the money shot
python stages/01_ugly/docling_batch.py data/pdfs --out data/out
```

Stage 1 needs no API keys and no containers — just the public OSTI API and Docling.
Stages 2 and 3 are built next; see `docs/spec.md` §7–§8.

## Status

- [x] Spec (`docs/spec.md`)
- [x] Stage 1 — the ugly CLI (`stages/01_ugly/`) · **verified end-to-end on real INL papers**
- [x] Stage 2 — Podman RAG app (`app/`, `deploy/local/`, `scripts/`) · built; needs a live run with `.env`
- [x] Stage 3 — OpenShift manifests (`deploy/openshift/`) · built; `kustomize` validates (17 objects)

See `docs/spec.md` for the full design, talk track, and diagrams, and the per-stage
READMEs (`stages/01_ugly/`, `deploy/local/`, `deploy/openshift/`) for run steps.
