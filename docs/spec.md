# The Not So Ugly Docling — Demo Specification

**Customer:** Idaho National Laboratory (INL), U.S. Department of Energy
**Presenter:** Red Hat Solution Architect (pre-sales)
**Date:** 2026-12-01
**Status:** Spec — read and approve before I build the stages.

> Compliance, accreditation, and program-name claims below are marked **[verify]**. Do not repeat them to the customer as fact until confirmed. The audience is technical; be honest about limitations.

---

## 1. The one-sentence pitch

> "I'll take real Idaho National Lab research papers off DOE's public repository, show you the *ugly* way to read them with a machine, then the *not-so-ugly* way — a grounded, cited, self-hostable RAG assistant you can stand up on any OpenShift cluster, GPU-free, with nothing leaving your boundary."

The title, **"The Not So Ugly Docling,"** is the arc of the demo: we start ugly on purpose so the "pretty" payoff is obvious and earned.

---

## 2. What we're demonstrating, and why in three stages

| Stage | Nickname | What the audience sees | What it proves |
|---|---|---|---|
| **1** | **The Ugly** | A plain Python script on the command line: fetch up to 10 INL papers from OSTI, run them through Docling, dump structured output (Markdown, tables, JSON). Side-by-side with naive `pdftotext`. | Docling's *core document-understanding* value, with zero platform magic. This is the "aha." |
| **2** | **The Pretty** | The same Docling, now a service in a Podman pod, feeding a **RAG** app that answers questions over the INL corpus using **Llama 4 Scout** — with **page/section citations** and honest refusals. | A real, grounded AI use case running **entirely on the laptop**, no cloud, no GPU. |
| **3** | **The Portable** | The *exact same* pod, redeployed to OpenShift with a handful of manifests. | Laptop → cluster is a packaging change, not a rewrite. This is the Red Hat portfolio close. |

The pedagogy (from prior DOE work): **run a step → inspect the result → explain it → give the talk track.** Stage 1 is deliberately primitive so the contrast lands.

---

## 3. Audience context: why INL specifically cares

INL is DOE's lead **nuclear energy** lab and a major **critical-infrastructure cybersecurity** center. Its public output (seen live in the OSTI query) is dense: reactor physics, isotope notation (`¹³³ᵐXe`), high-temperature electrolysis, treaty-monitoring instrumentation — **tables, equations, multi-column layouts, and footnotes**. That is precisely the content naive text extraction mangles.

Three themes to hit repeatedly, because they are how a federal/DOE buyer scores this:

1. **Sovereignty / disconnected operation.** Docling runs locally; the model can be self-hosted. In the "pretty" and "portable" stages, *the document bytes and the questions never have to leave the accreditation boundary.* This is the difference between "a neat chatbot" and "something we could actually run on a controlled network." (Air-gapped/IL-level accreditation specifics: **[verify]**.)
2. **Trust and auditability.** Every answer is **grounded in the source papers with citations**, and the system **refuses** when the corpus doesn't support an answer. For a mission where a wrong number matters, "show me the page" beats "trust the model."
3. **No lock-in, portable ATO.** Open-source components on **OpenShift** mean build-once / run-on-any-cluster — including whatever accredited environment INL already operates. (FedRAMP / DoD SRG IL4/5 posture of a *specific* cluster: **[verify]**.)

---

## 4. The tools and solutions — what, why it exists, why DOE cares

For each: **What it is → Why it exists → Why we use it here → Why a federal/DOE customer cares.**

### 4.1 Docling (the star)
- **What:** An open-source document-conversion toolkit (originally IBM Research, now under the **LF AI & Data Foundation**; MIT-licensed). It turns PDFs/Office/HTML/images into a structured `DoclingDocument` — reading order, headings, **tables as real tables**, figures, code, and formulas — and exports to Markdown, JSON, or RAG-ready chunks.
- **Why it exists:** Naive extraction (`pdftotext`, copy-paste) returns a flat stream that **destroys layout** — table cells smear into word salad, multi-column text interleaves, reading order breaks. LLMs then ingest garbage. Docling applies layout-analysis and table-structure models (**Heron** layout, **TableFormer** tables) to recover meaning.
- **Why here:** It is the entire thesis of the demo. Stage 1 shows raw Docling; Stages 2–3 use **docling-serve** (its REST server) so the app needs no ML libraries.
- **DOE value:** INL's PDFs are table- and equation-heavy; garbage-in = wrong answers. Docling is **open, auditable, and runs locally/CPU-only** — no SaaS document pipeline, no data egress.

