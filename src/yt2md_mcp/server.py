"""MCP server (stdio): get_video_info, get_transcript, list_channel_videos."""

from __future__ import annotations

import json
import os

from mcp.server import MCPServer

from . import __version__, cache, planner, rss
from .fetcher import FetchError, Fetcher
from .parser import parse_json3
from .renderer import Transcript, VideoMeta, render

server = MCPServer(
    "yt2md",
    version=__version__,
    instructions=(
        "YouTube video transcripts as markdown. Call get_video_info first "
        "(cheap), then get_transcript — it writes the full transcript to a "
        "file and returns the path: read/grep that file instead of asking "
        "for the whole transcript in the response."
    ),
)


def _lang_priority() -> list[str]:
    env = os.environ.get("YT2MD_LANG_PRIORITY")
    if env:
        return [t.strip() for t in env.split(",") if t.strip()]
    return list(planner.DEFAULT_PRIORITY)


def _meta_from_info(info: dict) -> VideoMeta:
    vid = info["id"]
    return VideoMeta(
        video_id=vid,
        title=info.get("title") or vid,
        channel=info.get("channel") or info.get("uploader") or "",
        channel_url=info.get("channel_url") or info.get("uploader_url") or "",
        url=info.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}",
        upload_date=info.get("upload_date"),
        duration=info.get("duration"),
        view_count=info.get("view_count"),
        description=info.get("description") or "",
        original_language=info.get("language"),
    )


def _sub_langs(table: dict | None) -> list[str]:
    return sorted(k for k in (table or {}) if k not in planner.NON_TRANSCRIPT_KEYS)


def _cached_response(video_id: str) -> dict:
    path = cache.transcript_path(video_id)
    fm = cache.read_frontmatter(path)
    toc, preview = cache.toc_and_preview(path)
    return {
        "title": fm.get("title", ""),
        "channel": fm.get("channel", ""),
        "url": fm.get("url", ""),
        "published": fm.get("published", ""),
        "duration": fm.get("duration", ""),
        "language": fm.get("language", ""),
        "source": fm.get("source", ""),
        "fallback_from": fm.get("fallback_from"),
        "cached": True,
        "transcript_file": str(path),
        "toc": toc,
        "preview": preview,
        "hint": (
            "The full transcript is in transcript_file (markdown, 150s chunks "
            "with timecode links). Read or grep it directly."
        ),
    }


@server.tool()
def get_video_info(url: str) -> dict:
    """YouTube video metadata without downloading a transcript: title,
    channel, duration, date, views, original language, and available subtitle
    languages (manual and auto). Cheap — call before get_transcript."""
    video_id = cache.extract_video_id(url)
    cached = bool(video_id and cache.transcript_path(video_id).exists())
    try:
        info = Fetcher().fetch_metadata(url)
    except FetchError as e:
        return {"error": str(e)}
    meta = _meta_from_info(info)
    return {
        "video_id": meta.video_id,
        "title": meta.title,
        "channel": meta.channel,
        "channel_url": meta.channel_url,
        "url": meta.url,
        "published": meta.upload_date and f"{meta.upload_date[:4]}-{meta.upload_date[4:6]}-{meta.upload_date[6:]}",
        "duration_seconds": meta.duration,
        "view_count": meta.view_count,
        "original_language": meta.original_language,
        "manual_subtitle_languages": _sub_langs(info.get("subtitles")),
        "auto_caption_languages": _sub_langs(info.get("automatic_captions")),
        "cached": cached,
    }


@server.tool()
def get_transcript(url: str, language: str | None = None) -> dict:
    """Download a YouTube video transcript as a markdown file (cached).
    Returns metadata, the file path, a timecode table of contents, and a
    preview. `language` is an optional language code (e.g. "ru") tried
    first; otherwise: original language → English → any."""
    video_id = cache.extract_video_id(url)
    if video_id and cache.transcript_path(video_id).exists():
        return _cached_response(video_id)

    fetcher = Fetcher()
    try:
        info = fetcher.fetch_metadata(url)
    except FetchError as e:
        return {"error": str(e)}

    video_id = info["id"]
    path = cache.transcript_path(video_id)
    if path.exists():
        return _cached_response(video_id)

    priority = _lang_priority()
    if language:
        priority = [language] + priority
    auto = info.get("automatic_captions")
    manual = info.get("subtitles")
    plan = planner.build_plan(auto, manual, info.get("language"), priority)
    if not plan:
        return {
            "error": (
                "The video has no subtitles in any language. If it was "
                "published recently, YouTube auto-captions can take hours "
                "or days to appear — try again later."
            )
        }

    errors: list[str] = []
    for attempt in plan:
        table = auto if attempt.is_auto else manual
        formats = (table or {}).get(attempt.lang_key) or []
        try:
            segments = parse_json3(fetcher.download_track(formats))
        except (FetchError, ValueError) as e:
            errors.append(f"{attempt.lang_key}/{'auto' if attempt.is_auto else 'manual'}: {e}")
            continue
        if not segments:
            errors.append(f"{attempt.lang_key}/{'auto' if attempt.is_auto else 'manual'}: empty track")
            continue
        transcript = Transcript(
            language=attempt.lang_key,
            source="auto" if attempt.is_auto else "manual",
            is_fallback=planner.is_fallback(attempt.lang_key, info.get("language")),
            segments=segments,
        )
        path.write_text(render(_meta_from_info(info), transcript), encoding="utf-8")
        response = _cached_response(video_id)
        response["cached"] = False
        return response

    return {"error": "Failed to download any subtitle track: " + "; ".join(errors)}


RESPONSE_VIDEOS_MAX = 50


@server.tool()
def list_channel_videos(channel_url: str, limit: int = 15) -> dict:
    """List a channel's videos. Accepts any channel URL: /channel/UC…,
    @handle, /c/…, /user/… With limit 1–15 the RSS feed is used (fast,
    latest uploads only). With limit > 15 or limit=0 (= ALL videos) the
    channel's /videos tab is walked via yt-dlp — slower on big channels;
    long results are written to a JSON file and the response holds the
    first 50 plus the file path."""
    if 1 <= limit <= 15:
        channel_id = rss.channel_id_from_url(channel_url) or cache.get_cached_channel_id(channel_url)
        if not channel_id:
            try:
                channel_id, _ = Fetcher().resolve_channel_id(channel_url)
            except FetchError as e:
                return {"error": str(e)}
            cache.cache_channel_id(channel_url, channel_id)
        try:
            videos = rss.fetch_feed(channel_id)
        except Exception as e:
            return {"error": f"failed to fetch the RSS feed: {e}"}
        return {"channel_id": channel_id, "videos": videos[:limit]}

    try:
        info, videos = Fetcher().list_videos(channel_url, limit=max(limit, 0))
    except FetchError as e:
        return {"error": str(e)}
    channel_id = info.get("channel_id") or info.get("id") or ""
    result: dict = {
        "channel_id": channel_id,
        "channel": info.get("channel") or info.get("title") or "",
        "count": len(videos),
        "videos": videos[:RESPONSE_VIDEOS_MAX],
    }
    if channel_id:
        cache.cache_channel_id(channel_url, channel_id)
    if len(videos) > RESPONSE_VIDEOS_MAX:
        path = cache.channel_videos_path(channel_id or "channel")
        path.write_text(
            json.dumps(videos, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        result["videos_file"] = str(path)
        result["hint"] = (
            f"The response holds the first {RESPONSE_VIDEOS_MAX} of "
            f"{len(videos)} videos; the full list is in videos_file (JSON)."
        )
    return result


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
