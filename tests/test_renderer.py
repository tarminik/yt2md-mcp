from datetime import date

from yt2md_mcp.parser import Segment
from yt2md_mcp.renderer import Transcript, VideoMeta, chunk, format_timestamp, render


def make_meta(**kwargs):
    defaults = dict(
        video_id="dQw4w9WgXcQ",
        title='Video with "quotes"',
        channel="Test Channel",
        channel_url="https://www.youtube.com/@test",
        url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
        upload_date="20240315",
        duration=212.0,
        view_count=1234567,
        description="Line one\n\nLine two",
        original_language="en",
    )
    defaults.update(kwargs)
    return VideoMeta(**defaults)


def make_transcript(n_segments=5, step=60.0):
    segs = [Segment(i * step, i * step + 3, f"segment {i}") for i in range(n_segments)]
    return Transcript(language="en", source="auto", is_fallback=False, segments=segs)


def test_frontmatter_and_structure():
    md = render(make_meta(), make_transcript(), today=date(2026, 7, 6))
    lines = md.splitlines()
    assert lines[0] == "---"
    assert 'title: "Video with \\"quotes\\""' in md
    assert 'video_id: "dQw4w9WgXcQ"' in md
    assert "published: 2024-03-15" in md
    assert "duration: 00:03:32" in md
    assert "view_count: 1234567" in md
    assert "transcribed_at: 2026-07-06" in md
    assert "# Video with" in md
    assert "<details><summary>Video description</summary>" in md
    assert "## Transcript" in md
    assert "fallback_from" not in md


def test_timecode_links():
    md = render(make_meta(), make_transcript(n_segments=6, step=60.0))
    # chunks of 150s: segments at 0,60,120 / 180,240,300
    assert "### [00:00:00](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=0s)" in md
    assert "### [00:03:00](https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=180s)" in md


def test_fallback_frontmatter():
    t = make_transcript()
    t.is_fallback = True
    md = render(make_meta(original_language="ru"), t)
    assert 'fallback_from: "ru"' in md


def test_chunking_window():
    segs = [Segment(s, s + 1, "x") for s in (0, 100, 149, 150, 400)]
    chunks = chunk(segs, window=150)
    assert [len(c) for c in chunks] == [3, 1, 1]
    assert chunks[1][0].start == 150


def test_format_timestamp():
    assert format_timestamp(3661) == "01:01:01"
    assert format_timestamp(0) == "00:00:00"
