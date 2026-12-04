"""Stage 1 — The Ugly: batch-convert every fetched PDF through Docling.

Walks a folder of PDFs and writes <id>.md and <id>.json for each. This is the
"primitive pipeline" -- the kind of thing you'd script before you ever reach for
a platform. It also prints a summary table so the audience sees Docling finding
real tables and figures across the whole INL corpus.

A single DocumentConverter is reused across files so the layout/table models load
once (they are cached under ~/.cache/docling after the first run).

Usage:
    python docling_batch.py ../../data/pdfs --out ../../data/out
"""
import argparse
import json
import os
import time


def build_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.do_ocr = False                 # born-digital INL PDFs; OCR just slows CPU
    opts.do_table_structure = True
    opts.table_structure_options.mode = TableFormerMode.ACCURATE
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Batch convert PDFs with Docling")
    ap.add_argument("pdf_dir", help="folder of PDFs")
    ap.add_argument("--out", default="data/out", help="output folder for md/json")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    pdfs = sorted(f for f in os.listdir(args.pdf_dir) if f.lower().endswith(".pdf"))
    if not pdfs:
        print(f"No PDFs in {args.pdf_dir}")
        return 1

    print(f"Converting {len(pdfs)} PDFs (loading Docling models once) ...\n")
    converter = build_converter()

    print(f"{'file':<16}{'pages':>6}{'texts':>7}{'tables':>7}{'figs':>6}{'secs':>6}")
    print("-" * 48)
    for name in pdfs:
        stem = os.path.splitext(name)[0]
        t0 = time.time()
        doc = converter.convert(os.path.join(args.pdf_dir, name)).document
        with open(os.path.join(args.out, f"{stem}.md"), "w") as f:
            f.write(doc.export_to_markdown())
        with open(os.path.join(args.out, f"{stem}.json"), "w") as f:
            json.dump(doc.export_to_dict(), f, indent=1)
        print(f"{stem:<16}{len(doc.pages):>6}{len(doc.texts):>7}"
              f"{len(doc.tables):>7}{len(doc.pictures):>6}{time.time() - t0:>6.0f}")

    print(f"\nWrote Markdown + JSON for {len(pdfs)} papers to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
