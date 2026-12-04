"""PostgreSQL + pgvector: one database for vector search AND keyword search.

WHY Postgres? Every federal IT shop already knows how to run, secure, back up,
and audit it. pgvector adds a VECTOR column type and approximate
nearest-neighbor indexes, and Postgres has had full-text search built in for
over 15 years. One component gives us both halves of hybrid search, with no
separate vector database to buy, accredit, or operate.
"""
import psycopg
from pgvector.psycopg import register_vector

from . import config

SCHEMA = f"""
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    id          SERIAL PRIMARY KEY,
    osti_id     TEXT UNIQUE NOT NULL,
    title       TEXT NOT NULL,
    authors     TEXT,
    pub_date    DATE,
    journal     TEXT,
    doi         TEXT,
    url         TEXT,
    num_pages   INT,
    ingested_at TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS chunks (
    id           BIGSERIAL PRIMARY KEY,
    document_id  INT REFERENCES documents(id) ON DELETE CASCADE,
    chunk_index  INT NOT NULL,
    text         TEXT NOT NULL,          -- heading-contextualized chunk from Docling
    headings     TEXT[],                 -- section path, e.g. {{Results, Fuel Performance}}
    page_numbers INT[],                  -- provenance: where this text lives in the PDF
    num_tokens   INT,
    embedding    VECTOR({config.EMBED_DIM}),
    -- Keyword index: Postgres keeps this column in sync automatically.
    tsv          TSVECTOR GENERATED ALWAYS AS (to_tsvector('english', text)) STORED
);

-- HNSW = approximate nearest-neighbor graph index for fast vector search.
CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw
    ON chunks USING hnsw (embedding vector_cosine_ops);
-- GIN = inverted index (word -> rows), the classic search-engine structure.
CREATE INDEX IF NOT EXISTS chunks_tsv_gin ON chunks USING gin (tsv);

-- Corpus statistics for BM25 keyword ranking (see retrieval.py).
-- term_df: in how many chunks does each word appear? Rare words = more informative.
CREATE MATERIALIZED VIEW IF NOT EXISTS term_df AS
    SELECT word, ndoc FROM ts_stat('SELECT tsv FROM public.chunks');
CREATE UNIQUE INDEX IF NOT EXISTS term_df_word ON term_df (word);
-- corpus_stats: number of chunks and average chunk length (in words).
CREATE MATERIALIZED VIEW IF NOT EXISTS corpus_stats AS
    SELECT count(*)::float AS n, coalesce(avg(length(tsv)), 1)::float AS avgdl FROM chunks;
"""


def refresh_stats(conn) -> None:
    """Recompute BM25 corpus statistics. Call after ingesting new documents."""
    conn.execute("REFRESH MATERIALIZED VIEW term_df")
    conn.execute("REFRESH MATERIALIZED VIEW corpus_stats")


def connect() -> psycopg.Connection:
    conn = psycopg.connect(config.DATABASE_URL, autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def init_schema(conn: psycopg.Connection) -> None:
    conn.execute(SCHEMA)


def document_exists(conn, osti_id: str) -> bool:
    return conn.execute("SELECT 1 FROM documents WHERE osti_id=%s", (osti_id,)).fetchone() is not None


def insert_document(conn, doc: dict, chunks: list[dict], embeddings: list) -> int:
    """Insert one paper and all its chunks atomically (all or nothing)."""
    with conn.transaction():
        doc_id = conn.execute(
            """INSERT INTO documents (osti_id, title, authors, pub_date, journal, doi, url, num_pages)
               VALUES (%(osti_id)s, %(title)s, %(authors)s, %(pub_date)s, %(journal)s, %(doi)s,
                       %(url)s, %(num_pages)s) RETURNING id""",
            doc,
        ).fetchone()[0]
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO chunks (document_id, chunk_index, text, headings, page_numbers,
                                       num_tokens, embedding)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                [
                    (doc_id, c["chunk_index"], c["text"], c.get("headings") or [],
                     c.get("page_numbers") or [], c.get("num_tokens"), emb)
                    for c, emb in zip(chunks, embeddings)
                ],
            )
    return doc_id


def stats(conn) -> dict:
    row = conn.execute(
        "SELECT (SELECT count(*) FROM documents), (SELECT count(*) FROM chunks), "
        "(SELECT coalesce(sum(num_pages),0) FROM documents)"
    ).fetchone()
    return {"documents": row[0], "chunks": row[1], "pages": row[2]}


def list_documents(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT d.osti_id, d.title, d.pub_date, d.journal, d.num_pages, count(c.id)
           FROM documents d LEFT JOIN chunks c ON c.document_id = d.id
           GROUP BY d.id ORDER BY d.pub_date DESC NULLS LAST"""
    ).fetchall()
    keys = ["osti_id", "title", "pub_date", "journal", "pages", "chunks"]
    return [dict(zip(keys, r)) for r in rows]
