"""统一抓取入口：按来源分发。"""

from __future__ import annotations

import asyncio

from fetch_anything.registry import SourceSpec, detect_source, get_source
from fetch_anything.types import FetchOptions, FetchResult
from fetch_anything.youtube.fetch import YouTubeFetchOptions, fetch_youtube


class FetchError(Exception):
    """抓取失败。"""


class SourceNotImplementedError(FetchError):
    """来源尚未实现。"""


def _youtube_options(opts: FetchOptions) -> YouTubeFetchOptions:
    return YouTubeFetchOptions(
        fetch_description=opts.fetch_description,
        fetch_subtitles=opts.fetch_subtitles,
        download_video=opts.download_media,
        subtitle_languages=opts.subtitle_languages,
        output_dir=opts.output_dir,
        ensure_cookies=opts.ensure_cookies,
        video_format=opts.video_format,
    )


def _from_youtube(result) -> FetchResult:
    media_paths = [result.video_path] if result.video_path else []
    return FetchResult(
        source="youtube",
        url=result.url,
        title=result.title,
        description=result.description,
        content=result.to_content(),
        channel=result.channel,
        upload_date=result.upload_date,
        duration_sec=result.duration_sec,
        transcript=result.transcript,
        transcript_source=result.transcript_source,
        transcript_language=result.transcript_language,
        media_paths=media_paths,
        subtitle_paths=result.subtitle_paths,
        output_dir=result.output_dir,
        cookies_message=result.cookies_message,
        cookies_user_action=result.cookies_user_action,
        extra={"video_id": result.video_id},
    )


async def fetch(
    target: str,
    options: FetchOptions | None = None,
    *,
    source: str | None = None,
) -> FetchResult:
    opts = options or FetchOptions()
    spec = get_source(source) if source else detect_source(target)
    if spec is None:
        raise FetchError(f"cannot detect source for: {target!r}")

    if spec.status == "planned":
        raise SourceNotImplementedError(
            f"source {spec.name!r} is {spec.status}; supported now: youtube"
        )

    if spec.name == "youtube":
        result = await fetch_youtube(target, _youtube_options(opts))
        return _from_youtube(result)

    raise SourceNotImplementedError(f"source {spec.name!r} handler not wired yet")


def fetch_sync(
    target: str,
    options: FetchOptions | None = None,
    *,
    source: str | None = None,
) -> FetchResult:
    return asyncio.run(fetch(target, options, source=source))


def detect(target: str) -> SourceSpec | None:
    return detect_source(target)
