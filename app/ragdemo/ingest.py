"""Ingestion pipeline: DOE PAGES (OSTI) -> Docling -> embeddings -> Postgres.

    python -m ragdemo.ingest [--max-docs 10]

Idempotent: papers already in the database are skipped, and downloaded PDFs
are cached, so it's safe to re-run (on OpenShift this runs as a Job).

This is the "pretty" counterpart to Stage 1's CLI: the same OSTI fetch and the
same Docling conversion, but Docling now runs as a SERVICE (docling-serve), and
the output is chunked, embedded, and loaded into the hybrid-search database.
"""
import argparse
import html
import os
import re
import time

import requests

from . import config, db, models

OSTI_API = "https://www.osti.gov/pages/api/v1/records"
HEADERS = {"User-Agent": "not-so-ugly-docling/0.1 (Red Hat demo)", "Accept": "application/json"}


def _osti_get(params: dict, retries: int = 4) -> requests.Response:
    """GET from OSTI with retry: the public endpoint occasionally resets the
    connection (RemoteDisconnected). One blip shouldn't abort a whole ingest."""
    last = None
    for attempt in range(retries):
        try:
            r = requests.get(OSTI_API, params=params, headers=HEADERS, timeout=60)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            last = e
            time.sleep(2 * (attempt + 1))  # 2s, 4s, 6s backoff
    raise last


def search_osti(query: str, rows: int) -> list[dict]:
    """Search DOE PAGES (public API, no key) for INL papers with full text."""
    r = _osti_get({"q": query, "research_org": config.OSTI_RESEARCH_ORG, "rows": rows})
    out = []
    for rec in r.json():
        pdf = next((l["href"] for l in rec.get("links", []) if l.get("rel") == "fulltext"), None)
        if pdf:
            out.append({
                "osti_id": str(rec["osti_id"]),
                "title": html.unescape(re.sub(r"<[^>]+>", "", rec.get("title", ""))).strip(),
                "authors": "; ".join(rec.get("authors", [])[:8]),
                "pub_date": (rec.get("publication_date") or "")[:10] or None,
                "journal": rec.get("journal_name"),
                "doi": rec.get("doi"),
                "url": pdf,
            })
    return out


def download_pdf(rec: dict) -> str | None:
    os.makedirs(config.PDF_CACHE_DIR, exist_ok=True)
    path = os.path.join(config.PDF_CACHE_DIR, f"{rec['osti_id']}.pdf")
    if not os.path.exists(path):
        r = requests.get(rec["url"], headers={"User-Agent": HEADERS["User-Agent"]}, timeout=120)
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            return None  # not every record links straight to a PDF
        with open(path, "wb") as f:
            f.write(r.content)
        time.sleep(1)  # be polite to osti.gov
    return path


def docling_chunks(path: str, ocr: bool = False) -> list[dict]:
    """One call to docling-serve: convert the PDF and chunk it with HybridChunker.

    - OCR off by default: most PDFs are born-digital (they have a text layer),
      and OCR is the slowest step on CPU. ingest_one() retries with OCR when a
      PDF turns out to be image-only (scanned / "Print to PDF").
    - max 512 tokens: matches nomic-embed's sweet spot. The default tokenizer
      (all-MiniLM-L6-v2) uses the same BERT WordPiece vocabulary as nomic, so
      token counts line up.
    - markdown tables: tables stay readable for both the LLM and keyword search.
    """
    with open(path, "rb") as f:
        r = requests.post(
            f"{config.DOCLING_URL}/v1/chunk/hybrid/file",
            files={"files": (os.path.basename(path), f, "application/pdf")},
            data={
                "convert_do_ocr": "true" if ocr else "false",
                "convert_ocr_preset": "tesserocr",
                "convert_table_mode": "accurate",
                "convert_page_range": [1, config.MAX_PAGES],
                "chunking_max_tokens": "512",
                "chunking_use_markdown_tables": "true",
                "chunking_merge_peers": "true",
            },
            timeout=1800,
        )
    r.raise_for_status()
    return [c for c in r.json()["chunks"] if c["text"].strip()]


