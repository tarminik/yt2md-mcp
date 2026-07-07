from yt2md_mcp.fetcher import videos_tab_url


def test_handle_url():
    assert videos_tab_url("https://www.youtube.com/@veritasium") == (
        "https://www.youtube.com/@veritasium/videos"
    )


def test_channel_id_url_with_trailing_slash():
    assert videos_tab_url("https://www.youtube.com/channel/UCabc/") == (
        "https://www.youtube.com/channel/UCabc/videos"
    )


def test_already_videos_tab():
    assert videos_tab_url("https://www.youtube.com/@x/videos") == (
        "https://www.youtube.com/@x/videos"
    )


def test_explicit_shorts_tab_kept():
    assert videos_tab_url("https://www.youtube.com/@x/shorts") == (
        "https://www.youtube.com/@x/shorts"
    )


def test_featured_tab_replaced():
    assert videos_tab_url("https://www.youtube.com/@x/featured") == (
        "https://www.youtube.com/@x/videos"
    )


def test_query_string_stripped():
    assert videos_tab_url("https://www.youtube.com/@x?si=abc") == (
        "https://www.youtube.com/@x/videos"
    )
