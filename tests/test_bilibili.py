import pytest
from pathlib import Path

from fetch_anything.bilibili.ytdlp import (
    YtdlpDownloadOptions,
    YtdlpError,
    bilibili_cookies_user_action,
    build_ytdlp_cmd,
    default_subtitle_languages,
    ensure_bilibili_cookies,
    extract_bvid,
    infer_bilibili_subtitle_languages,
    pick_subtitle_file,
    subtitle_to_plain_text,
    video_url,
    ytdlp_should_try,
    ytdlp_skip_reason,
)

INTEGRATION_BVID = "BV1ckKZ6HE9J"
MIN_SUBTITLE_CHARS = 40


def test_extract_bvid():
    assert extract_bvid("BV1ckKZ6HE9J") == "BV1ckKZ6HE9J"
    assert extract_bvid("https://www.bilibili.com/video/BV1ckKZ6HE9J/") == "BV1ckKZ6HE9J"
    assert extract_bvid("av170001") == "av170001"


def test_extract_bvid_invalid():
    with pytest.raises(YtdlpError):
        extract_bvid("not-a-url")


def test_video_url():
    assert video_url("BV1ckKZ6HE9J") == "https://www.bilibili.com/video/BV1ckKZ6HE9J"


def test_default_subtitle_languages():
    assert "ai-zh" in default_subtitle_languages()


def test_infer_bilibili_subtitle_languages():
    payload = {
        "automatic_captions": {"ai-zh": [{"ext": "srt"}], "ai-en": [{"ext": "srt"}]},
        "subtitles": {},
    }
    langs = infer_bilibili_subtitle_languages(payload)
    assert langs[0] == "ai-zh"


def test_build_ytdlp_cmd_subtitles_only():
    cmd = build_ytdlp_cmd(
        video_url("BV1ckKZ6HE9J"),
        "/tmp/%(id)s",
        YtdlpDownloadOptions(
            download_video=False,
            download_subtitles=True,
            subtitle_languages=("ai-zh",),
        ),
    )
    assert "--skip-download" in cmd
    assert "--write-auto-sub" in cmd
    assert "--js-runtimes" not in cmd
    assert video_url("BV1ckKZ6HE9J") in cmd


def test_build_ytdlp_cmd_video_and_subtitles():
    cmd = build_ytdlp_cmd(
        video_url("BV1ckKZ6HE9J"),
        "/tmp/%(id)s",
        YtdlpDownloadOptions(
            download_video=True,
            download_subtitles=True,
            subtitle_languages=("ai-zh",),
        ),
    )
    assert "--skip-download" not in cmd
    assert "-f" in cmd


def test_subtitle_to_plain_text():
    srt = """1
00:00:00,040 --> 00:00:01,980
你好世界
"""
    assert subtitle_to_plain_text(srt) == "你好世界"


def test_pick_subtitle_file_prefers_ai_zh(tmp_path: Path):
    (tmp_path / "BV1.ai-en.srt").write_text("en")
    zh = tmp_path / "BV1.ai-zh.srt"
    zh.write_text("zh")
    assert pick_subtitle_file(tmp_path, "BV1", ("ai-zh", "ai-en")) == zh


def test_ytdlp_should_try_false_without_auth(monkeypatch):
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp.settings.bilibili_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp.settings.bilibili_ytdlp_cookies_browser", "")
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp.settings.bilibili_ytdlp_cookies_file", "")
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp._resolve_cookies_path", lambda: None)
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp._can_retry_with_browser", lambda: False)
    assert ytdlp_should_try() is False
    assert "no cookies configured" in ytdlp_skip_reason()


def test_bilibili_cookies_user_action_mentions_refresh():
    action = bilibili_cookies_user_action()
    assert "bilibili.com" in action
    assert "刷新" in action or "重新" in action


def test_ensure_bilibili_cookies_prefers_browser(monkeypatch):
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp._prefer_browser_cookies", lambda: True)
    monkeypatch.setattr("fetch_anything.bilibili.ytdlp._can_retry_with_browser", lambda: True)
    result = ensure_bilibili_cookies()
    assert result.ok
    assert "browser" in result.message


@pytest.mark.integration
def test_fetch_bilibili_subtitle_integration():
    from fetch_anything.bilibili.ytdlp import fetch_subtitle_text_sync, ytdlp_should_try

    if not ytdlp_should_try():
        pytest.skip(ytdlp_skip_reason())

    text, action = fetch_subtitle_text_sync(INTEGRATION_BVID, languages=("ai-zh",))
    if not text:
        pytest.skip(action or "no subtitle")
    assert len(text.strip()) >= MIN_SUBTITLE_CHARS
