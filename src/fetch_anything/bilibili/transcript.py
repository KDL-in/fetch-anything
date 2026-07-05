"""Bilibili 字幕抓取：yt-dlp。"""

from __future__ import annotations

import asyncio
import logging
import re
from dataclasses import dataclass

from fetch_anything.bilibili.ytdlp import (
    bilibili_cookies_user_action,
    default_subtitle_languages,
    fetch_subtitle_text_sync,
    ytdlp_should_try,
)

logger = logging.getLogger(__name__)

_DESC_HEADER = "【视频简介】"
_TRANSCRIPT_HEADER = "【视频字幕】"
_MIN_TRANSCRIPT_LEN = 40


def _text_usable(text: str | None) -> bool:
    return bool(text and len(text.strip()) >= _MIN_TRANSCRIPT_LEN)


@dataclass
class BilibiliVideoContext:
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
    bvid: str,
    *,
    languages: tuple[str, ...] | None = None,
) -> tuple[str, str, str | None]:
    """返回 (transcript, source, cookies_user_action)。"""
    cookies_user_action: str | None = None
    if ytdlp_should_try():
        try:
            text, hint = await asyncio.to_thread(fetch_subtitle_text_sync, bvid, languages=languages)
            if hint:
                cookies_user_action = hint
            if _text_usable(text):
                return text.strip(), "ytdlp", None
        except Exception as e:
            logger.debug("bilibili yt-dlp subtitle %s: %s", bvid, e)

    if cookies_user_action:
        return "", "none", cookies_user_action
    if ytdlp_should_try():
        return "", "none", bilibili_cookies_user_action(reason="subtitles_failed")
    return "", "none", None
