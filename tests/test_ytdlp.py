import json
import subprocess
from pathlib import Path

import pytest

from fetch_anything.youtube.transcript import _parse_caption_tracks, _pick_track, _segments_to_text
from fetch_anything.youtube.ytdlp import (
    YtdlpDownloadOptions,
    YtdlpError,
    build_ytdlp_cmd,
    ensure_youtube_cookies,
    ensure_youtube_pot_provider,
    export_youtube_cookies_sync,
    infer_original_subtitle_languages,
    extract_video_id,
    fetch_subtitle_text_sync,
    pick_subtitle_file,
    subtitle_to_plain_text,
    watch_url,
    youtube_cookies_user_action,
    youtube_pot_user_action,
    default_subtitle_languages,
    ytdlp_should_try,
    ytdlp_skip_reason,
    _stderr_indicates_po_token_issue,
)

INTEGRATION_VIDEO_ID = "S8UTk-lm3DY"
MIN_SUBTITLE_CHARS = 40


def test_parse_caption_tracks():
    html = '{"captionTracks": [{"languageCode": "en", "baseUrl": "https://x.test/cap"}], "videoDetails": {}}'
    tracks = _parse_caption_tracks(html)
    assert len(tracks) == 1
    assert tracks[0]["languageCode"] == "en"


def test_pick_track_prefers_configured_language():
    tracks = [
        {"languageCode": "en", "baseUrl": "https://a"},
        {"languageCode": "zh-Hans", "baseUrl": "https://b"},
    ]
    assert _pick_track(tracks, preferred_langs=("zh-Hans", "zh", "en"))["languageCode"] == "zh-Hans"


def test_pick_track_prefers_manual_when_no_preference():
    tracks = [
        {"languageCode": "en", "kind": "asr", "baseUrl": "https://a"},
        {"languageCode": "ja", "kind": "standard", "baseUrl": "https://b"},
    ]
    assert _pick_track(tracks, preferred_langs=())["languageCode"] == "ja"


def test_segments_to_text():
    data = {
        "events": [
            {"segs": [{"utf8": "Hello "}, {"utf8": "world"}]},
            {"segs": [{"utf8": "\n"}]},
        ]
    }
    assert _segments_to_text(data) == "Hello world"


def test_extract_video_id():
    assert extract_video_id("S8UTk-lm3DY") == "S8UTk-lm3DY"
    assert extract_video_id("https://www.youtube.com/watch?v=S8UTk-lm3DY") == "S8UTk-lm3DY"
    assert extract_video_id("https://youtu.be/S8UTk-lm3DY") == "S8UTk-lm3DY"


def test_extract_video_id_invalid():
    with pytest.raises(YtdlpError):
        extract_video_id("not-a-url")


def test_subtitle_to_plain_text():
    srt = """1
00:00:00,080 --> 00:00:02,230
Hello world

2
00:00:02,240 --> 00:00:04,550
Second line
"""
    assert subtitle_to_plain_text(srt) == "Hello world Second line"


def test_pick_subtitle_file_prefers_configured_language(tmp_path: Path):
    (tmp_path / "vid.en.srt").write_text("en")
    zh = tmp_path / "vid.zh-Hans.srt"
    zh.write_text("zh")
    assert pick_subtitle_file(tmp_path, "vid", ("zh-Hans", "zh", "en")) == zh


def test_pick_subtitle_file_first_when_no_preference(tmp_path: Path):
    en = tmp_path / "vid.en.srt"
    en.write_text("en")
    (tmp_path / "vid.zh-Hans.srt").write_text("zh")
    assert pick_subtitle_file(tmp_path, "vid", ()) == en


def test_build_ytdlp_cmd_subtitles_only():
    cmd = build_ytdlp_cmd(
        watch_url("abc12345678"),
        "/tmp/%(id)s",
        YtdlpDownloadOptions(
            download_video=False,
            download_subtitles=True,
            subtitle_languages=("en",),
        ),
    )
    assert "--skip-download" in cmd
    assert "--write-auto-sub" in cmd
    assert watch_url("abc12345678") in cmd


