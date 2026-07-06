"""json3 subtitle parser.

Port of JSON3Parser.swift + VTTParser.dedupe from yt-kb-app.

Schema: {"events": [{"tStartMs": int, "dDurationMs": int,
                     "segs": [{"utf8": "..."}]}]}
Events without segs (chapter markers, silences) are skipped.
"""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    text: str


def parse_json3(data: bytes | str) -> list[Segment]:
    doc = json.loads(data)
    segments: list[Segment] = []
    for event in doc.get("events", []):
        start = event.get("tStartMs")
        dur = event.get("dDurationMs")
        if start is None or dur is None:
            continue
        text = "".join(
            seg.get("utf8") or "" for seg in event.get("segs") or []
        ).replace("\n", " ").strip()
        if not text:
            continue
        segments.append(Segment(start / 1000.0, (start + dur) / 1000.0, text))
    return dedupe(segments)


def dedupe(segments: list[Segment]) -> list[Segment]:
    """Collapse YouTube rolling auto-captions: drop exact repeats and merge
    segments that merely extend the previous segment's text."""
    out: list[Segment] = []
    seen: set[str] = set()
    for seg in segments:
        key = seg.text.strip().lower()
        if key in seen:
            continue
        if out and seg.text.startswith(out[-1].text) and seg.text != out[-1].text:
            out[-1] = Segment(out[-1].start, seg.end, seg.text)
            seen.add(key)
            continue
        out.append(seg)
        seen.add(key)
    return out
