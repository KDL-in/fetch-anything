"""YouTube 字幕抓取：环境可用时优先 yt-dlp，其次 transcript API，最后 watch 页。"""

import asyncio
import json
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from fetch_anything.youtube.ytdlp import (
    default_subtitle_languages,
    fetch_subtitle_text_sync,
    ytdlp_should_try,
)

logger = logging.getLogger(__name__)

_DESC_HEADER = "【视频简介】"
_TRANSCRIPT_HEADER = "【视频字幕】"
_MIN_TRANSCRIPT_LEN = 40

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _pick_track(
    tracks: list[dict[str, Any]],
    preferred_langs: tuple[str, ...] | None = None,
) -> dict[str, Any] | None:
    if not tracks:
        return None

    langs = preferred_langs if preferred_langs is not None else default_subtitle_languages()
    if langs:
        def score(t: dict[str, Any]) -> int:
            code = (t.get("languageCode") or "").lower()
            for i, pref in enumerate(langs):
                p = pref.lower()
                if code == p or code.startswith(p.split("-")[0]):
                    return i
            return 100

        return min(tracks, key=score)

    manual = [t for t in tracks if (t.get("kind") or "").lower() != "asr"]
    return (manual or tracks)[0]


def _segments_to_text(data: dict[str, Any]) -> str:
    parts: list[str] = []
    for ev in data.get("events") or []:
        if ev.get("segs"):
            for seg in ev["segs"]:
                t = seg.get("utf8") or ""
                if t and t != "\n":
                    parts.append(t.strip())
        elif ev.get("t") is not None and "utf8" in ev:
            parts.append(str(ev["utf8"]).strip())
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _parse_caption_tracks(html: str) -> list[dict[str, Any]]:
    patterns = [
        r'"captionTracks":\s*(\[.*?\])\s*,\s*"videoDetails"',
        r'"captionTracks":\s*(\[.*?\])\s*,\s*"storyboards"',
        r'"captions":\{"playerCaptionsTracklistRenderer":\{"captionTracks":(\[.*?\])',
    ]
    for pat in patterns:
        m = re.search(pat, html)
        if not m:
            continue
        try:
            tracks = json.loads(m.group(1))
            if isinstance(tracks, list) and tracks:
                return tracks
        except json.JSONDecodeError:
            continue
    return []


async def _fetch_via_watch_page(
    client: httpx.AsyncClient,
    video_id: str,
    languages: tuple[str, ...] | None = None,
) -> str | None:
    url = f"https://www.youtube.com/watch?v={video_id}"
    try:
        r = await client.get(url, headers={"User-Agent": UA, "Accept-Language": "zh-CN,zh,en"}, follow_redirects=True)
        r.raise_for_status()
    except httpx.HTTPError as e:
        logger.debug("YouTube watch page %s: %s", video_id, e)
        return None

    tracks = _parse_caption_tracks(r.text)
    track = _pick_track(tracks, preferred_langs=languages)
    if not track:
        return None

    base = track.get("baseUrl") or track.get("base_url")
    if not base:
        return None

    sep = "&" if "?" in base else "?"
    cap_url = f"{base}{sep}fmt=json3"
    try:
        cr = await client.get(cap_url, headers={"User-Agent": UA})
        cr.raise_for_status()
        return _segments_to_text(cr.json())
    except (httpx.HTTPError, json.JSONDecodeError, ValueError) as e:
        logger.debug("YouTube caption json %s: %s", video_id, e)
        return None


def _fetch_via_transcript_api(
    video_id: str,
    languages: tuple[str, ...] | None = None,
) -> str | None:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
        from youtube_transcript_api._errors import (
            NoTranscriptFound,
            TranscriptsDisabled,
            VideoUnavailable,
        )
    except ImportError:
        return None

    langs = list(languages) if languages else list(default_subtitle_languages())
    if not langs:
        return None
    try:
        api = YouTubeTranscriptApi()
        snippets = api.fetch(video_id, languages=langs)
        parts: list[str] = []
        for s in snippets:
            text = getattr(s, "text", None) or (s.get("text") if isinstance(s, dict) else None)
            if text:
                parts.append(str(text).strip())
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        return text or None
    except (NoTranscriptFound, TranscriptsDisabled, VideoUnavailable) as e:
        logger.debug("No transcript API for %s: %s", video_id, e)
        return None
    except Exception as e:
        logger.debug("Transcript API failed %s: %s", video_id, e)
        return None


def _text_usable(text: str | None) -> bool:
    return bool(text and len(text.strip()) >= _MIN_TRANSCRIPT_LEN)


@dataclass
class YouTubeVideoContext:
    description: str = ""
    transcript: str = ""
    transcript_source: str = "none"

    @property
    def has_transcript(self) -> bool:
        return len(self.transcript.strip()) >= _MIN_TRANSCRIPT_LEN

    def to_content(self) -> str:
        parts: list[str] = []
        desc = self.description.strip()
        trans = self.transcript.strip()
        if desc:
            parts.append(f"{_DESC_HEADER}\n{desc}")
        if trans and trans != desc:
            parts.append(f"{_TRANSCRIPT_HEADER}\n{trans}")
        elif trans and not desc:
            parts.append(f"{_TRANSCRIPT_HEADER}\n{trans}")
        return "\n\n".join(parts)


async def fetch_transcript_text(
    video_id: str,
    client: httpx.AsyncClient | None = None,
    *,
    languages: tuple[str, ...] | None = None,
) -> tuple[str, str, str | None]:
    cookies_user_action: str | None = None
    if ytdlp_should_try():
        try:
            text, hint = await asyncio.to_thread(fetch_subtitle_text_sync, video_id, languages=languages)
            if hint:
                cookies_user_action = hint
            if _text_usable(text):
                return text.strip(), "ytdlp", None
        except Exception as e:
            logger.debug("yt-dlp thread %s: %s", video_id, e)

    text: str | None = None
    try:
        text = await asyncio.to_thread(_fetch_via_transcript_api, video_id, languages)
    except Exception as e:
        logger.debug("transcript thread %s: %s", video_id, e)
    if _text_usable(text):
        return text.strip(), "api", None

    own_client = client is None
    if own_client:
        client = httpx.AsyncClient(timeout=30.0)
    try:
        http_text = await _fetch_via_watch_page(client, video_id, languages)
    finally:
        if own_client and client is not None:
            await client.aclose()

    if _text_usable(http_text):
        return http_text.strip(), "watch", None

    if cookies_user_action:
        return "", "none", cookies_user_action
    if ytdlp_should_try():
        from fetch_anything.youtube.ytdlp import (
            _pot_provider_installed,
            youtube_cookies_user_action,
            youtube_pot_user_action,
        )

        # 有简介无字幕时优先怀疑 PO token，而不是 cookies
        if not _pot_provider_installed():
            return "", "none", youtube_pot_user_action()
        return "", "none", youtube_cookies_user_action(reason="subtitles_failed")
    return "", "none", None


async def fetch_youtube_video_context(
    video_id: str,
    *,
    description: str = "",
    client: httpx.AsyncClient | None = None,
) -> YouTubeVideoContext:
    transcript, source, _cookies_hint = await fetch_transcript_text(video_id, client)
    desc = (description or "").strip()
    return YouTubeVideoContext(description=desc, transcript=transcript, transcript_source=source)
