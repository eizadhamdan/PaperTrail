from pathlib import Path

import pymupdf
from docx import Document as DocxDocument


def parse_document(path: Path, mime_type: str | None) -> list[dict]:
    suffix = path.suffix.lower()
    if suffix == ".pdf" or mime_type == "application/pdf":
        with pymupdf.open(path) as pdf:
            return [
                {
                    "text": page.get_text("text").strip(),
                    "page_number": index + 1,
                }
                for index, page in enumerate(pdf)
                if page.get_text("text").strip()
            ]
    if suffix == ".docx" or mime_type in {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    }:
        document = DocxDocument(str(path))
        paragraphs = [paragraph.text.strip() for paragraph in document.paragraphs]
        text = "\n".join(part for part in paragraphs if part)
        return [{"text": text, "page_number": None}] if text else []
    if suffix in {".txt", ".md", ".markdown"}:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        return [{"text": text, "page_number": None}] if text else []
    raise ValueError(
        "Unsupported format. Upload PDF, DOCX, TXT, or Markdown files."
    )
