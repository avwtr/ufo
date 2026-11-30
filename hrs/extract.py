"""PDF text extraction with optional OCR fallback."""
from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from .util import CONFIG, db


def _pypdf(path):
    return "\n".join(page.extract_text() or "" for page in PdfReader(path).pages)


def _ocr(path):
    try:
        import pytesseract
        from pdf2image import convert_from_path
    except ImportError:
        return "", "ocr_unavailable"
    try:
        return "\n".join(
            pytesseract.image_to_string(image)
            for image in convert_from_path(path)
        ), "ocr"
    except Exception:
        return "", "ocr_error"


def run():
    with db() as conn:
        rows = conn.execute(
            "SELECT id,path FROM doc WHERE status='ok' AND type='pdf' "
            "AND id NOT IN (SELECT doc_id FROM extraction)"
        ).fetchall()
    out_dir = Path(CONFIG["paths"]["corpus"]) / "_text"
    out_dir.mkdir(parents=True, exist_ok=True)
    count = 0
    for row in rows:
        text = ""
        method = "pypdf"
        try:
            text = _pypdf(row["path"])
        except Exception:
            method = "pypdf_error"
        if len(text.strip()) < 200:
            ocr_text, ocr_method = _ocr(row["path"])
            method = ocr_method
            if ocr_text:
                text = ocr_text
        target = out_dir / f"{row['id']}.txt"
        target.write_text(text, encoding="utf-8")
        ok = int(len(text.strip()) >= 200)
        with db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO extraction(doc_id,chars,method,path,ok) "
                "VALUES(?,?,?,?,?)",
                (row["id"], len(text), method, str(target), ok),
            )
        count += 1
    print(f"{count} PDFs extracted")
    return count