def test_build_ytdlp_cmd_video_and_subtitles():
    cmd = build_ytdlp_cmd(
        watch_url("abc12345678"),
        "/tmp/%(id)s",
        YtdlpDownloadOptions(
            download_video=True,
            download_subtitles=True,
            subtitle_languages=("en",),
        ),
    )
    assert "--skip-download" not in cmd
    assert "-f" in cmd
    assert "--write-sub" in cmd


def test_build_ytdlp_cmd_requires_target():
    with pytest.raises(YtdlpError):
        build_ytdlp_cmd(
            watch_url("abc12345678"),
            "/tmp/%(id)s",
            YtdlpDownloadOptions(download_video=False, download_subtitles=False),
        )


def test_ytdlp_should_try_false_without_auth(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_js_runtime", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._resolve_cookies_path", lambda: None)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._can_retry_with_browser", lambda: False)
    assert ytdlp_should_try() is False
    assert "no cookies configured" in ytdlp_skip_reason()


def test_ytdlp_should_try_true_with_cookies_file(monkeypatch, tmp_path: Path):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tVISITOR_INFO1_LIVE\tx\n", encoding="utf-8")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", str(cookies))
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_js_runtime", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._resolve_cookies_path", lambda: cookies)
    assert ytdlp_should_try() is True


def test_ytdlp_should_try_false_when_cookies_missing_youtube_domain(monkeypatch, tmp_path: Path):
    cookies = tmp_path / "cookies.txt"
    cookies.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\tx\n", encoding="utf-8")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", str(cookies))
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_js_runtime", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._resolve_cookies_path", lambda: cookies)
    assert ytdlp_should_try() is False
    assert ".youtube.com" in ytdlp_skip_reason()


def test_ytdlp_should_try_false_in_docker_with_browser(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "chrome")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_js_runtime", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._resolve_cookies_path", lambda: None)
    dockerenv = tmp_path / ".dockerenv"
    dockerenv.touch()
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.Path", lambda p: dockerenv if p == "/.dockerenv" else Path(p))
    assert ytdlp_should_try() is False
    assert "Docker" in ytdlp_skip_reason()


def test_subtitle_lang_attempts_no_implicit_en_fallback():
    from fetch_anything.youtube.ytdlp import _subtitle_lang_attempts

    assert _subtitle_lang_attempts(("zh-Hans", "zh", "en")) == [
        ("zh-Hans",),
        ("zh",),
        ("en",),
    ]
    assert _subtitle_lang_attempts(("en",)) == [("en",)]
    assert _subtitle_lang_attempts(()) == []


def test_infer_original_subtitle_languages_prefers_video_language():
    from fetch_anything.youtube.ytdlp import infer_original_subtitle_languages

    payload = {
        "language": "en",
        "subtitles": {"en": [{}], "zh-Hans": [{}]},
        "automatic_captions": {"en": [{}]},
    }
    assert infer_original_subtitle_languages(payload) == ("en",)


def test_infer_original_subtitle_languages_manual_first():
    from fetch_anything.youtube.ytdlp import infer_original_subtitle_languages

    payload = {
        "language": "",
        "subtitles": {"ja": [{}]},
        "automatic_captions": {"en": [{}]},
    }
    assert infer_original_subtitle_languages(payload) == ("ja",)


