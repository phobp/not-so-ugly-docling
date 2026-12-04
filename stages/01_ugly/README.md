# Stage 1 — The Ugly (command-line Docling)

The deliberately primitive stage. No containers, no services, no UI — just Python
scripts on the command line. The goal is to make the audience *feel* the problem
naive extraction causes, then watch Docling solve it with nothing but a library.

## The scripts

| Script | What it does |
|---|---|
| `fetch_inl.py` | Pulls up to 10 **Idaho National Lab** papers from DOE's public OSTI repository and saves the PDFs. No API key. |
| `naive_vs_docling.py` | Runs **one** PDF through both `pypdf` (naive) and **Docling** and writes both outputs to compare side by side. |
| `docling_batch.py` | Runs **all** fetched PDFs through Docling, emitting Markdown + JSON and a summary table (pages / tables / figures per paper). |

## Run it

```bash
# from repo root, with the venv active (see top-level README)
python stages/01_ugly/fetch_inl.py --rows 10 --out data/pdfs
python stages/01_ugly/naive_vs_docling.py data/pdfs/<id>.pdf data/out/<id>
python stages/01_ugly/docling_batch.py data/pdfs --out data/out
```

> First Docling run downloads the layout + TableFormer models (~hundreds of MB) to
> `~/.cache/docling`, then caches them. Born-digital PDFs run at roughly 0.5–1 s/page
> on CPU with OCR off (which these scripts use).

## What / why / why DOE cares

- **What it is:** Docling is an open-source document-understanding toolkit (IBM
  Research → now LF AI & Data, MIT-licensed). It reconstructs a PDF's real
  structure — reading order, headings, and **tables as tables** — using a layout
  model (Heron) and a table-structure model (TableFormer).
- **Why it exists:** `pdftotext`/`pypdf` return a flat character stream. On a
  multi-column, table-heavy research PDF that stream is scrambled — table cells
  smear together, columns interleave. Feed that to an LLM and it confidently
  returns wrong numbers.
- **Why DOE/INL cares:** INL's papers are dense with tables, equations, and exact
  notation (isotopes like `¹³³ᵐXe`, reactor parameters). Getting the *input*
  right is the precondition for any trustworthy AI over these documents — and
  Docling does it **locally, on CPU, open-source**, with nothing leaving the box.

## Talk track

> "Idaho National Lab publishes some of the densest PDFs in the DOE complex. Let
> me try to get a machine to read one. Here's the naive way everybody starts with
> — `pypdf`. Scroll to this results table... it's word salad. Rows and columns are
> gone. An AI fed this will give you confident, wrong answers.
>
> Now the *same* PDF through Docling — from the command line, no platform, no
> magic. Look: the table is a real table again, the headings are headings, the
> reading order is intact. And I get structured JSON with a page number on every
> element, which is what lets us cite sources later.
>
> This is the 'ugly' stage only because it's a bare script. The *capability* is
> already the whole value. In the next stage we make it pretty."
