"""The three retrieval strategies: vector, keyword, and hybrid (RRF).

This file is the heart of the demo. Read it top to bottom.
"""
from dataclasses import dataclass, field

from . import config, models

_SELECT = """
    c.id, d.osti_id, d.title, d.doi, d.pub_date, c.headings, c.page_numbers, c.text
"""


@dataclass
class Hit:
    chunk_id: int
    osti_id: str
    title: str
    doi: str | None
    pub_date: object
    headings: list[str]
    page_numbers: list[int]
    text: str
    score: float = 0.0
    ranks: dict = field(default_factory=dict)  # e.g. {"vector": 3, "keyword": 1}

    @property
    def section(self) -> str:
        return " > ".join(self.headings or []) or "(no heading)"

    @property
    def pages(self) -> str:
        p = sorted(set(self.page_numbers or []))
        if not p:
            return "?"
        return f"p. {p[0]}" if len(p) == 1 else f"pp. {p[0]}-{p[-1]}"

    @property
    def url(self) -> str:
        return f"https://www.osti.gov/pages/biblio/{self.osti_id}"


def _rows_to_hits(rows, method: str) -> list[Hit]:
    hits = []
    for rank, r in enumerate(rows, start=1):
        h = Hit(*r[:8], score=float(r[8]))
        h.ranks[method] = rank
        hits.append(h)
    return hits


# ---------------------------------------------------------------------------
# 1) VECTOR SEARCH: "find passages that MEAN the same thing"
#    `<=>` is pgvector's cosine-distance operator. 1 - distance = similarity.
#    The HNSW index makes this fast even with millions of chunks.
# ---------------------------------------------------------------------------
VECTOR_SQL = f"""
SELECT {_SELECT}, 1 - (c.embedding <=> %(qvec)s) AS score
FROM chunks c JOIN documents d ON d.id = c.document_id
ORDER BY c.embedding <=> %(qvec)s
LIMIT %(k)s
"""


def vector_search(conn, query: str, k: int = config.CANDIDATES) -> list[Hit]:
    qvec = models.embed_query(query)
    rows = conn.execute(VECTOR_SQL, {"qvec": _vec(qvec), "k": k}).fetchall()
    return _rows_to_hits(rows, "vector")


# ---------------------------------------------------------------------------
# 2) KEYWORD SEARCH (BM25): "find passages containing these WORDS"
#
#    Step 1, normalize the question with Postgres full-text search:
#      lowercase, stem ("reactors" -> "reactor"), drop stop words ("the").
#      Terms are OR'ed so a chunk needn't contain every word. The GIN index
#      finds candidate chunks instantly.
#    Step 2, rank candidates with BM25, the classic search-engine formula:
#      for each query term in the chunk:
#        IDF   = how RARE the term is across all chunks. "TRISO" (rare) is
#                worth far more than "fuel" or "study" (everywhere).
#        TF    = how often the term appears in this chunk, with diminishing
#                returns (k1=1.2), so saying "irradiation" 20x doesn't win.
#        length normalization (b=0.75), so long chunks don't win just by size.
#
#    Why not Postgres's built-in ts_rank()? It has no IDF: every word counts
#    the same, so an exact technical term gets buried. See
#    stages/04_hybrid_search for the worked example.
# ---------------------------------------------------------------------------
KEYWORD_SQL = f"""
WITH q AS (
    SELECT NULLIF(replace(plainto_tsquery('english', %(q)s)::text, '&', '|'), '')::tsquery AS q
),
idf AS (                                 -- rarity weight per query term
    SELECT t.word, ln(1 + (s.n - t.ndoc + 0.5) / (t.ndoc + 0.5)) AS idf
    FROM q, corpus_stats s, term_df t
    WHERE t.word = ANY (tsvector_to_array(to_tsvector('english', %(q)s)))
),
bm25 AS (
    SELECT c.id,
           sum(idf.idf * (array_length(u.positions, 1) * 2.2) /
               (array_length(u.positions, 1) + 1.2 * (0.25 + 0.75 * length(c.tsv) / s.avgdl))) AS score
    FROM chunks c, q, corpus_stats s, unnest(c.tsv) AS u(lexeme, positions, weights)
    JOIN idf ON idf.word = u.lexeme
    WHERE c.tsv @@ q.q                   -- GIN index narrows to matching chunks
    GROUP BY c.id
)
SELECT {_SELECT}, bm25.score
FROM bm25 JOIN chunks c ON c.id = bm25.id JOIN documents d ON d.id = c.document_id
ORDER BY bm25.score DESC
LIMIT %(k)s
"""


def keyword_search(conn, query: str, k: int = config.CANDIDATES) -> list[Hit]:
    rows = conn.execute(KEYWORD_SQL, {"q": query, "k": k}).fetchall()
    return _rows_to_hits(rows, "keyword")


# ---------------------------------------------------------------------------
# 3) HYBRID: run both, merge with Reciprocal Rank Fusion
#    Each list awards a chunk 1 / (RRF_K + rank) points. Chunks that rank well
#    in BOTH lists win. We fuse on RANK, not score, because cosine similarity
#    (0-1) and BM25 (unbounded) aren't on comparable scales. RRF sidesteps
#    that with no tuning, which is why it's the industry default.
# ---------------------------------------------------------------------------
def hybrid_search(conn, query: str, k: int = config.TOP_K) -> list[Hit]:
    fused: dict[int, Hit] = {}
    for hits in (vector_search(conn, query), keyword_search(conn, query)):
        for h in hits:
            method, rank = next(iter(h.ranks.items()))
            if h.chunk_id not in fused:
                fused[h.chunk_id] = h
                h.score = 0.0
            fused[h.chunk_id].ranks[method] = rank
            fused[h.chunk_id].score += 1.0 / (config.RRF_K + rank)
    return sorted(fused.values(), key=lambda h: h.score, reverse=True)[:k]


SEARCHERS = {"hybrid": hybrid_search, "vector": vector_search, "keyword": keyword_search}


def search(conn, query: str, mode: str = "hybrid", k: int = config.TOP_K) -> list[Hit]:
    return SEARCHERS[mode](conn, query, k=k) if mode == "hybrid" else SEARCHERS[mode](conn, query)[:k]


def _vec(v: list[float]):
    import numpy as np  # installed with pgvector

    return np.array(v, dtype=np.float32)
