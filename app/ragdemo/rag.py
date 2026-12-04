"""Retrieval-Augmented Generation: retrieve, augment the prompt, generate.

The model is told to answer ONLY from the numbered sources and to cite them.
This "grounding" instruction plus the citations is what turns a chatbot into
something a scientist can audit. We are NOT fine-tuning the model: the knowledge
comes from the retrieved INL documents at query time.
"""
from . import config, models, retrieval

REFUSAL = "I couldn't find that in the indexed INL documents."

SYSTEM_PROMPT = f"""You are a research assistant for Idaho National Laboratory scientists.
Answer the user's question using ONLY the numbered sources provided below.

Rules:
- Cite every factual claim with its source number in square brackets, e.g. [1] or [2][4].
- Preserve numbers, units, isotopes, and material names exactly as written in the sources.
- If the sources do not contain the answer, reply exactly:
  "{REFUSAL}"
- Do not use outside knowledge. Be concise and precise."""


def build_context(hits: list[retrieval.Hit]) -> str:
    blocks = []
    for i, h in enumerate(hits, start=1):
        blocks.append(f"[{i}] {h.title} | Section: {h.section} | {h.pages}\n{h.text}")
    return "\n\n---\n\n".join(blocks)


def answer(conn, question: str, mode: str = "hybrid", k: int = config.TOP_K) -> dict:
    hits = retrieval.search(conn, question, mode=mode, k=k)
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": f"SOURCES:\n\n{build_context(hits)}\n\nQUESTION: {question}"},
    ]
    if not hits:
        return {"answer": REFUSAL, "hits": [], "messages": messages}
    return {"answer": models.chat(messages), "hits": hits, "messages": messages}
