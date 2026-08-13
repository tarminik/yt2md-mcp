"""Transcript cache: one markdown file per video in ~/.cache/yt2md-mcp/."""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from pathlib import Path

VIDEO_ID_RE = re.compile(
    r"(?:v=|youtu\.be/|/shorts/|/embed/|/live/)([A-Za-z0-9_-]{11})(?:[?&#]|$)"
)


def cache_dir() -> Path:
    d = Path(os.environ.get("YT2MD_CACHE_DIR") or Path.home() / ".cache" / "yt2md-mcp")
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` so a reader sees either the old file or the whole
    new one — never a half-written one.

    Tool calls now run concurrently on worker threads, and `Path.write_text`
    truncates first and flushes in chunks, so a reader that only checks
    `path.exists()` could observe a torn file — and nothing here ever
    revalidates a cache entry, so the damage would persist. The temp file must
    live in the destination directory: `os.replace` is only atomic within a
    filesystem.
    """
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def extract_video_id(url: str) -> str | None:
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    m = VIDEO_ID_RE.search(url)
    return m.group(1) if m else None


def transcript_path(video_id: str) -> Path:
    return cache_dir() / f"{video_id}.md"


def read_frontmatter(path: Path) -> dict[str, str]:
    """Parse the flat YAML frontmatter our renderer writes (quoted scalars)."""
    fm: dict[str, str] = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    if not lines or lines[0] != "---":
        return fm
    for line in lines[1:]:
        if line == "---":
            break
        key, _, value = line.partition(": ")
        value = value.strip()
        if value.startswith('"') and value.endswith('"'):
            value = value[1:-1].replace('\\"', '"').replace("\\\\", "\\")
        fm[key] = value
    return fm


def toc_and_preview(path: Path, preview_chars: int = 2000) -> tuple[list[str], str]:
    """Timecode table of contents (### headers) and the first
    `preview_chars` characters of the transcript body."""
    text = path.read_text(encoding="utf-8")
    toc = re.findall(r"^### \[(\d{2}:\d{2}:\d{2})\]", text, flags=re.MULTILINE)
    idx = text.find("## Transcript")
    if idx == -1:
        idx = text.find("## Транскрипт")  # files cached by older versions
    body = text[idx:] if idx != -1 else text
    return toc, body[:preview_chars]


def channel_videos_path(channel_id: str) -> Path:
    return cache_dir() / f"{channel_id}-videos.json"


# --- channel_id resolve cache (for list_channel_videos) ---

def _channels_file() -> Path:
    return cache_dir() / "channels.json"


def get_cached_channel_id(channel_url: str) -> str | None:
    try:
        return json.loads(_channels_file().read_text(encoding="utf-8")).get(channel_url)
    except (OSError, ValueError):
        return None


def cache_channel_id(channel_url: str, channel_id: str) -> None:
    path = _channels_file()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data[channel_url] = channel_id
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=1))