def wait_for_docling(timeout: int = 300) -> None:
    """docling-serve may be restarting (e.g. after an OOM kill). Wait for it."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            if requests.get(f"{config.DOCLING_URL}/health", timeout=5).ok:
                return
        except requests.RequestException:
            pass
        time.sleep(5)
    raise RuntimeError("docling-serve not healthy")


def ingest_one(conn, rec: dict) -> str:
    path = download_pdf(rec)
    if not path:
        return "skip (no PDF)"
    t0 = time.time()
    chunks, how = docling_chunks(path), ""
    if not chunks:  # image-only PDF: no text layer, so fall back to OCR
        chunks, how = docling_chunks(path, ocr=True), " (OCR)"
    if not chunks:
        return "skip (no text even with OCR)"
    t1 = time.time()
    embeddings = models.embed_documents([c["text"] for c in chunks])
    rec["num_pages"] = max((p for c in chunks for p in (c.get("page_numbers") or [])), default=None)
    db.insert_document(conn, rec, chunks, embeddings)
    return (f"ok  pages={rec['num_pages']} chunks={len(chunks)}{how} "
            f"docling={t1 - t0:.0f}s embed={time.time() - t1:.0f}s")


def reembed(conn) -> None:
    """Re-embed every stored chunk with the CURRENT embedding model.

    Use after switching EMBED_* (e.g. Ollama -> MaaS). Queries and documents
    must be embedded by the same model, so never mix vectors. Docling output is
    kept, so this takes minutes, not a full re-ingest.
    """
    rows = conn.execute("SELECT id, text FROM chunks ORDER BY id").fetchall()
    print(f"Re-embedding {len(rows)} chunks with {config.EMBED_MODEL} @ {config.EMBED_BASE_URL}", flush=True)
    for i in range(0, len(rows), 64):
        batch = rows[i : i + 64]
        vecs = models.embed_documents([t for _, t in batch])
        with conn.cursor() as cur:
            cur.executemany("UPDATE chunks SET embedding=%s WHERE id=%s",
                            [(v, cid) for (cid, _), v in zip(batch, vecs)])
        print(f"  {min(i + 64, len(rows))}/{len(rows)}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-docs", type=int, default=config.MAX_DOCS)
    ap.add_argument("--reembed", action="store_true", help="re-embed existing chunks, then exit")
    args = ap.parse_args()

    conn = db.connect()
    db.init_schema(conn)
    if args.reembed:
        reembed(conn)
        return

    # Gather candidates across topic queries, dedupe by OSTI ID.
    per_query = min(100, max(10, args.max_docs))  # over-fetch; many overlap or lack PDFs
    candidates: dict[str, dict] = {}
    for q in config.OSTI_QUERIES:
        for rec in search_osti(q, per_query):
            candidates.setdefault(rec["osti_id"], rec)
    print(f"Found {len(candidates)} candidate papers from DOE PAGES ({config.OSTI_RESEARCH_ORG})", flush=True)

    done = db.stats(conn)["documents"]
    for rec in candidates.values():
        if done >= args.max_docs:
            break
        if db.document_exists(conn, rec["osti_id"]):
            continue
        try:
            wait_for_docling()
            try:
                status = ingest_one(conn, rec)
            except requests.ConnectionError:  # docling died mid-request: wait, retry once
                wait_for_docling()
                status = ingest_one(conn, rec)
        except Exception as e:  # keep going; one bad PDF shouldn't stop the batch
            status = f"ERROR {type(e).__name__}: {str(e)[:150]}"
        if status.startswith("ok"):
            done += 1
        print(f"[{done:>3}/{args.max_docs}] {rec['osti_id']} {status} | {rec['title'][:70]}", flush=True)

    db.refresh_stats(conn)  # BM25 needs up-to-date corpus statistics
    print("Done:", db.stats(conn), flush=True)


if __name__ == "__main__":
    main()
