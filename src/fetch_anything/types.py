"""统一抓取结果。"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FetchOptions:
    fetch_description: bool = True
    fetch_subtitles: bool = True
    download_media: bool = False
    subtitle_languages: tuple[str, ...] | None = None
    output_dir: Path | None = None
    ensure_cookies: bool = True
    video_format: str = "best[height<=480]/best"


@dataclass
class FetchResult:
    source: str
    url: str
    title: str = ""
    description: str = ""
    content: str = ""
    channel: str = ""
    upload_date: str = ""
    duration_sec: int | None = None
    transcript: str = ""
    transcript_source: str = "none"
    transcript_language: str = ""
    media_paths: list[Path] = field(default_factory=list)
    subtitle_paths: list[Path] = field(default_factory=list)
    output_dir: Path | None = None
    cookies_message: str = ""
    cookies_user_action: str = ""
    extra: dict[str, Any] = field(default_factory=dict)

    def to_content(self) -> str:
        if self.content:
            return self.content
        parts: list[str] = []
        desc = self.description.strip()
        trans = self.transcript.strip()
        if desc:
            parts.append(f"【简介】\n{desc}")
        if trans and trans != desc:
            parts.append(f"【正文】\n{trans}")
        elif trans and not desc:
            parts.append(f"【正文】\n{trans}")
        return "\n\n".join(parts)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "url": self.url,
            "title": self.title,
            "description": self.description,
            "content": self.to_content(),
            "channel": self.channel,
            "upload_date": self.upload_date,
            "duration_sec": self.duration_sec,
            "transcript": self.transcript,
            "transcript_source": self.transcript_source,
            "transcript_language": self.transcript_language,
            "media_paths": [str(p) for p in self.media_paths],
            "subtitle_paths": [str(p) for p in self.subtitle_paths],
            "output_dir": str(self.output_dir) if self.output_dir else None,
            "cookies_message": self.cookies_message,
            "cookies_user_action": self.cookies_user_action,
            "extra": self.extra,
        }
