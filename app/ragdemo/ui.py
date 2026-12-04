"""Streamlit demo UI. Run: streamlit run app/ragdemo/ui.py

Tabs map to the demo acts:
  1. Ask       - grounded answers with citations (RAG)
  2. Showdown  - vector vs keyword vs hybrid, side by side
  3. Docling   - upload a PDF, compare naive extraction vs Docling
  4. Corpus    - what's indexed
"""
import io
import re
import time

import requests
import streamlit as st
from pypdf import PdfReader

from ragdemo import config, db, rag, retrieval

st.set_page_config(page_title="INL Research Assistant · Docling + Hybrid RAG on OpenShift",
                   page_icon="⚛️", layout="wide")

# Presets tuned to the INL nuclear/energy corpus. Adjust after ingest to match
# what actually landed in the index (see the Corpus tab).
# Verified against the 10-paper TRISO corpus (2026-12-03):
#   Avizo            -> keyword #1, vector #14  (exact tool name; keyword wins)
#   "how hot ..."    -> vector surfaces Thermal Analysis; keyword grabs setup chunks
#   silver/SiC       -> both contribute; hybrid floats the consensus chunk to #1
SHOWDOWN_PRESETS = {
    "Exact tool name (keyword wins)": "Avizo",
    "Paraphrase (vector wins)": "how hot did the fuel get during the test",
    "Mixed (hybrid gets both)": "silver release through the SiC layer",
}
ASK_PRESETS = [
    "What did the AGR-5/6/7 experiments reveal about TRISO fuel performance?",
    "How is silver (Ag-110m) release modeled in TRISO fuel?",
    "How was machine learning used to characterize TRISO fuel cross-sections?",
    "What is the boiling point of tungsten?",  # out-of-corpus: should refuse
]


@st.cache_resource
def get_conn():
    return db.connect()


def hit_card(h: retrieval.Hit, idx: int | None = None, show_ranks: bool = True):
    label = f"[{idx}] " if idx else ""
    ranks = " · ".join(f"{m} #{r}" for m, r in sorted(h.ranks.items())) if show_ranks else ""
    with st.expander(f"{label}{h.title[:90]}  —  {h.pages}", expanded=False):
        st.caption(f"**Section:** {h.section}  |  **Retrieved by:** {ranks or '—'}  |  score {h.score:.4f}")
        st.markdown(h.text)
        st.markdown(f"[Open in DOE PAGES (OSTI {h.osti_id})]({h.url})")


def link_citations(text: str) -> str:
    return re.sub(r"\[(\d+)\]", r"**[\1]**", text)


# ---------------------------------------------------------------- header
st.title("⚛️ INL Research Assistant")
st.caption("Idaho National Laboratory papers from DOE PAGES · Docling document conversion · "
           "PostgreSQL hybrid search · Red Hat OpenShift")

try:
    conn = get_conn()
    s = db.stats(conn)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Papers", s["documents"])
    c2.metric("Pages processed", s["pages"])
    c3.metric("Chunks indexed", s["chunks"])
    c4.metric("Generation model", config.LLM_MODEL)
except Exception as e:
    st.error(f"Database not reachable: {e}")
    st.stop()

tab_ask, tab_show, tab_doc, tab_corpus = st.tabs(
    ["💬 Ask", "🥊 Search showdown", "📄 Docling live", "📚 Corpus"])

# ---------------------------------------------------------------- 1. Ask
with tab_ask:
    st.subheader("Ask a research question")
    st.caption("Answers come only from the indexed INL papers, with citations to the section and page.")
    preset = st.selectbox("Try an example", ["(type your own)"] + ASK_PRESETS)
    q = st.text_input("Question", value="" if preset.startswith("(") else preset)
    col_a, col_b = st.columns([1, 3])
    mode = col_a.radio("Retrieval", ["hybrid", "vector", "keyword"], horizontal=False)
    k = col_a.slider("Chunks sent to LLM", 2, 12, config.TOP_K)
    if q and col_b.button("Ask", type="primary"):
        t0 = time.time()
        with st.spinner("Retrieving passages and generating a grounded answer..."):
            result = rag.answer(conn, q, mode=mode, k=k)
        col_b.markdown(link_citations(result["answer"]))
        col_b.caption(f"{time.time() - t0:.1f}s · {mode} retrieval · {len(result['hits'])} sources")
        st.markdown("#### Sources")
        for i, h in enumerate(result["hits"], 1):
            hit_card(h, i)
        with st.expander("🔍 Under the hood: the exact prompt sent to the LLM"):
            for m in result["messages"]:
                st.markdown(f"**{m['role'].upper()}**")
                st.code(m["content"], language=None)

