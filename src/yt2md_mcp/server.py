"""MCP server (stdio): get_video_info, get_transcript, list_channel_videos."""

from __future__ import annotations

import os

from mcp.server.fastmcp import FastMCP

from . import cache, planner, rss
from .fetcher import FetchError, Fetcher
from .parser import parse_json3
from .renderer import Transcript, VideoMeta, render

mcp = FastMCP(
    "yt2md",
    instructions=(
        "Транскрипты YouTube-видео в markdown. Сначала get_video_info (дёшево), "
        "затем get_transcript — он пишет полный транскрипт в файл и возвращает "
        "путь: читайте/grep'айте файл, не просите транскрипт целиком в ответ."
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
            "Полный транскрипт — в transcript_file (markdown, чанки по 150с "
            "с таймкод-ссылками). Читайте или grep'айте его напрямую."
        ),
    }


@mcp.tool()
def get_video_info(url: str) -> dict:
    """Метаданные YouTube-видео без скачивания транскрипта: название, канал,
    длительность, дата, просмотры, язык оригинала и доступные языки субтитров
    (ручные и автоматические). Дёшево — вызывайте перед get_transcript."""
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


@mcp.tool()
def get_transcript(url: str, language: str | None = None) -> dict:
    """Скачать транскрипт YouTube-видео как markdown-файл (кэшируется).
    Возвращает метаданные, путь к файлу, оглавление по таймкодам и превью.
    `language` — необязательный код языка (например "ru"): будет выбран в
    первую очередь, иначе приоритет: язык оригинала → английский → любой."""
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
                "У видео нет субтитров ни на одном языке. Если видео свежее — "
                "авто-сабы у YouTube появляются через несколько часов или суток, "
                "попробуйте позже."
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
            errors.append(f"{attempt.lang_key}/{'auto' if attempt.is_auto else 'manual'}: пустой трек")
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

    return {"error": "Не удалось скачать ни один трек: " + "; ".join(errors)}


@mcp.tool()
def list_channel_videos(channel_url: str, limit: int = 15) -> dict:
    """Последние видео канала (до ~15) через RSS-фид — быстро, без yt-dlp.
    Принимает любой URL канала: /channel/UC…, @handle, /c/…, /user/…"""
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
        return {"error": f"не удалось получить RSS-фид: {e}"}
    return {"channel_id": channel_id, "videos": videos[: max(1, limit)]}


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