def test_default_subtitle_languages_empty_when_unconfigured(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_transcript_languages", "")
    assert default_subtitle_languages() == ()


def test_prefer_browser_cookies_on_local_mac(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._is_docker", lambda: False)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", "")
    from fetch_anything.youtube.ytdlp import _prefer_browser_cookies

    assert _prefer_browser_cookies() is True


def test_prefer_browser_cookies_false_when_file_explicit(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._is_docker", lambda: False)
    monkeypatch.setattr(
        "fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file",
        "data/youtube_cookies.txt",
    )
    from fetch_anything.youtube.ytdlp import _prefer_browser_cookies

    assert _prefer_browser_cookies() is False


def test_ensure_youtube_cookies_uses_browser_on_local_mac(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._is_docker", lambda: False)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", "")
    result = ensure_youtube_cookies()
    assert result.ok is True
    assert "browser" in result.message


def test_youtube_cookies_user_action_for_agent():
    action = youtube_cookies_user_action(reason="subtitles_failed")
    assert "Agent" in action
    assert ".env" in action


def test_stderr_indicates_po_token_issue():
    assert _stderr_indicates_po_token_issue(
        "WARNING: There are missing subtitles languages because a PO token was not provided."
    )
    assert not _stderr_indicates_po_token_issue("subtitle files missing")


def test_youtube_pot_user_action_for_agent():
    action = youtube_pot_user_action()
    assert "PO token" in action
    assert "bgutil-ytdlp-pot-provider" in action
    assert "Agent" in action


def test_ensure_youtube_pot_provider_already_installed(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._pot_provider_installed", lambda: True)
    result = ensure_youtube_pot_provider()
    assert result.ok is True
    assert "installed" in result.message


def test_ensure_youtube_pot_provider_installs_when_missing(monkeypatch):
    calls = {"n": 0}

    def fake_installed():
        return calls["n"] > 0

    def fake_run(cmd, **kwargs):
        calls["n"] += 1
        return subprocess.CompletedProcess(cmd, 0, "ok", "")

    monkeypatch.setattr("fetch_anything.youtube.ytdlp._pot_provider_installed", fake_installed)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.subprocess.run", fake_run)
    result = ensure_youtube_pot_provider()
    assert result.ok is True
    assert "bgutil-ytdlp-pot-provider" in result.message
    assert calls["n"] == 1


def test_ensure_youtube_cookies_skips_when_disabled(monkeypatch):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", False)
    result = ensure_youtube_cookies()
    assert result.ok is True
    assert "disabled" in result.message


def test_ensure_youtube_cookies_docker_without_cookies(monkeypatch, tmp_path: Path):
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_enabled", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_auto_export_cookies", True)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_file", "")
    monkeypatch.setattr("fetch_anything.youtube.ytdlp._resolve_cookies_path", lambda: None)
    dockerenv = tmp_path / ".dockerenv"
    dockerenv.touch()
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.Path", lambda p: dockerenv if p == "/.dockerenv" else Path(p))
    result = ensure_youtube_cookies()
    assert result.ok is False
    assert result.user_action
    assert "youtube.com" in result.user_action


def test_export_youtube_cookies_sync_writes_file(monkeypatch, tmp_path: Path):
    out = tmp_path / "cookies.txt"

    def fake_run(cmd, **kwargs):
        out.write_text(".youtube.com\tTRUE\t/\tTRUE\t0\tVISITOR_INFO1_LIVE\tx\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 2, "", "")

    monkeypatch.setattr("fetch_anything.youtube.ytdlp.subprocess.run", fake_run)
    monkeypatch.setattr("fetch_anything.youtube.ytdlp.settings.youtube_ytdlp_cookies_browser", "chrome")
    path = export_youtube_cookies_sync(out_path=out)
    assert path == out


def test_export_youtube_cookies_sync_requires_youtube_domain(monkeypatch, tmp_path: Path):
    out = tmp_path / "cookies.txt"

    def fake_run(cmd, **kwargs):
        out.write_text(".google.com\tTRUE\t/\tTRUE\t0\tSID\tx\n", encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 2, "", "")

    monkeypatch.setattr("fetch_anything.youtube.ytdlp.subprocess.run", fake_run)
    with pytest.raises(YtdlpError, match="missing .youtube.com"):
        export_youtube_cookies_sync(out_path=out)


def test_fetch_subtitle_text_sync_single_video():
    if not ytdlp_should_try():
        pytest.skip(ytdlp_skip_reason())

    text, hint = fetch_subtitle_text_sync(
        INTEGRATION_VIDEO_ID,
        languages=("zh-Hans", "zh", "en"),
    )
    assert text, f"no subtitle for {INTEGRATION_VIDEO_ID}; check cookies and yt-dlp; hint={hint!r}"
    assert hint is None
    assert len(text) >= MIN_SUBTITLE_CHARS, f"subtitle too short ({len(text)} chars): {text[:80]!r}"
