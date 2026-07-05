"""CLI output path helpers."""

from __future__ import annotations

import re
from pathlib import Path

from fetch_anything.types import FetchResult

_SLUG_RE = re.compile(r"[^\w.-]+", re.UNICODE)


def _default_stem(result: FetchResult) -> str:
    for key in ("video_id", "bvid"):
        value = result.extra.get(key)
        if value:
            return str(value)
    title = (result.title or "").strip()
    if title:
        slug = _SLUG_RE.sub("-", title).strip("-").lower()
        return slug[:80] or "fetch-result"
    return "fetch-result"


def _default_filename(result: FetchResult, *, as_json: bool, as_content: bool) -> str:
    stem = _default_stem(result)
    if as_json:
        return f"{stem}.json"
    if as_content:
        return f"{stem}.content.txt"
    return f"{stem}.txt"


def resolve_output_path(
    output: str | None,
    result: FetchResult,
    *,
    as_json: bool,
    as_content: bool,
) -> Path:
    """Resolve -o PATH. Empty output means cwd + auto filename."""
    if output is None:
        raise ValueError("output path is required")

    filename = _default_filename(result, as_json=as_json, as_content=as_content)

    if output in {"", "."}:
        return Path.cwd() / filename

    path = Path(output)
    if path.exists() and path.is_dir():
        return path / filename
    if output.endswith(("/", "\\")):
        path.mkdir(parents=True, exist_ok=True)
        return path / filename
    if path.suffix:
        return path
    return path / filename


def format_result_text(result: FetchResult, *, as_json: bool, as_content: bool) -> str:
    if as_json:
        import json

        return json.dumps(result.to_dict(), ensure_ascii=False, indent=2)
    if as_content:
        return result.to_content()
    lines = [
        f"source: {result.source}",
        f"title: {result.title}",
    ]
    if result.channel:
        lines.append(f"channel: {result.channel}")
    if result.transcript_source and result.transcript_source != "none":
        lines.append(f"transcript_source: {result.transcript_source}")
    for media in result.media_paths:
        lines.append(f"media: {media}")
    for sub in result.subtitle_paths:
        lines.append(f"subtitle: {sub}")
    if result.description:
        lines.append("")
        lines.append(result.description)
    if result.transcript:
        lines.append("")
        lines.append(result.transcript)
    return "\n".join(lines)
