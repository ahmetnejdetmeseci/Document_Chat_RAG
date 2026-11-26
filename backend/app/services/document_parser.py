import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Page:
    number: int | None
    text: str


def clean(text: str) -> str:
    paragraphs = re.split(r"\n[ \t]*\n", text.replace("\r\n", "\n"))
    return "\n\n".join(part for p in paragraphs if (part := re.sub(r"\s+", " ", p).strip()))


def parse_pdf(path: Path) -> list[Page]:
    import pymupdf

    with pymupdf.open(path) as document:
        if not document.is_pdf or document.needs_pass:
            raise ValueError("Upload an unencrypted PDF.")
        return [
            Page(page.number + 1, clean("\n\n".join(block[4] for block in page.get_text("blocks", sort=True) if block[6] == 0)))
            for page in document
        ]


def parse_docx(path: Path) -> list[Page]:
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    paragraphs = []
    for block in Document(path).iter_inner_content():
        if isinstance(block, Paragraph):
            paragraphs.append(block.text)
        elif isinstance(block, Table):
            paragraphs.extend(" | ".join(cell.text for cell in row.cells) for row in block.rows)
    return [Page(None, clean("\n\n".join(paragraphs)))]


def parse_text(path: Path) -> list[Page]:
    return [Page(None, clean(path.read_text(encoding="utf-8-sig")))]


PARSERS = {".pdf": parse_pdf, ".docx": parse_docx, ".txt": parse_text, ".md": parse_text, ".markdown": parse_text}
