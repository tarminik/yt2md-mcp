from yt2md_mcp import cache


def test_extract_video_id():
    assert cache.extract_video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert cache.extract_video_id("https://youtu.be/dQw4w9WgXcQ?t=10") == "dQw4w9WgXcQ"
    assert cache.extract_video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert cache.extract_video_id("dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert cache.extract_video_id("https://www.youtube.com/@handle") is None


def test_frontmatter_and_toc(tmp_path, monkeypatch):
    monkeypatch.setenv("YT2MD_CACHE_DIR", str(tmp_path))
    from datetime import date

    from yt2md_mcp.parser import Segment
    from yt2md_mcp.renderer import Transcript, VideoMeta, render

    meta = VideoMeta(
        video_id="dQw4w9WgXcQ",
        title='T "q"',
        channel="C",
        channel_url="https://www.youtube.com/@c",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
    )
    t = Transcript("en", "auto", False, [Segment(0, 2, "hello"), Segment(200, 202, "world")])
    path = cache.transcript_path("dQw4w9WgXcQ")
    path.write_text(render(meta, t, today=date(2026, 7, 6)), encoding="utf-8")

    fm = cache.read_frontmatter(path)
    assert fm["title"] == 'T "q"'
    assert fm["language"] == "en"

    toc, preview = cache.toc_and_preview(path)
    assert toc == ["00:00:00", "00:03:20"]
    assert preview.startswith("## Транскрипт")
