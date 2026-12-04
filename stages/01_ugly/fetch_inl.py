"""Stage 1 — The Ugly: fetch Idaho National Lab papers from DOE's OSTI repository.

This is the deliberately primitive, command-line-first approach. No platform, no
containers — just Python hitting a public API and saving PDFs to a folder.

OSTI PAGES (https://www.osti.gov) is DOE's official repository of lab research.
The API behind the "semantic search" page needs no key. Each record's
`links[rel=fulltext]` entry is a direct PDF (https://www.osti.gov/servlets/purl/<id>).

Usage:
    python fetch_inl.py --rows 10 --out ../../data/pdfs
    python fetch_inl.py --query "high temperature electrolysis" --rows 10 --out ../../data/pdfs
"""
import argparse
import html
import os
import re
import sys
import time

import requests

OSTI_API = "https://www.osti.gov/pages/api/v1/records"
HEADERS = {
    "User-Agent": "not-so-ugly-docling/0.1 (Red Hat demo)",
    "Accept": "application/json",
}


def clean(text: str) -> str:
    """OSTI titles can contain HTML tags/entities (e.g. <sup>133m</sup>Xe)."""
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).strip()


def search_inl(query: str | None, rows: int) -> list[dict]:
    """Search DOE PAGES for Idaho National Lab papers that have full text."""
    params = {"research_org": "INL", "rows": rows}
    if query:
        params["q"] = query
    r = requests.get(OSTI_API, params=params, headers=HEADERS, timeout=60)
    r.raise_for_status()
    records = []
    for rec in r.json():
        pdf = next((l["href"] for l in rec.get("links", []) if l.get("rel") == "fulltext"), None)
        if not pdf:
            continue  # not every record links straight to a PDF
        records.append({
            "osti_id": str(rec.get("osti_id") or rec.get("id")),
            "title": clean(rec.get("title", "")),
            "authors": "; ".join(rec.get("authors", [])[:6]),
            "pub_date": (rec.get("publication_date") or "")[:10],
            "journal": rec.get("journal_name") or "",
            "url": pdf,
        })
    return records


def download(rec: dict, out_dir: str) -> str | None:
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{rec['osti_id']}.pdf")
    if os.path.exists(path):
        return path  # cached: safe to re-run
    r = requests.get(rec["url"], headers={"User-Agent": HEADERS["User-Agent"]}, timeout=120)
    if r.status_code != 200 or not r.content.startswith(b"%PDF"):
        return None  # some fulltext links are landing pages, not PDFs
    with open(path, "wb") as f:
        f.write(r.content)
    time.sleep(1)  # be polite to osti.gov
    return path


def main() -> int:
    ap = argparse.ArgumentParser(description="Fetch INL papers from DOE OSTI PAGES")
    ap.add_argument("--query", default=None, help="optional search terms (otherwise newest INL papers)")
    ap.add_argument("--rows", type=int, default=10, help="max papers to fetch (default 10)")
    ap.add_argument("--out", default="data/pdfs", help="output directory for PDFs")
    args = ap.parse_args()

    print(f"Searching OSTI for INL papers (rows={args.rows}, query={args.query!r}) ...")
    records = search_inl(args.query, args.rows)
    if not records:
        print("No records with full text found.", file=sys.stderr)
        return 1

    saved = 0
    for rec in records:
        path = download(rec, args.out)
        status = "ok  " if path else "skip"
        if path:
            saved += 1
        print(f"  [{status}] {rec['osti_id']}  {rec['title'][:70]}")
    print(f"\nSaved {saved}/{len(records)} PDFs to {args.out}")
    return 0 if saved else 1


if __name__ == "__main__":
    raise SystemExit(main())
