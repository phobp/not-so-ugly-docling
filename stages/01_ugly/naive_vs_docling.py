"""Stage 1 — The Ugly: the money shot. Naive extraction vs. Docling, side by side.

Runs the *same* PDF through two readers and writes both outputs so you can open
them next to each other during the demo:

  <prefix>.naive.txt   -- pypdf: a flat text dump. Tables collapse into word salad.
  <prefix>.docling.md  -- Docling: structured Markdown. Real tables, headings, order.
  <prefix>.docling.json-- the DoclingDocument (page numbers + structure for every element).

This uses the Docling *Python library directly* on the command line -- no server,
no container. That is the whole point of the "ugly" stage: before any platform,
Docling already turns a messy PDF into something a machine can actually use.

Usage:
    python naive_vs_docling.py ../../data/pdfs/<id>.pdf ../../data/out/<id>
"""
import json
import sys
import time

from pypdf import PdfReader


def naive(pdf_path: str, out_path: str) -> None:
    """How most quick RAG tutorials read a PDF: pull the raw text layer, page by page."""
    reader = PdfReader(pdf_path)
    pages = [f"\n===== PAGE {i} =====\n{(p.extract_text() or '')}" for i, p in enumerate(reader.pages, 1)]
    with open(out_path, "w") as f:
        f.write("".join(pages))
    print(f"naive   : {len(reader.pages)} pages -> {out_path}")


def docling(pdf_path: str, md_path: str, json_path: str) -> None:
    """Docling, from the library: layout model + TableFormer rebuild real structure.

    OCR is turned OFF: INL papers are born-digital (they already have a text
    layer), and OCR is by far the slowest step on CPU. Table structure stays ON
    -- that is what rescues the tables the naive dump destroys.
    """
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, PdfFormatOption

    opts = PdfPipelineOptions()
    opts.do_ocr = False
    opts.do_table_structure = True
    opts.table_structure_options.mode = TableFormerMode.ACCURATE

    converter = DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
    )

    t0 = time.time()
    result = converter.convert(pdf_path)
    doc = result.document
    elapsed = time.time() - t0

    with open(md_path, "w") as f:
        f.write(doc.export_to_markdown())
    with open(json_path, "w") as f:
        json.dump(doc.export_to_dict(), f, indent=1)

    print(f"docling : converted in {elapsed:.0f}s")
    print(f"          pages={len(doc.pages)} texts={len(doc.texts)} "
          f"tables={len(doc.tables)} figures={len(doc.pictures)}")
    print(f"          -> {md_path} / {json_path}")


def main() -> int:
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    pdf_path, prefix = sys.argv[1], sys.argv[2]
    naive(pdf_path, f"{prefix}.naive.txt")
    docling(pdf_path, f"{prefix}.docling.md", f"{prefix}.docling.json")
    print("\nNow open the two files side by side and find a table. That's the demo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
