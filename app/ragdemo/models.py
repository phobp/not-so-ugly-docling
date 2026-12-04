"""Model access through the OpenAI-compatible API.

WHY the OpenAI SDK if we don't use OpenAI? The OpenAI REST API became the
de facto industry standard. Red Hat MaaS (LiteMaaS), vLLM, Red Hat AI Inference
Server, OpenShift AI, Ollama, and Llama Stack all speak it. Coding to this
interface is what makes the models swappable: change a base URL, not code.
"""
from functools import lru_cache

from openai import OpenAI

from . import config

# nomic-embed-text was trained with task prefixes. Documents and queries get
# DIFFERENT prefixes so the model knows which side of the search each text is
# on. Forgetting them silently lowers retrieval quality.
DOC_PREFIX = "search_document: "
QUERY_PREFIX = "search_query: "


@lru_cache
def _embed_client() -> OpenAI:
    return OpenAI(base_url=config.EMBED_BASE_URL, api_key=config.EMBED_API_KEY)


@lru_cache
def _llm_client() -> OpenAI:
    return OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=120)


def _embed(texts: list[str]) -> list[list[float]]:
    resp = _embed_client().embeddings.create(model=config.EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


def embed_documents(texts: list[str], batch_size: int = 16) -> list[list[float]]:
    out: list[list[float]] = []
    for i in range(0, len(texts), batch_size):
        out.extend(_embed([DOC_PREFIX + t for t in texts[i : i + batch_size]]))
    return out


def embed_query(text: str) -> list[float]:
    return _embed([QUERY_PREFIX + text])[0]


def chat(messages: list[dict], temperature: float = 0.1, max_tokens: int = 900) -> str:
    resp = _llm_client().chat.completions.create(
        model=config.LLM_MODEL, messages=messages,
        temperature=temperature, max_tokens=max_tokens,
    )
    return resp.choices[0].message.content
