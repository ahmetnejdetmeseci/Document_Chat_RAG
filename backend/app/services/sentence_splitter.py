import re
from dataclasses import dataclass

from .document_parser import Page


@dataclass(frozen=True)
class Sentence:
    text: str
    page: int | None


def split_sentences(pages: list[Page]) -> list[Sentence]:
    result = []
    for page in pages:
        for paragraph in page.text.split("\n\n"):
            start = 0
            for boundary in re.finditer(r"""[.!?]+["'”’)]*\s+(?=\S)""", paragraph):
                prefix = paragraph[start:boundary.end()].rstrip()
                if re.search(r"(?:\b(?:Mr|Mrs|Ms|Dr|Prof|St|vs|etc)|\b[A-Z]|\be\.g|\bi\.e|\ba\.m|\bp\.m)\.$", prefix):
                    continue
                result.append(Sentence(prefix, page.number))
                start = boundary.end()
            if tail := paragraph[start:].strip():
                result.append(Sentence(tail, page.number))
    return result
