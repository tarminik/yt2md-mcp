"""Markdown renderer for a video transcript.

Port of MarkdownRenderer.swift from yt-kb-app — the output file format is
byte-compatible with yt-kb's KB files (YAML frontmatter, meta block,
description under <details>, transcript in ~150s chunks with clickable
timecode links back to YouTube).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .parser import Segment

CHUNK_SECONDS = 150.0


@dataclass
class VideoMeta:
    video_id: str
    title: str
    channel: str = ""
    channel_url: str = ""
    url: str = ""
    upload_date: str | None = None  # "20240315"
    duration: float | None = None
    view_count: int | None = None
    description: str = ""
    original_language: str | None = None


@dataclass
class Transcript:
    language: str
    source: str  # "auto" | "manual"
    is_fallback: bool
    segments: list[Segment] = field(default_factory=list)


def render(meta: VideoMeta, transcript: Transcript, today: date | None = None) -> str:
    published = format_date(meta.upload_date)
    duration = format_timestamp(meta.duration) if meta.duration else ""
    description = meta.description.strip()

    lines = ["---"]
    lines.append(f"title: {yaml_quote(meta.title)}")
    lines.append(f"channel: {yaml_quote(meta.channel)}")
    if meta.channel_url:
        lines.append(f"channel_url: {yaml_quote(meta.channel_url)}")
    lines.append(f"video_id: {yaml_quote(meta.video_id)}")
    lines.append(f"url: {yaml_quote(meta.url)}")
    if published:
        lines.append(f"published: {published}")
    if duration:
        lines.append(f"duration: {duration}")
    if meta.view_count is not None:
        lines.append(f"view_count: {meta.view_count}")
    lines.append(f"language: {yaml_quote(transcript.language)}")
    lines.append(f"source: {yaml_quote(transcript.source)}")
    if transcript.is_fallback:
        lines.append(f"fallback_from: {yaml_quote(meta.original_language or '?')}")
    lines.append(f"transcribed_at: {(today or date.today()).isoformat()}")
    lines.append("---")
    lines.append("")
    lines.append(f"# {meta.title}")
    lines.append("")
    lines.append(f"**Канал:** [{meta.channel}]({meta.channel_url})  ")
    lines.append(f"**Ссылка:** {meta.url}  ")
    if published:
        lines.append(f"**Дата:** {published}  ")
    if duration:
        lines.append(f"**Длительность:** {duration}  ")
    if meta.view_count is not None:
        lines.append(f"**Просмотров:** {format_views(meta.view_count)}  ")
    lines.append(f"**Источник транскрипта:** {transcript.source}")
    lines.append("")

    if description:
        lines.append("<details><summary>Описание видео</summary>")
        lines.append("")
        lines.append(description)
        lines.append("")
        lines.append("</details>")
        lines.append("")

    lines.append("## Транскрипт")
    lines.append("")
    for c in chunk(transcript.segments):
        if not c:
            continue
        ts = format_timestamp(c[0].start)
        lines.append(f"### [{ts}]({meta.url}&t={int(c[0].start)}s)")
        lines.append("")
        lines.append(" ".join(s.text for s in c).strip())
        lines.append("")

    return "\n".join(lines)


def chunk(segments: list[Segment], window: float = CHUNK_SECONDS) -> list[list[Segment]]:
    if not segments:
        return []
    chunks: list[list[Segment]] = [[]]
    chunk_start = segments[0].start
    for seg in segments:
        if seg.start - chunk_start >= window and chunks[-1]:
            chunks.append([])
            chunk_start = seg.start
        chunks[-1].append(seg)
    return chunks


def format_timestamp(seconds: float) -> str:
    s = int(seconds)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def format_date(upload_date: str | None) -> str | None:
    """"20240315" → "2024-03-15"."""
    if not upload_date or len(upload_date) != 8:
        return None
    return f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:]}"


def format_views(n: int) -> str:
    return f"{n:,}".replace(",", " ")


def yaml_quote(value: str | None) -> str:
    if value is None:
        return '""'
    escaped = value.replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'
