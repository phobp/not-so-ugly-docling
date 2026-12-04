"""All configuration comes from environment variables.

WHY: the same container image runs on your laptop (Podman), on OpenShift with
Red Hat MaaS, and later on OpenShift AI with self-hosted models. Only the env
vars change, never the code. Locally, a .env file is loaded for convenience; on
OpenShift the values come from a ConfigMap + Secret.
"""
import os

from dotenv import find_dotenv, load_dotenv

load_dotenv(find_dotenv(usecwd=True))


def _env(key: str, default: str) -> str:
    return os.environ.get(key) or default


# --- Data services (in-cluster) ---
DATABASE_URL = _env("DATABASE_URL", "postgresql://rag:rag@localhost:5432/rag")
DOCLING_URL = _env("DOCLING_URL", "http://localhost:5001")

# --- Embedding model (OpenAI-compatible API) ---
# Default = nomic-embed-text in a local Ollama container. Point at MaaS (or
# OpenShift AI) by changing these three values.
EMBED_BASE_URL = _env("EMBED_BASE_URL", "http://localhost:11434/v1")
EMBED_API_KEY = _env("EMBED_API_KEY", "not-needed")
EMBED_MODEL = _env("EMBED_MODEL", "nomic-embed-text")
EMBED_DIM = int(_env("EMBED_DIM", "768"))

# --- Generation model (OpenAI-compatible API) ---
LLM_BASE_URL = _env("LLM_BASE_URL", "http://localhost:8000/v1")
LLM_API_KEY = _env("LLM_API_KEY", "not-needed")
LLM_MODEL = _env("LLM_MODEL", "llama-scout-17b")

# --- Retrieval knobs ---
TOP_K = int(_env("TOP_K", "6"))              # chunks handed to the LLM
CANDIDATES = int(_env("CANDIDATES", "20"))   # results per search leg before fusion
RRF_K = int(_env("RRF_K", "60"))             # standard RRF constant

# --- Ingestion ---
PDF_CACHE_DIR = _env("PDF_CACHE_DIR", "data/pdfs")
OSTI_RESEARCH_ORG = _env("OSTI_RESEARCH_ORG", "INL")  # Idaho National Laboratory
# Topic queries steer the corpus toward INL's signature research areas. Over-
# fetched and deduped by OSTI ID in ingest.py. Override with OSTI_QUERIES (";"-sep).
OSTI_QUERIES = _env(
    "OSTI_QUERIES",
    "TRISO nuclear fuel irradiation;spent nuclear fuel characterization;"
    "high temperature electrolysis hydrogen;microreactor advanced reactor;"
    "OpenMC reactor depletion simulation;digital twin reactor control;"
    "nuclear fuel performance modeling;molten salt reactor",
).split(";")
MAX_DOCS = int(_env("MAX_DOCS", "10"))
MAX_PAGES = int(_env("MAX_PAGES", "40"))     # skip long supplementary material
