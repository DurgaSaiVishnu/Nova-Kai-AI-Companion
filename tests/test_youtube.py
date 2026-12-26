from companion.tools import first_video


def test_first_video_skips_other_ids():
    page = '{"adVideo":{"videoId":"AAAAAAAAAAA"}},{"videoRenderer":{"videoId":"abc-DEF_123"'
    assert first_video(page) == "abc-DEF_123"
    assert first_video("nothing here") is None
