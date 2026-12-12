"""PowerPoint: one chunk per slide, speaker notes included."""
from __future__ import annotations

import zipfile
from pathlib import Path

from study_assistant.models import Chunk
from study_assistant.readers import ReadError, ReadResult, plural, words


def _shape_text(shape) -> list[str]:
    out = []
    if shape.has_text_frame:
        out += [p.text.strip() for p in shape.text_frame.paragraphs if p.text.strip()]
    if getattr(shape, "has_table", False) and shape.has_table:
        out += [" | ".join(c.text.strip() for c in row.cells) for row in shape.table.rows]
    for sub in getattr(shape, "shapes", []):        # grouped shapes
        out += _shape_text(sub)
    return out


def read(path: Path, doc_id: str, course_id: str, result: ReadResult) -> None:
    from pptx import Presentation

    if not zipfile.is_zipfile(path):
        raise ReadError("This is not a valid PowerPoint file (.pptx). Old .ppt files must be saved as .pptx.")
    try:
        prs = Presentation(str(path))
    except Exception as e:  # noqa: BLE001
        raise ReadError("The PowerPoint file is damaged and cannot be opened.") from e
    slides = list(prs.slides)
    for n, slide in enumerate(slides, start=1):
        lines = []
        for shape in slide.shapes:
            lines += _shape_text(shape)
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip() if slide.notes_slide.notes_text_frame else ""
            if notes:
                lines.append(f"Notes: {notes}")
        if lines:
            result.chunks.append(Chunk(f"{doc_id}-s{n}", doc_id, f"slide {n}", "\n".join(lines)))
    total = sum(words(c.text) for c in result.chunks)
    result.summary = f"{plural(len(slides), 'slide')}, {plural(total, 'word')}"
