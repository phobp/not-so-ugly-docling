# Stage 3 — The Portable (OpenShift)

The same stack as the Podman pod, split into standard OpenShift objects. No
hard-coded namespace, so it ports to **any** OpenShift cluster. You don't need
to own one — a sandbox (e.g. the RHDP demo environment) works.

## What's here

| File | Object(s) | Role |
|---|---|---|
| `configmap.yaml` | ConfigMap | Service URLs + model names (non-secret) |
| `secret.example.yaml` | Secret (template) | MaaS key — create the real one from `.env` |
| `imagestream.yaml` | ImageStream | Internal handle for the app image |
| `buildconfig.yaml` | BuildConfig | Builds the UBI9 app image in-cluster |
| `postgres.yaml` | Deployment + Service + PVC + SA | pgvector hybrid-search store |
| `docling.yaml` | Deployment + Service | docling-serve (CPU) |
| `ollama.yaml` | Deployment + Service + PVC | local embeddings |
| `app.yaml` | Deployment + Service + Route + PVC | Streamlit UI (TLS Route) |
| `ingest-job.yaml` | Job | ingestion (same image, different entrypoint) |

## Deploy

```bash
# 1. Project
oc new-project inl-docling

# 2. Secret (never committed) — from the same .env the laptop uses
oc create secret generic maas --from-env-file=.env

# 3. Core objects (ConfigMap, ImageStream, BuildConfig, Deployments, Services, Route)
oc apply -k deploy/openshift/base

# 4. Build the app image in-cluster from the local app/ dir (or wire Git in buildconfig.yaml)
oc start-build inl-rag-app --from-dir=app --follow

# 5. Pull the embedding model into Ollama (one time)
oc rollout status deploy/ollama
oc exec deploy/ollama -- ollama pull nomic-embed-text

# 6. Load the corpus -- TWO options, see "Loading the corpus" below
#    (a) live fetch Job, or (b) pre-stage from a laptop (recommended on
#    restricted/slow-egress clusters)

# 7. Open the app
oc get route inl-rag-app -o jsonpath='{"https://"}{.spec.host}{"\n"}'
```

## Loading the corpus

**Option A — live-fetch Job** (works when the cluster has fast, unthrottled
egress to osti.gov):
```bash
oc delete job inl-rag-ingest --ignore-not-found
oc apply -f deploy/openshift/base/ingest-job.yaml
oc logs -f job/inl-rag-ingest
```
The Job uses an **emptyDir at `/data`** (not a PVC): under the restricted SCC an
arbitrary UID can't write the container-root `/data`, and an EBS RWO PVC would
tie the Job to one node. `search_osti` retries transient OSTI connection resets.

**Option B — pre-stage from a working environment** (recommended for
restricted, metered, or disconnected clusters — and it models a real
disconnected install, where you stage data rather than pull from the public
internet at ingest time). Ingest once where egress is good (e.g. the laptop
Podman stack), then migrate the database:
```bash
# dump the ready corpus (Postgres 17 + pgvector both ends)
podman exec inl-rag-postgres pg_dump -U rag -d rag \
  --data-only --disable-triggers -t documents -t chunks > corpus.sql
# load into the cluster, then rebuild the BM25 stats
oc exec -i deploy/postgres -- psql -U rag -d rag -v ON_ERROR_STOP=1 < corpus.sql
oc exec deploy/postgres -- psql -U rag -d rag \
  -c "REFRESH MATERIALIZED VIEW term_df; REFRESH MATERIALIZED VIEW corpus_stats;"
```
> Note observed on a sandbox cluster: OSTI's JSON search API is fast, but some
> fulltext PDFs are large (45-94 MB) and the download backend throttles rapid
> requests after the search burst, so the live Job skipped them. Option B
> sidesteps this and guarantees the cluster corpus matches your rehearsed demo.

## Verify

```bash
oc get pods                     # postgres, docling, ollama, inl-rag-app all Running
oc get route inl-rag-app        # browse the HTTPS URL
```
In the UI: ask a grounded question (expect citations), ask "boiling point of
tungsten" (expect a refusal), and open the Search Showdown.

## Honest notes / known considerations (verify per cluster)

- **Postgres under restricted SCC.** The community `pgvector/pgvector` image
  expects to own its data dir. If the `postgres` pod crash-loops on the default
  `restricted-v2` SCC, grant anyuid to its ServiceAccount **[verify cluster policy]**:
  ```bash
  oc adm policy add-scc-to-user anyuid -z inl-rag-postgres
  oc rollout restart deploy/postgres
  ```
  For a hardened/production path, use an operator-managed Postgres
  (CloudNativePG or Crunchy) with pgvector enabled instead.
- **RWO PVC sharing.** `inl-rag-pdfs` is ReadWriteOnce and mounted by both the
  app and the ingest Job. On most clusters they land on the same node and
  co-mount fine; if not, schedule them together or use RWX storage. **[verify]**
- **Ollama writable HOME.** Set to `/models` (the PVC) so the restricted SCC's
  assigned fsGroup can write. If your storage class doesn't honor fsGroup, the
  first `ollama pull` may fail — use RWX or adjust the storage class. **[verify]**
- **Air-gapped / disconnected.** All images (UBI, pgvector, docling-serve-cpu,
  ollama) must be mirrored to your internal registry first. docling-serve-cpu
  bakes its layout/table models in; confirm the chunking tokenizer is present
  offline. **[verify]**
- **Compliance.** FedRAMP / DoD SRG IL / STIG posture is a property of the
  TARGET cluster, not of these manifests. **[verify] before asserting to INL.**

## Phase 2 — in-boundary model (the strategic upsell)

Swap MaaS for a model self-hosted on **OpenShift AI** (vLLM/KServe): change only
`LLM_BASE_URL` / `LLM_API_KEY` in the Secret — no code change. Do the same for
embeddings (`EMBED_*`) and re-run the ingest Job with `--reembed`. Now the
documents, the questions, and the model inference all stay inside the boundary.
