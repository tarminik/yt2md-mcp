from pathlib import Path

from yt2md_mcp.parser import Segment, dedupe, parse_json3

FIXTURE = Path(__file__).parent / "fixtures" / "sample.json3"


def test_parse_fixture():
    segments = parse_json3(FIXTURE.read_bytes())
    assert segments, "fixture must produce segments"
    assert segments[0].start == 0.5
    assert all(s.text for s in segments)
    # rolling captions collapsed: no exact-duplicate texts
    texts = [s.text.lower() for s in segments]
    assert len(texts) == len(set(texts))


def test_multi_seg_event_joined():
    segments = parse_json3(FIXTURE.read_bytes())
    joined = " ".join(s.text for s in segments)
    assert "talking about auto-captions" in joined


def test_dedupe_prefix_merge():
    segs = [
        Segment(0, 2, "Hello and"),
        Segment(2, 4, "Hello and welcome"),
        Segment(4, 6, "Next line"),
        Segment(6, 8, "next line"),  # case-insensitive repeat
    ]
    out = dedupe(segs)
    assert out == [Segment(0, 4, "Hello and welcome"), Segment(4, 6, "Next line")]


def test_events_without_segs_skipped():
    data = '{"events": [{"tStartMs": 0, "dDurationMs": 100}, {"tStartMs": 100, "dDurationMs": 100, "segs": [{"utf8": "ok"}]}]}'
    segments = parse_json3(data)
    assert [s.text for s in segments] == ["ok"]