### 4.2 Python + the OSTI / DOE PAGES API
- **What:** A thin Python fetcher hitting `https://www.osti.gov/pages/api/v1/records` (the API behind the semantic-search page the customer linked). No key required. Each record's `links[rel=fulltext]` is a direct PDF (`/servlets/purl/<id>`).
- **Why it exists:** OSTI (DOE Office of Scientific and Technical Information) is DOE's official repository of lab research.
- **Why here:** It gives us **real, public, INL-authored** source material — credible and relevant, not toy data.
- **DOE value:** The demo speaks their language with their own papers. In production the same ingestion pattern points at an *internal* document store instead of OSTI.

### 4.3 RAG (Retrieval-Augmented Generation) — the pattern
- **What:** Instead of asking an LLM to answer from memory, we **retrieve** the most relevant passages from a trusted corpus and put them *in the prompt* as numbered sources; the model answers **only** from those and cites them.
- **Why it exists:** Plain LLMs **hallucinate** and have a frozen knowledge cutoff. RAG grounds answers in your current, authoritative documents.
- **Why here:** It converts "a clever model" into "a trustworthy assistant over INL's own literature."
- **DOE value:** Grounding + citations + refusal = **auditable, defensible answers**. No fine-tuning of the model on sensitive data is required — the knowledge lives in the retrievable corpus you control.

> **Naming note for the talk track:** the customer said "training the model." We are **not** fine-tuning/retraining Llama. We are doing **RAG** — the far more appropriate pattern for a document Q&A use case (cheaper, updatable in seconds, no risk of baking sensitive text into weights). I'll frame this explicitly as a teaching moment: *"You almost never want to 'train' for this — here's why RAG is the right tool."*

### 4.4 Llama 4 Scout 17B via Red Hat MaaS (LiteMaaS)
- **What:** `llama-scout-17b` served through Red Hat's **Models-as-a-Service** portal (`maas-rhdp-frontend.apps.maas.redhatworkshops.io`), exposed over an **OpenAI-compatible** API. Llama 4 Scout is a 17B-active mixture-of-experts model with a long context window — strong at reading long retrieved passages.
- **Why it exists:** MaaS lets teams consume shared, governed models behind one gateway (keys, quotas, metering) instead of each team hosting their own.
- **Why here:** It's the generation engine, and it's what INL can reach today for the demo.
- **DOE value:** The app talks to it purely via an **env-var base URL + key**. The identical app can later point at a model **self-hosted on OpenShift AI** (vLLM/KServe) inside the boundary — *one config change, no code change*. That migration path (MaaS → in-boundary vLLM) is the strategic story.

