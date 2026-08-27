"""YouTube 抓取编排：默认拉取简介与字幕，可选下载视频。"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from pathlib import Path

import httpx

from fetch_anything.youtube.transcript import YouTubeVideoContext, fetch_transcript_text
from fetch_anything.youtube.ytdlp import (
    YtdlpDownloadOptions,
    YtdlpDownloadResult,
    YtdlpError,
    YtdlpMetadata,
    default_download_dir,
    ensure_youtube_cookies_async,
    ensure_youtube_pot_provider_async,
    extract_video_id,
    fetch_metadata,
    pick_subtitle_file,
    read_subtitle_plain_text,
    resolve_subtitle_languages,
    watch_url,
    ytdlp_should_try,
    download_sync_with_retry,
)


@dataclass
class YouTubeFetchOptions:
    fetch_description: bool = True
    fetch_subtitles: bool = True
    download_video: bool = False
    subtitle_languages: tuple[str, ...] | None = None
    output_dir: Path | None = None
    ensure_cookies: bool = True
    video_format: str = "best[height<=480]/best"


@dataclass
class YouTubeFetchResult:
    video_id: str
    url: str
    title: str = ""
    description: str = ""
    channel: str = ""
    upload_date: str = ""
    duration_sec: int | None = None
    transcript: str = ""
    transcript_source: str = "none"
    transcript_language: str = ""
    video_path: Path | None = None
    subtitle_paths: list[Path] = field(default_factory=list)
    output_dir: Path | None = None
    cookies_message: str = ""
    cookies_user_action: str = ""

    @property
    def has_transcript(self) -> bool:
        return len(self.transcript.strip()) >= 40

    def to_context(self) -> YouTubeVideoContext:
        return YouTubeVideoContext(
            description=self.description,
            transcript=self.transcript,
            transcript_source=self.transcript_source,
        )

    def to_content(self) -> str:
        return self.to_context().to_content()

    def to_dict(self) -> dict:
        return {
            "video_id": self.video_id,
            "url": self.url,
            "title": self.title,
            "description": self.description,
            "channel": self.channel,
            "upload_date": self.upload_date,
            "duration_sec": self.duration_sec,
            "transcript": self.transcript,
            "transcript_source": self.transcript_source,
            "transcript_language": self.transcript_language,
            "video_path": str(self.video_path) if self.video_path else None,
            "subtitle_paths": [str(p) for p in self.subtitle_paths],
            "output_dir": str(self.output_dir) if self.output_dir else None,
            "cookies_message": self.cookies_message,
            "cookies_user_action": self.cookies_user_action,
        }


def _apply_metadata(result: YouTubeFetchResult, metadata: YtdlpMetadata) -> None:
    result.title = metadata.title
    result.description = metadata.description
    result.channel = metadata.channel
    result.upload_date = metadata.upload_date
    result.duration_sec = metadata.duration_sec


def _apply_download(
    result: YouTubeFetchResult,
    download_result: YtdlpDownloadResult,
    *,
    subtitle_languages: tuple[str, ...],
) -> None:
    result.output_dir = download_result.output_dir
    result.video_path = download_result.video_path
    result.subtitle_paths = download_result.subtitle_paths
    sub_path = pick_subtitle_file(download_result.output_dir, download_result.video_id, subtitle_languages)
    if sub_path and not result.transcript:
        result.transcript = read_subtitle_plain_text(sub_path)
        if result.transcript:
            result.transcript_source = "ytdlp"


async def fetch_youtube(
    url_or_id: str,
    options: YouTubeFetchOptions | None = None,
) -> YouTubeFetchResult:
    opts = options or YouTubeFetchOptions()
    video_id = extract_video_id(url_or_id)
    result = YouTubeFetchResult(video_id=video_id, url=watch_url(video_id))

    if opts.ensure_cookies and (opts.fetch_subtitles or opts.download_video):
        cookie_result = await ensure_youtube_cookies_async()
        result.cookies_message = cookie_result.message
        if not cookie_result.ok and cookie_result.user_action:
            raise YtdlpError(f"{cookie_result.message}. {cookie_result.user_action}")

    if opts.fetch_subtitles:
        pot_result = await ensure_youtube_pot_provider_async()
        if pot_result.message:
            result.cookies_message = (
                f"{result.cookies_message}; {pot_result.message}".strip("; ")
                if result.cookies_message
                else pot_result.message
            )

    need_download = opts.download_video or (
        opts.fetch_subtitles and opts.output_dir is not None
    )

    metadata: YtdlpMetadata | None = None
    subtitle_langs: tuple[str, ...] = ()

    async with httpx.AsyncClient(timeout=30.0) as client:
        if opts.fetch_description or (opts.fetch_subtitles and ytdlp_should_try()):
            try:
                metadata = await fetch_metadata(video_id)
                if opts.fetch_description:
                    _apply_metadata(result, metadata)
            except YtdlpError:
                if opts.fetch_description:
                    raise

        subtitle_langs = resolve_subtitle_languages(metadata, opts.subtitle_languages)
        if subtitle_langs:
            result.transcript_language = subtitle_langs[0]
        elif metadata and metadata.language:
            result.transcript_language = metadata.language

        if opts.fetch_subtitles and not need_download:
            transcript, source, cookies_action = await fetch_transcript_text(
                video_id,
                client,
                languages=subtitle_langs or None,
            )
            if not transcript:
                # 先自愈 PO token，再刷 cookies（多数「有简介无字幕」是 PO token）
                pot_repair = await ensure_youtube_pot_provider_async(force_reinstall=False)
                if pot_repair.message:
                    result.cookies_message = (
                        f"{result.cookies_message}; {pot_repair.message}".strip("; ")
                        if result.cookies_message
                        else pot_repair.message
                    )
                transcript, source, cookies_action = await fetch_transcript_text(
                    video_id,
                    client,
                    languages=subtitle_langs or None,
                )
            if not transcript and cookies_action and opts.ensure_cookies and "PO token" not in (cookies_action or ""):
                recovery = await ensure_youtube_cookies_async(force_refresh=True)
                if recovery.message:
                    result.cookies_message = (
                        f"{result.cookies_message}; {recovery.message}".strip("; ")
                        if result.cookies_message
                        else recovery.message
                    )
                transcript, source, cookies_action = await fetch_transcript_text(
                    video_id,
                    client,
                    languages=subtitle_langs or None,
                )
            if transcript:
                result.transcript = transcript
                result.transcript_source = source
                cookies_action = None
            if cookies_action:
                result.cookies_user_action = cookies_action

        if need_download:
            download_opts = YtdlpDownloadOptions(
                download_video=opts.download_video,
                download_subtitles=opts.fetch_subtitles,
                subtitle_languages=subtitle_langs or None,
                video_format=opts.video_format,
                output_dir=opts.output_dir or default_download_dir(),
            )
            download_result = await asyncio.to_thread(download_sync_with_retry, video_id, download_opts)
            _apply_download(result, download_result, subtitle_languages=subtitle_langs)
            if not result.transcript and result.subtitle_paths:
                sub_path = pick_subtitle_file(
                    download_result.output_dir,
                    download_result.video_id,
                    subtitle_langs,
                )
                if sub_path:
                    result.transcript = read_subtitle_plain_text(sub_path)
                    result.transcript_source = "ytdlp"

    return result


def fetch_youtube_sync(url_or_id: str, options: YouTubeFetchOptions | None = None) -> YouTubeFetchResult:
    return asyncio.run(fetch_youtube(url_or_id, options))
