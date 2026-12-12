"""One reader per file type. `read_file` picks the reader and never raises on a bad file."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from study_assistant.models import Chunk, Event


class ReadError(Exception):
    """A file could not be read. The message is shown to the user as is."""


@dataclass
class ReadResult:
    file_name: str
    kind: str
    chunks: list[Chunk] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    summary: str = ""          # "4 slides, 92 words"
    error: str = ""            # set when the file could not be read
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.error


def words(text: str) -> int:
    return len(text.split())


def plural(n: int, word: str) -> str:
    if n == 1:
        return f"1 {word}"
    if word.endswith("y") and word[-2:-1] not in "aeiou":
        return f"{n:,} {word[:-1]}ies"
    return f"{n:,} {word}s"


def read_file(path: Path, doc_id: str, course_id: str = "") -> ReadResult:
    from study_assistant.readers import docx, ics, pdf, pptx, text

    kind = path.suffix.lower().lstrip(".")
    readers = {"pdf": pdf.read, "docx": docx.read, "pptx": pptx.read,
               "txt": text.read, "md": text.read, "ics": ics.read}
    result = ReadResult(path.name, kind)
    if kind not in readers:
        result.error = f"File type .{kind or '?'} is not supported. Use PDF, DOCX, PPTX, TXT, MD or ICS."
        return result
    try:
        if path.stat().st_size == 0:
            raise ReadError("The file is empty.")
        readers[kind](path, doc_id, course_id, result)
    except ReadError as e:
        result.error = str(e)
    except Exception as e:  # noqa: BLE001 – a broken file must never crash the app
        result.error = f"Could not read this {kind.upper()} file ({type(e).__name__}). It may be damaged."
    if result.error:
        result.chunks, result.events = [], []
    elif not result.chunks and not result.events:
        result.error = "No text found. If this is a scanned PDF, export it with text first."
    return result
