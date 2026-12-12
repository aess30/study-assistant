"""Word: one chunk per heading section."""
from __future__ import annotations

import zipfile
from pathlib import Path

from study_assistant.models import Chunk
from study_assistant.readers import ReadError, ReadResult, plural, words


def read(path: Path, doc_id: str, course_id: str, result: ReadResult) -> None:
    from docx import Document

    if not zipfile.is_zipfile(path):
        raise ReadError("This is not a valid Word file (.docx). Old .doc files must be saved as .docx.")
    try:
        doc = Document(str(path))
    except Exception as e:  # noqa: BLE001
        raise ReadError("The Word file is damaged and cannot be opened.") from e
    sections: list[tuple[str, list[str]]] = [("start", [])]
    for p in doc.paragraphs:
        txt = p.text.strip()
        if not txt:
            continue
        style = (p.style.name if p.style is not None else "").lower()
        if style.startswith("heading") or style == "title":
            sections.append((txt, [txt]))
        else:
            sections[-1][1].append(txt)
    for table in doc.tables:
        rows = [" | ".join(c.text.strip() for c in row.cells) for row in table.rows]
        sections[-1][1].append("\n".join(rows))
    n = 0
    for title, lines in sections:
        body = "\n".join(lines).strip()
        if body:
            n += 1
            result.chunks.append(Chunk(f"{doc_id}-h{n}", doc_id, f"section \"{title[:60]}\"" if title != "start"
                                       else "start", body))
    total = sum(words(c.text) for c in result.chunks)
    result.summary = f"{plural(len(result.chunks), 'section')}, {plural(total, 'word')}"