# ---------------------------------------------------------------- 2. Showdown
with tab_show:
    st.subheader("Vector vs. keyword vs. hybrid search")
    st.caption("Same question, three retrieval strategies. Watch where each one succeeds or fails.")
    cols = st.columns(len(SHOWDOWN_PRESETS))
    for col, (label, pq) in zip(cols, SHOWDOWN_PRESETS.items()):
        if col.button(label, width="stretch"):
            st.session_state["sq"] = pq
    sq = st.text_input("Search query", key="sq")
    if sq:
        results = {
            "🧭 Vector (meaning)": retrieval.vector_search(conn, sq)[:5],
            "🔤 Keyword (exact words)": retrieval.keyword_search(conn, sq)[:5],
            "⚡ Hybrid (RRF fusion)": retrieval.hybrid_search(conn, sq, k=5),
        }
        for col, (name, hits) in zip(st.columns(3), results.items()):
            col.markdown(f"**{name}**")
            if not hits:
                col.warning("No results")
            for i, h in enumerate(hits, 1):
                snippet = h.text[:260].replace("\n", " ")
                ranks = " · ".join(f"{m} #{r}" for m, r in sorted(h.ranks.items()))
                col.markdown(f"**{i}. {h.title[:70]}**  \n_{h.section[:60]} · {h.pages}_  \n"
                             f"<small>{snippet}…</small>  \n<small>`{ranks}`</small>",
                             unsafe_allow_html=True)
                col.divider()
        with st.expander("🔍 Under the hood: the SQL behind each strategy"):
            st.markdown("**Vector search** (pgvector cosine distance, HNSW index)")
            st.code(retrieval.VECTOR_SQL.strip(), language="sql")
            st.markdown("**Keyword search** (Postgres full-text + BM25, GIN index)")
            st.code(retrieval.KEYWORD_SQL.strip(), language="sql")
            st.markdown(f"**Hybrid**: Reciprocal Rank Fusion, `score = Σ 1 / ({config.RRF_K} + rank)` "
                        "across both lists. See `retrieval.py`.")

# ---------------------------------------------------------------- 3. Docling live
with tab_doc:
    st.subheader("Docling live: naive extraction vs. structure-aware conversion")
    st.caption(f"Runs on CPU in docling-serve at {config.DOCLING_URL}. No document leaves the cluster.")
    up = st.file_uploader("Upload a PDF", type=["pdf"])
    max_pages = st.slider("Pages to convert", 1, 30, 8)
    if up and st.button("Convert", type="primary"):
        data = up.getvalue()
        left, right = st.columns(2)
        reader = PdfReader(io.BytesIO(data))
        naive = "\n".join((p.extract_text() or "") for p in reader.pages[:max_pages])
        left.markdown("**Naive text extraction (pypdf)**")
        left.text_area("naive", naive, height=600, label_visibility="collapsed")
        with st.spinner("Docling: layout analysis, reading order, table structure..."):
            t0 = time.time()
            r = requests.post(f"{config.DOCLING_URL}/v1/convert/file",
                              files={"files": (up.name, data, "application/pdf")},
                              data={"to_formats": ["md", "json"], "do_ocr": "false",
                                    "page_range": [1, max_pages], "image_export_mode": "placeholder"},
                              timeout=900)
            r.raise_for_status()
            doc = r.json()["document"]
        dj = doc.get("json_content") or {}
        right.markdown(f"**Docling Markdown** · {time.time() - t0:.0f}s · "
                       f"{len(dj.get('tables', []))} tables · {len(dj.get('pictures', []))} figures")
        with right.container(height=600):
            st.markdown(doc["md_content"])

# ---------------------------------------------------------------- 4. Corpus
with tab_corpus:
    st.subheader("Indexed papers")
    st.dataframe(db.list_documents(conn), width="stretch", hide_index=True)
