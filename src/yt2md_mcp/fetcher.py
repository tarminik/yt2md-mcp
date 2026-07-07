"""yt-dlp wrapper: cascading metadata fetch + subtitle track download.

Port of MetadataFetcher.swift from yt-kb-app, with one simplification: the
metadata already contains signed URLs for every subtitle track and format,
so instead of a second cascading yt-dlp invocation (SubsDownloader.swift)
we download the json3 track URL directly through the same YoutubeDL
instance (reusing its cookies and headers).

Cascade:
  Layer 1 — plain extract_info (with cookies if configured); if cookies are
            set but the result has no subtitle tracks at all, retry without
            cookies and prefer that result when it does have tracks.
  Layer 2 — on "Requested format is not available": retry without cookies.
  Layer 3 — aggressive: player_client=web_safari,web,android + permissive
            format selector.
"""

from __future__ import annotations

import os

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

from .planner import NON_TRANSCRIPT_KEYS

AGGRESSIVE_OPTS = {
    "extractor_args": {"youtube": {"player_client": ["web_safari", "web", "android"]}},
    "format": "bv*+ba/b/best/bestvideo/bestaudio/worst",
}


class FetchError(Exception):
    """yt-dlp failure with a message suitable for showing to the agent."""


def _friendly(msg: str) -> str:
    low = msg.lower()
    if "sign in to confirm" in low or "not a bot" in low:
        browser = cookies_browser()
        if browser:
            return (
                f"YouTube bot check. Cookies from \u201c{browser}\u201d didn't help \u2014 "
                f"log into YouTube in that browser and retry."
            )
        return (
            "YouTube bot check. Set the YT2MD_COOKIES_BROWSER env var "
            "(chrome/firefox/safari/brave/edge) \u2014 the server will use the "
            "logged-in browser's cookies."
        )
    return msg


def cookies_browser() -> str | None:
    return os.environ.get("YT2MD_COOKIES_BROWSER") or None


def videos_tab_url(channel_url: str) -> str:
    """Point a channel URL at its /videos tab (idempotent; keeps an explicit
    /shorts or /streams tab if the caller asked for one)."""
    base = channel_url.split("?", 1)[0].split("#", 1)[0].rstrip("/")
    if base.endswith(("/videos", "/shorts", "/streams")):
        return base
    if base.endswith("/featured"):
        base = base[: -len("/featured")]
    return base + "/videos"


class Fetcher:
    def __init__(self, browser: str | None = None):
        self.browser = browser if browser is not None else cookies_browser()
        # The YoutubeDL instance whose (possibly cookie-authenticated)
        # session produced the last successful metadata — reused for
        # downloading subtitle track URLs.
        self._ydl: YoutubeDL | None = None

    def _make_ydl(self, with_cookies: bool, aggressive: bool) -> YoutubeDL:
        opts: dict = {
            "quiet": True,
            "no_warnings": True,
            "skip_download": True,
            "ignore_no_formats_error": True,
            "noprogress": True,
            # yt-dlp only enables deno by default; the YouTube extractor
            # needs *some* JS runtime, so accept whatever is installed.
            "js_runtimes": {"deno": {}, "node": {}, "bun": {}},
        }
        if with_cookies and self.browser:
            opts["cookiesfrombrowser"] = (self.browser,)
        if aggressive:
            opts.update(AGGRESSIVE_OPTS)
        return YoutubeDL(opts)

    def _extract(self, url: str, with_cookies: bool, aggressive: bool) -> dict:
        ydl = self._make_ydl(with_cookies, aggressive)
        info = ydl.extract_info(url, download=False)
        if info is None:
            raise FetchError("yt-dlp returned an empty result")
        self._ydl = ydl
        return info

    def fetch_metadata(self, url: str) -> dict:
        info = self._fetch_metadata(url)
        # With ignore_no_formats_error the bot-check ("Sign in to confirm")
        # doesn't raise — yt-dlp falls back to bare initial data: no
        # duration, no subtitle tracks. Surface it instead of pretending
        # the video has no subs.
        if info.get("duration") is None and not _has_any_subs(info):
            raise FetchError(_friendly("sign in to confirm you're not a bot"))
        return info

    def _fetch_metadata(self, url: str) -> dict:
        try:
            info = self._extract(url, with_cookies=True, aggressive=False)
            if self.browser and not _has_any_subs(info):
                try:
                    anon = self._extract(url, with_cookies=False, aggressive=False)
                    if _has_any_subs(anon):
                        return anon
                except DownloadError:
                    pass
            return info
        except DownloadError as e:
            msg = str(e)
            if "format is not available" in msg.lower():
                if self.browser:
                    try:
                        return self._extract(url, with_cookies=False, aggressive=False)
                    except DownloadError:
                        pass
                try:
                    return self._extract(url, with_cookies=True, aggressive=True)
                except DownloadError as e3:
                    raise FetchError(_friendly(str(e3))) from e3
            raise FetchError(_friendly(msg)) from e

    def download_track(self, track_formats: list[dict], ext: str = "json3") -> bytes:
        """Download one subtitle track given its format list from metadata."""
        entry = next((f for f in track_formats if f.get("ext") == ext), None)
        if entry is None or not entry.get("url"):
            available = sorted({f.get("ext", "?") for f in track_formats})
            raise FetchError(
                f"track has no {ext} format (available: {', '.join(available)})"
            )
        ydl = self._ydl or self._make_ydl(with_cookies=True, aggressive=False)
        try:
            with ydl.urlopen(entry["url"]) as resp:
                return resp.read()
        except Exception as e:
            raise FetchError(_friendly(str(e))) from e

    def list_videos(self, channel_url: str, limit: int = 0) -> tuple[dict, list[dict]]:
        """Flat listing of a channel's /videos tab: (channel info, videos).

        One yt-dlp request per ~100 videos, no per-video pages. limit=0
        walks the whole channel."""
        ydl = self._make_ydl(with_cookies=True, aggressive=False)
        ydl.params["extract_flat"] = True
        if limit > 0:
            ydl.params["playlist_items"] = f"1:{limit}"
        try:
            info = ydl.extract_info(videos_tab_url(channel_url), download=False)
        except DownloadError as e:
            raise FetchError(_friendly(str(e))) from e
        entries = (info or {}).get("entries") or []
        videos = [
            {
                "video_id": e["id"],
                "title": e.get("title") or "",
                "url": e.get("url") or f"https://www.youtube.com/watch?v={e['id']}",
                "duration_seconds": e.get("duration"),
                "view_count": e.get("view_count"),
            }
            for e in entries
            if e.get("id")
        ]
        return info or {}, videos

    def resolve_channel_id(self, channel_url: str) -> tuple[str, str]:
        """Resolve any channel URL (@handle, /c/, /user/) to (channel_id,
        channel_title) with one flat, single-item yt-dlp call."""
        ydl = self._make_ydl(with_cookies=True, aggressive=False)
        ydl.params.update({"extract_flat": True, "playlist_items": "0"})
        try:
            info = ydl.extract_info(channel_url, download=False)
        except DownloadError as e:
            raise FetchError(_friendly(str(e))) from e
        channel_id = (info or {}).get("channel_id") or (info or {}).get("id")
        if not channel_id or not channel_id.startswith("UC"):
            raise FetchError(f"failed to resolve channel_id for {channel_url}")
        return channel_id, (info.get("channel") or info.get("title") or "")


def _has_any_subs(info: dict) -> bool:
    for table in (info.get("subtitles"), info.get("automatic_captions")):
        if table and any(k not in NON_TRANSCRIPT_KEYS for k in table):
            return True
    return False
