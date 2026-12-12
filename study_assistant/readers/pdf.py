"""PDF: one chunk per page."""
from __future__ import annotations

import logging
from pathlib import Path

from study_assistant.models import Chunk
from study_assistant.readers import ReadError, ReadResult, plural, words


def read(path: Path, doc_id: str, course_id: str, result: ReadResult) -> None:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    if not path.read_bytes()[:1024].lstrip().startswith(b"%PDF"):
        raise ReadError("This is not a real PDF (the file content does not match its name).")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    try:
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ReadError("The PDF is password-protected. Save a copy without a password.")
        pages = [p.extract_text() or "" for p in reader.pages]
    except PdfReadError as e:
        raise ReadError("The PDF is damaged and cannot be opened.") from e
    for n, page in enumerate(pages, start=1):
        page = page.strip()
        if page:
            result.chunks.append(Chunk(f"{doc_id}-p{n}", doc_id, f"page {n}", page))
    total = sum(words(c.text) for c in result.chunks)
    result.summary = f"{plural(len(pages), 'page')}, {plural(total, 'word')}"
    empty = len(pages) - len(result.chunks)
    if result.chunks and empty:
        result.warnings.append(f"{plural(empty, 'page')} had no text (maybe images).")