### 4.5 PostgreSQL + pgvector — hybrid search (vector + BM25, fused with RRF)
- **What:** One Postgres database doing both **semantic/vector** search (`pgvector`, HNSW index) and **keyword/BM25** search (Postgres full-text + IDF), fused with **Reciprocal Rank Fusion (RRF)**.
- **Why it exists:** Vector search alone misses exact strings — part numbers, isotope labels like `¹³³ᵐXe`, acronyms. Keyword search alone misses paraphrase. **Hybrid gets both.**
- **Why here:** INL content is full of precise technical tokens; this is where hybrid visibly wins (proven in prior DOE work: an exact-match query the vector-only system buried at rank #22, BM25 pulled to #1).
- **DOE value:** **One component, already in every federal data center.** No new exotic vector-DB to accredit. Carries forward to OpenShift AI's data layer unchanged.

### 4.6 Embeddings — nomic-embed-text via Ollama
- **What:** A local embedding model (768-dim) turning chunks and queries into vectors.
- **Why here / why local:** The MaaS key is scoped to `llama-scout-17b` only, so embeddings run locally via **Ollama** — which also makes a cleaner **"everything on your laptop / in your boundary"** story. Swappable to a MaaS/self-hosted embedding endpoint via env vars. **[verify: current MaaS key scope.]**
- **DOE value:** Embedding is where every chunk of your document is turned into numbers — doing it locally means **the corpus never leaves the boundary to be indexed.**

### 4.7 Streamlit (the "pretty" face)
- **What:** A small Python web UI: Ask (with citations), Search Showdown (vector vs keyword vs hybrid, side by side), Docling-live (upload a PDF, naive vs Docling), Corpus view.
- **Why here:** It makes the invisible visible — the audience *sees* retrieval ranks and citations, which is what sells grounding.
- **DOE value:** A demo artifact, not the product — but it shows the pattern is only a few hundred lines on top of open components.

### 4.8 Podman (Stage 2 runtime)
- **What:** A **daemonless, rootless** container engine. `podman kube play` runs **Kubernetes YAML** locally.
- **Why it exists:** Docker's daemon runs as root — a hardening and multi-tenant problem. Podman runs containers as your user, no privileged daemon.
- **Why here:** Rootless security *and* a laptop-to-cluster bridge: the same Kubernetes YAML that runs the pod locally is a short hop from OpenShift manifests.
- **DOE value:** **Rootless = smaller attack surface** (resonates with INL's security posture). And the Kube-YAML authoring means the laptop demo is genuinely representative of the cluster deployment.

### 4.9 UBI 9 (Universal Base Image) + OpenShift
- **What:** Red Hat **UBI 9** (freely redistributable, enterprise-maintained base image, `python-312`) as the app image; **OpenShift** as the Stage-3 platform — Deployments, Services, Routes (TLS), Jobs (ingest), Kustomize, BuildConfig.
- **Why it exists:** OpenShift is enterprise Kubernetes with security defaults (**restricted SCC** — containers run as a random non-root UID), integrated build/registry/routing, and a consistent platform across data center, cloud, and edge/disconnected.
- **Why here:** It's the portability and production story — and the app image is already written to run non-root so it drops into the restricted SCC.
- **DOE value:** **Build once, run on any accredited OpenShift** (incl. disconnected/edge — relevant to INL's distributed sites). Supported, patchable supply chain (UBI). OpenShift's federal footprint (FedRAMP/IL posture) is a known quantity — **[verify specifics per target cluster].**

---

## 5. Architecture

### 5.1 The three stages at a glance

```mermaid
flowchart LR
    subgraph S1["Stage 1 — The Ugly (CLI)"]
        direction TB
        A1[OSTI PAGES API] --> B1[fetch_inl.py]
        B1 --> C1[(up to 10 INL PDFs)]
        C1 --> D1[docling CLI / script]
        D1 --> E1[Markdown + tables + JSON]
        C1 -. contrast .-> F1[naive pdftotext<br/>= word salad]
    end

    subgraph S2["Stage 2 — The Pretty (Podman + RAG)"]
        direction TB
        A2[docling-serve] --> B2[Postgres + pgvector<br/>vector + BM25]
        C2[Ollama nomic embeddings] --> B2
        B2 --> D2[RAG app: retrieve to RRF]
        D2 --> E2[Llama 4 Scout - MaaS]
        E2 --> F2[Answer with citations]
    end

    subgraph S3["Stage 3 — The Portable (OpenShift)"]
        direction TB
        G3[Same pod, as manifests] --> H3[Deployments + Services]
        H3 --> I3[Route TLS]
        H3 --> J3[Ingest Job]
    end

    S1 ==> S2 ==> S3
```

### 5.2 Stage 2 / 3 runtime data flow (the RAG loop)

```mermaid
flowchart TD
    subgraph Ingest["Ingestion (one-time / on new docs)"]
        OSTI[OSTI PAGES API] --> ING[ingest]
        ING -->|PDF| DS[docling-serve<br/>convert + HybridChunker]
        DS -->|chunks| EMB[nomic-embed-text<br/>'search_document:']
        EMB --> PG[(Postgres<br/>chunks: embedding vector 768 + tsvector)]
    end

    subgraph Query["Query time"]
        U[User question] --> UI[Streamlit UI]
        UI --> QE[embed query<br/>'search_query:']
        QE --> VEC[vector top-20]
        UI --> BM[BM25 top-20]
        VEC --> RRF[RRF fuse to top-6]
        BM --> RRF
        RRF --> P[prompt with numbered sources]
        P --> LLM[Llama 4 Scout via MaaS]
        LLM --> ANS[Answer with n citations<br/>or honest refusal]
        ANS --> UI
    end

    PG -.-> VEC
    PG -.-> BM
```

### 5.3 Why this shape (key decisions, carried from proven DOE work)

| Decision | Why |
|---|---|
| Postgres+pgvector over a dedicated vector DB | One component = vector **and** keyword; already in every federal DC; carries to OpenShift AI. |
| BM25 with real IDF (not just `ts_rank`) | Plain Postgres ranking lacks IDF and buries exact-match hits; BM25 fixes the centerpiece "exact token" demo moment. |
| docling-serve (REST) not in-app ML libs | App image stays tiny; no model downloads in the app; clean OpenShift footprint. |
| One image, two entrypoints (UI + ingest) on UBI 9 | On OpenShift: a **Deployment** + a **Job**, both non-root under restricted SCC. |
| `podman kube play` with Kube YAML | The laptop demo *is* nearly the cluster manifest. |
| Everything via env vars | MaaS → self-hosted model, or Ollama → MaaS embeddings, is a **config change**. |

---

## 6. The talk track

### Opening (30 sec)
> "Idaho National Lab publishes some of the densest technical PDFs in the DOE complex — reactor data, isotopes, big results tables. I'm going to try to get a machine to *read* them two ways. First the ugly way, so you see the problem everyone hits. Then the not-so-ugly way — something you could actually run on your own network."

### Stage 1 — The Ugly
> "Here's the naive approach: `pdftotext` on a real INL paper. Look at this table — it's word salad. Rows and columns are gone; an LLM fed this will confidently give you wrong numbers.
>
> Now the *same* PDF through Docling, from the command line — no platform, no magic. Look: the table is a real table, headings are headings, reading order is intact, and I can export Markdown or structured JSON. **That** is the raw material an AI needs. This is 'ugly' only because it's a script — the capability is already impressive."

### Stage 2 — The Pretty
> "Now let's make it useful. Everything you see is running **on this laptop** in a Podman pod — no cloud. Docling is a service now, feeding a search index that does *both* meaning-based and exact-keyword search. Watch: I ask about `¹³³ᵐXe` — keyword search nails the exact isotope that meaning-search alone would miss. Hybrid gets both.
>
> I ask a real question; the answer comes back **with citations to the page and section**. Now I ask something the papers don't cover — and it **refuses** instead of making something up. That refusal is the most important feature in this whole demo for a mission like yours.
>
> One thing on terminology: we didn't 'train' the model — we did **RAG**. The model's knowledge comes from *your documents at query time*, which means you update it by dropping in a new PDF, not by a retraining run, and no sensitive text ever gets baked into the weights."

### Stage 3 — The Portable
> "Same pod. To go to OpenShift I didn't rewrite anything — I wrote a handful of manifests. The image already runs as a non-root user, so it drops straight into OpenShift's restricted security context. Ingestion becomes a Job, the UI a Deployment, and a Route gives it TLS.
>
> And the model? Today it's Red Hat's Models-as-a-Service. The app reaches it through one environment variable. The day you want that model **inside your boundary** on OpenShift AI, you change the URL — not the code. Build once, run on any accredited cluster, GPU-free. That's the whole portability story."

### Close (federal value)
> "Three things to take away: it runs **in your boundary** with nothing leaking out; every answer is **grounded and cited** or honestly refused; and it's **open-source on OpenShift**, so it ports to whatever accredited environment you already run. The ugly part was a script. The not-so-ugly part is a pattern you can actually field."

---

## 7. How to run the demo

> Prereqs: macOS (Apple Silicon ok), Podman Desktch with a VM of **~8 GiB / 6 CPUs**, Python 3.12 + `uv`, and a MaaS API key for `llama-scout-17b` in `.env` (never pasted into chat; `.env` is gitignored). Values confirmed against prior DOE build; INL ingest is the new part.

### Stage 1 — The Ugly (CLI)
```bash
cd ~/not-so-ugly-docling
uv venv .venv --python 3.12 && uv pip install --python .venv/bin/python -r requirements.txt
# fetch up to 10 INL papers from OSTI
python stages/01_ugly/fetch_inl.py --rows 10 --out data/pdfs
# naive vs Docling, side by side, on one paper
python stages/01_ugly/naive_vs_docling.py data/pdfs/<id>.pdf
# batch: run all fetched PDFs through Docling, emit md + json
python stages/01_ugly/docling_batch.py data/pdfs --out data/out
```
*Inspect:* open a `data/out/*.md`, scroll to a table, compare to the naive dump. That's the money shot.

### Stage 2 — The Pretty (Podman + RAG)
```bash
./scripts/local-up.sh            # builds UBI image, generates Secret from .env, podman kube play
./scripts/ingest.sh 10           # fetch INL + docling chunk + embed + load (idempotent, resumable)
# open the UI
open http://localhost:8501       # Ask / Search Showdown / Docling-live / Corpus
./scripts/smoke-test.sh          # optional end-to-end check
./scripts/local-down.sh          # add --volumes to wipe data
```
Endpoints: UI `:8501` · docling-serve `:5001/ui` · Postgres `:5432` · Ollama `:11434`.

### Stage 3 — see §8.

---

## 8. Porting to OpenShift (Stage 3)

**Principle:** the laptop pod and the cluster differ only in packaging. We split the single pod into standard OpenShift objects. Target: **any** OpenShift cluster (we don't own one), so everything is parameterized and uses the restricted SCC — no privileged/root assumptions.

```mermaid
flowchart LR
    GIT[Git repo] --> BC[BuildConfig<br/>UBI9 app image]
    BC --> IS[ImageStream]
    IS --> DUI[Deployment: UI]
    IS --> JOB[Job: ingest]
    SEC[Secret from .env<br/>MaaS key + URLs] --> DUI
    SEC --> JOB
    PGO[Postgres+pgvector<br/>Deployment + PVC] --- DUI
    DSV[docling-serve<br/>Deployment, mem 8-12Gi] --- JOB
    OLL[Ollama embeddings<br/>Deployment + PVC] --- JOB
    DUI --> SVC[Service] --> RT[Route - TLS]
    RT --> USER[User browser]
```

**Steps:**
1. **Namespace & secrets.** `oc new-project inl-docling`; create the `Secret` from `.env` (`oc create secret generic maas --from-env-file=.env`). Never commit it.
2. **Build the image in-cluster.** `BuildConfig` from the Git repo using the UBI 9 `Containerfile` → `ImageStream`. (Or push a pre-built image to the cluster registry.) The image already runs **non-root**, satisfying the restricted SCC.
3. **Stateful backers.** Deploy `postgres+pgvector`, `docling-serve` (memory limit **8–12 Gi**), and `ollama`, each with a **PVC**. These mirror the Podman pod's containers.
4. **App Deployment + Service + Route.** The Streamlit UI as a Deployment, fronted by a Service and a TLS **Route**.
5. **Ingest as a Job.** Run the same image with the ingest entrypoint as a one-shot **Job** (re-runnable when new INL docs arrive).
6. **Wire config via env/Secret.** `LLM_MODEL=llama-scout-17b`, MaaS base URL + key, embed endpoint, Postgres DSN — all from the Secret/ConfigMap. **No code changes.**
7. **Kustomize** `base/` + overlays (`local-ish`, `openshift`) so the same manifests parameterize per cluster.
8. **Verify:** `oc get pods`, hit the Route, ask a grounded question, confirm citations + a refusal.

**Phase 2 (future, the strategic upsell):** swap MaaS for a model **self-hosted on OpenShift AI** (vLLM/KServe) — change the base-URL env var only. Same for embeddings. This is how "nothing leaves the boundary" becomes literally true end-to-end.

---

## 9. Risks, limitations, and open items (be honest with INL)

- **"Training" vs RAG** — explicitly reframe (see §4.3). Don't let the customer leave thinking we fine-tuned Llama.
- **OCR / scanned PDFs** — Docling OCR is ~10× slower and memory-heavy; born-digital INL PDFs are fine. Scanned-doc path is a known rough edge **[verify on INL corpus]**.
- **MaaS key scope** — currently `llama-scout-17b` only, so embeddings are local (Ollama). Fine, and arguably a better sovereignty story. **[verify current scope.]**
- **Memory** — docling-serve wants 8–12 Gi; set the limit on both Podman VM and the OpenShift Deployment or it can OOM on long papers.
- **Compliance claims** — every FedRAMP / DoD SRG IL / STIG / air-gap assertion is **[verify]** against the actual target cluster before stating it to the customer.
- **We don't own an OpenShift cluster** — Stage 3 is written to be cluster-agnostic and must be dry-run/validated (`oc apply --dry-run=server`, or on a sandbox like the RHDP demo environment) before presenting live.

---

## 10. Build plan (what I'll create once you approve this spec)

```
not-so-ugly-docling/
  docs/
    spec.md                 ← this file
    00-primer.md            concepts: what / why / federal value / talk tracks (optional, on request)
  stages/01_ugly/           fetch_inl.py, naive_vs_docling.py, docling_batch.py + README (talk track)
  app/ragdemo/              config, models (OpenAI-compatible), db (pgvector+BM25+RRF), retrieval, rag, ingest, ui
  app/Containerfile         UBI 9 python-312, non-root
  deploy/local/pod.yaml     podman kube play (postgres, docling, ollama, app + PVCs)
  deploy/openshift/         Kustomize base + overlay, BuildConfig, Deployments, Services, Route, Job, Secret
  scripts/                  local-up, ingest, smoke-test, local-down
  requirements.txt / .env.example / README.md / .gitignore
```

Much of `app/`, `scripts/`, and `deploy/local/` can be adapted from the proven `~/doe-docling-rag-demo` build (Argonne corpus) — the new work is the **INL ingest query**, the **Stage-1 "ugly" CLI scripts**, and the **OpenShift manifests** (not yet built there).

---

## 11. Appendix — established INL / OSTI facts

- **API:** `https://www.osti.gov/pages/api/v1/records?research_org=INL&rows=N` — no key. (This is the API behind the semantic-search page the customer linked.)
- Each record's fulltext PDF: `links[rel=fulltext].href` → `https://www.osti.gov/servlets/purl/<id>`.
- Confirmed live (2026-12-01): INL records returned incl. radioxenon treaty-monitoring, high-temperature electrolysis digital-twin control, solid-waste disc-screen sorting — table/equation-heavy, ideal for the Docling contrast.
- **Model:** `llama-scout-17b` via MaaS (`maas-rhdp-frontend.apps.maas.redhatworkshops.io`, LiteMaaS), OpenAI-compatible. Exact base URL + key from the MaaS portal (in `.env`).
- **docling-serve:** CPU image, native arm64; models baked in (Heron layout, TableFormer, EasyOCR/RapidOCR). Set `DOCLING_SERVE_MAX_SYNC_WAIT=900` for long papers.
```

---

**Next step:** review this spec. On your OK I'll build Stage 1 (the "ugly" CLI) first so we can see the Docling contrast on a real INL paper, then Stage 2, then the OpenShift manifests.
