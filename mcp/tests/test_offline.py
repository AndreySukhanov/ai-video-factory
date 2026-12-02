"""Offline tests: no network, no keys."""
import base64

import pytest

from avf_mcp import prompts, storyboard, video


def test_search_filter_sorts_by_views_and_keeps_shorts():
    # any date: sort=views, duration=short -> the value YouTube itself uses
    assert video.search_filter("any") == "CAMSAhgB"
    raw = base64.b64decode(video.search_filter("month"))
    assert raw == bytes([0x08, 0x03, 0x12, 0x04, 0x08, 0x04, 0x18, 0x01])


def test_search_filter_rejects_unknown_period():
    with pytest.raises(video.VideoError):
        video.search_filter("decade")


@pytest.mark.parametrize("url,vid", [
    ("https://www.youtube.com/shorts/dH4gxobvr9I", "dH4gxobvr9I"),
    ("https://www.youtube.com/watch?v=dH4gxobvr9I&t=3", "dH4gxobvr9I"),
    ("https://youtu.be/dH4gxobvr9I", "dH4gxobvr9I"),
    ("https://www.tiktok.com/@a/video/123", None),
])
def test_video_id(url, vid):
    assert video.video_id(url) == vid


def test_rank_prefers_viral_coefficient_over_raw_views():
    big = video.VideoStats(url="a", views=5_000_000, subscribers=50_000_000, viral_coef=0.1)
    small = video.VideoStats(url="b", views=2_000_000, subscribers=5_000, viral_coef=400.0)
    hidden = video.VideoStats(url="c", views=9_000_000)
    assert [v.url for v in video.rank([big, hidden, small])] == ["b", "a", "c"]


def test_stats_from_ytdlp_json():
    s = video._stats_from_json({"view_count": 701_000_000, "channel_follower_count": 1_560_000,
                                "upload_date": "20250331", "title": "t", "duration": 26}, "u")
    assert s.viral_coef == 449.4 and s.upload_date == "2025-03-31"


def test_keyframe_times_are_evenly_spread_inside_the_video():
    t = video.keyframe_times(26, 6)
    assert len(t) == 6 and t[0] > 0 and t[-1] < 26 and t == sorted(t)


def test_adapt_instructions_embed_pattern_and_hero():
    text = prompts.adapt_instructions('{"hook": "x"}', "a baker in Lisbon")
    assert '{"hook": "x"}' in text and "baker in Lisbon" in text and '"series_title": str' in text


def test_decode_schema_forbids_title_only_stories():
    assert "Never fill a story from the title alone" in prompts.DECODE


SERIES = {"series_title": "S", "anchor_prompt": "a", "hero": {"name": "K", "character_card": "girl"},
          "episodes": [{"title": "t", "frame_prompt": "p"}]}


def test_validate_series_ok_and_errors():
    assert len(storyboard.validate(SERIES)) == 1
    with pytest.raises(storyboard.StoryboardError, match="character_card"):
        storyboard.validate({**SERIES, "hero": {"name": "K"}})
    with pytest.raises(storyboard.StoryboardError, match="missing"):
        storyboard.validate({"hero": {}})


def test_frame_prompt_carries_character_card_and_reference_note():
    p1 = storyboard.frame_prompt(SERIES, SERIES["episodes"][0], with_reference=False)
    p2 = storyboard.frame_prompt(SERIES, SERIES["episodes"][0], with_reference=True)
    assert "girl" in p1 and "attached image" not in p1 and "attached image" in p2


def test_server_lists_four_tools():
    import anyio

    from avf_mcp.server import mcp

    names = {t.name for t in anyio.run(mcp.list_tools)}
    assert names == {"search_viral_shorts", "fetch_viral_video", "new_series_brief", "render_storyboard"}
