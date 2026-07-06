"""YouTube channel RSS feed: latest ~15 videos in one cheap HTTP request."""

from __future__ import annotations

import re
import urllib.request
import xml.etree.ElementTree as ET

NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
}

CHANNEL_ID_RE = re.compile(r"/channel/(UC[A-Za-z0-9_-]{22})")


def feed_url(channel_id: str) -> str:
    return f"https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}"


def channel_id_from_url(channel_url: str) -> str | None:
    m = CHANNEL_ID_RE.search(channel_url)
    return m.group(1) if m else None


def parse_feed(xml_text: str | bytes) -> list[dict]:
    root = ET.fromstring(xml_text)
    videos = []
    for entry in root.findall("atom:entry", NS):
        video_id = entry.findtext("yt:videoId", default="", namespaces=NS)
        if not video_id:
            continue
        videos.append(
            {
                "video_id": video_id,
                "title": entry.findtext("atom:title", default="", namespaces=NS),
                "url": f"https://www.youtube.com/watch?v={video_id}",
                "published": entry.findtext("atom:published", default="", namespaces=NS),
            }
        )
    return videos


def fetch_feed(channel_id: str, timeout: float = 15.0) -> list[dict]:
    req = urllib.request.Request(
        feed_url(channel_id), headers={"User-Agent": "yt2md-mcp"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return parse_feed(resp.read())
