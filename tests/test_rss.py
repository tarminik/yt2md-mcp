from pathlib import Path

from yt2md_mcp.rss import channel_id_from_url, feed_url, parse_feed

FIXTURE = Path(__file__).parent / "fixtures" / "sample-feed.xml"


def test_parse_feed():
    videos = parse_feed(FIXTURE.read_text(encoding="utf-8"))
    assert videos[0]["video_id"] == "abcdefghijk"
    assert videos[0]["title"] == "Первое видео в feed"
    assert videos[0]["url"] == "https://www.youtube.com/watch?v=abcdefghijk"
    assert videos[0]["published"].startswith("2026-05-10")
    assert len(videos) >= 2


def test_channel_id_from_url():
    assert (
        channel_id_from_url("https://www.youtube.com/channel/UCHnyfMqiRRG1u-2MsSQLbXA")
        == "UCHnyfMqiRRG1u-2MsSQLbXA"
    )
    assert channel_id_from_url("https://www.youtube.com/@veritasium") is None


def test_feed_url():
    assert feed_url("UCX") == "https://www.youtube.com/feeds/videos.xml?channel_id=UCX"
