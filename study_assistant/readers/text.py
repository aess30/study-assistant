"""Plain text and Markdown: one chunk per heading (# lines). Text without headings is one chunk."""
from __future__ import annotations

import re
from pathlib import Path

from study_assistant.models import Chunk
from study_assistant.readers import ReadError, ReadResult, plural, words

HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$")


def decode(data: bytes) -> str:
    if b"\x00" in data[:4096]:
        raise ReadError("This is not a text file.")
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("latin-1")


def read(path: Path, doc_id: str, course_id: str, result: ReadResult) -> None:
    text = decode(path.read_bytes()).replace("\r\n", "\n")
    sections: list[tuple[str, list[str]]] = [("start", [])]
    for line in text.split("\n"):
        m = HEADING.match(line)
        if m:
            sections.append((m.group(1), [line.lstrip("#").strip()]))
        else:
            sections[-1][1].append(line)
    n = 0
    for title, lines in sections:
        if not "\n".join(lines[1:] if title != "start" else lines).strip():
            continue                                   # a heading with no text under it
        n += 1
        loc = f"section \"{title[:60]}\"" if title != "start" else "start"
        result.chunks.append(Chunk(f"{doc_id}-h{n}", doc_id, loc, "\n".join(lines).strip()))
    total = sum(words(c.text) for c in result.chunks)
    result.summary = f"{plural(len(result.chunks), 'section')}, {plural(total, 'word')}"
