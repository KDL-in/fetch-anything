"""来源注册与 URL 识别。"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable

_YOUTUBE_PATTERNS = (
    re.compile(r"(?:https?://)?(?:www\.)?youtube\.com/watch", re.I),
    re.compile(r"(?:https?://)?(?:www\.)?youtu\.be/", re.I),
    re.compile(r"(?:https?://)?(?:www\.)?youtube\.com/shorts/", re.I),
    re.compile(r"^[\w-]{11}$"),
)

_BILIBILI_PATTERNS = (
    re.compile(r"(?:https?://)?(?:www\.)?bilibili\.com/video/", re.I),
    re.compile(r"(?:https?://)?b23\.tv/", re.I),
    re.compile(r"^BV[\w]+$", re.I),
    re.compile(r"^av\d+$", re.I),
)

_X_PATTERNS = (
    re.compile(r"(?:https?://)?(?:www\.)?(?:twitter|x)\.com/\w+/status/\d+", re.I),
    re.compile(r"(?:https?://)?(?:www\.)?(?:twitter|x)\.com/\w+$", re.I),
)


@dataclass(frozen=True)
class SourceSpec:
    name: str
    label: str
    status: str  # stable | beta | planned
    patterns: tuple[re.Pattern[str], ...]
    description: str


SOURCES: tuple[SourceSpec, ...] = (
    SourceSpec(
        name="youtube",
        label="YouTube",
        status="stable",
        patterns=_YOUTUBE_PATTERNS,
        description="视频简介、字幕，可选下载视频文件",
    ),
    SourceSpec(
        name="bilibili",
        label="Bilibili",
        status="stable",
        patterns=_BILIBILI_PATTERNS,
        description="B 站视频简介、AI/CC 字幕，可选下载视频文件",
    ),
    SourceSpec(
        name="x",
        label="X / Twitter",
        status="planned",
        patterns=_X_PATTERNS,
        description="推文正文、线程、媒体（计划中）",
    ),
    SourceSpec(
        name="url",
        label="Generic URL",
        status="planned",
        patterns=(re.compile(r"^https?://", re.I),),
        description="通用网页正文提取（计划中）",
    ),
)

_SOURCE_BY_NAME = {s.name: s for s in SOURCES}


def list_sources(*, include_planned: bool = True) -> list[SourceSpec]:
    if include_planned:
        return list(SOURCES)
    return [s for s in SOURCES if s.status == "stable"]


def get_source(name: str) -> SourceSpec | None:
    return _SOURCE_BY_NAME.get(name)


def detect_source(url_or_id: str) -> SourceSpec | None:
    value = (url_or_id or "").strip()
    if not value:
        return None

    # 专用来源优先于通用 url
    for spec in SOURCES:
        if spec.name == "url":
            continue
        if any(p.search(value) for p in spec.patterns):
            return spec

    url_spec = _SOURCE_BY_NAME.get("url")
    if url_spec and any(p.search(value) for p in url_spec.patterns):
        return url_spec
    return None


def format_source_table() -> str:
    lines = ["source     status    description", "--------   -------   -----------"]
    for s in SOURCES:
        lines.append(f"{s.name:<10} {s.status:<9} {s.description}")
    return "\n".join(lines)
