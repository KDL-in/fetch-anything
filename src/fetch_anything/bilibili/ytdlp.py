"""yt-dlp 封装：Bilibili 视频元数据、字幕与下载。"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fetch_anything.config import PROJECT_ROOT, settings

logger = logging.getLogger(__name__)

_BVID_RE = re.compile(r"(?:/video/)?(BV[\w]+)", re.I)
_AVID_RE = re.compile(r"(?:/video/)?(av(\d+))", re.I)
_COOKIE_CACHE_NAME = "fetch-anything-bilibili-cookies.txt"

# 复用 YouTube 模块中的纯字幕工具（无 YouTube 专属逻辑）
from fetch_anything.youtube.ytdlp import (  # noqa: E402
    pick_subtitle_file,
    read_subtitle_plain_text,
    subtitle_to_plain_text,
)


class YtdlpError(Exception):
    """yt-dlp 执行失败。"""


class YtdlpAuthError(YtdlpError):
    """Bilibili cookies 失效或需要重新登录。"""

    def __init__(self, message: str, *, user_action: str | None = None):
        super().__init__(message)
        self.user_action = user_action or bilibili_cookies_user_action()


@dataclass
class YtdlpDownloadOptions:
    download_video: bool = False
    download_subtitles: bool = True
    subtitle_languages: tuple[str, ...] | None = None
    subtitle_format: str = "srt"
    video_format: str = "bestvideo[height<=1080]+bestaudio/best[height<=1080]"
    merge_output_format: str = "mp4"
    output_dir: Path | None = None
    timeout_sec: float | None = None


@dataclass
class YtdlpDownloadResult:
    bvid: str
    url: str
    output_dir: Path
    video_path: Path | None = None
    subtitle_paths: list[Path] = field(default_factory=list)
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        if self.video_path:
            return True
        return bool(self.subtitle_paths)


@dataclass
class YtdlpMetadata:
    bvid: str
    url: str
    title: str = ""
    description: str = ""
    channel: str = ""
    upload_date: str = ""
    duration_sec: int | None = None
    view_count: int | None = None
    like_count: int | None = None
    comment_count: int | None = None
    uploader_id: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)
    subtitle_languages: tuple[str, ...] = field(default_factory=tuple)


@dataclass
class CookieEnsureResult:
    ok: bool
    message: str
    user_action: str | None = None


def _cookies_file_explicitly_configured() -> bool:
    return bool((settings.bilibili_ytdlp_cookies_file or "").strip())


def _prefer_browser_cookies() -> bool:
    return _can_retry_with_browser() and not _cookies_file_explicitly_configured()


def _is_docker() -> bool:
    return Path("/.dockerenv").exists()


def _can_retry_with_browser() -> bool:
    return not _is_docker()


def _default_browser() -> str:
    return (settings.bilibili_ytdlp_cookies_browser or "chrome").strip() or "chrome"


def _resolve_cookies_path() -> Path | None:
    raw = (settings.bilibili_ytdlp_cookies_file or "").strip()
    candidates: list[Path] = []
    if raw:
        p = Path(raw)
        candidates.append(p if p.is_absolute() else PROJECT_ROOT / raw)
    elif _is_docker() or not _can_retry_with_browser():
        candidates.append(PROJECT_ROOT / "data" / "bilibili_cookies.txt")
    for path in candidates:
        if path.is_file():
            return path
    return None


def _cookies_file_has_bilibili_domain(path: Path) -> bool:
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#") or not line.strip():
                continue
            domain = line.split("\t", 1)[0].strip().lower()
            if domain in {".bilibili.com", "bilibili.com"}:
                return True
    except OSError:
        return False
    return False


def _stderr_indicates_bilibili_auth_failure(stderr: str) -> bool:
    text = (stderr or "").lower()
    markers = (
        "http error 412",
        "precondition failed",
        "cookies are no longer valid",
        "login required",
        "sign in",
        "http error 403",
        "only available when logged in",
    )
    return any(m in text for m in markers)


def _cookies_export_path() -> Path:
    raw = (settings.bilibili_ytdlp_cookies_file or "").strip()
    if raw:
        p = Path(raw)
        if p.is_absolute():
            if str(p).startswith("/data/"):
                return PROJECT_ROOT / "data" / p.name
            return p
        return PROJECT_ROOT / raw
    return PROJECT_ROOT / "data" / "bilibili_cookies.txt"


def bilibili_cookies_user_action(*, reason: str = "expired") -> str:
    browser = _default_browser()

    if _is_docker():
        return (
            "Agent：在项目根目录自动运行 `./scripts/export_bilibili_cookies.sh` 后重试 fetch。"
            "若仍失败，请提示用户在宿主机 Chrome 登录 https://www.bilibili.com 并刷新登录态，"
            "然后由 Agent 再次运行 fetch。"
        )

    if reason == "subtitles_failed":
        lead = "已自动尝试 Chrome cookies，但 B 站字幕仍未获取。"
    else:
        lead = "B 站 cookies 自动刷新后仍无效。"

    return (
        f"{lead}\n"
        f"请重新打开 {browser}，访问 https://www.bilibili.com 并确认已登录"
        "（大会员/已购课程需同一账号），然后重新运行抓取。\n"
        f"Agent：可先直接再次运行 fetch（会自动使用 {browser} cookies）；"
        "若仍失败，按上述步骤请用户刷新 B 站登录后再 fetch。"
    )


def ytdlp_skip_reason() -> str:
    if not getattr(settings, "bilibili_ytdlp_enabled", True):
        return "BILIBILI_YTDLP_ENABLED=false"

    if _prefer_browser_cookies():
        return ""

    browser = (settings.bilibili_ytdlp_cookies_browser or "").strip()
    if browser and not _is_docker():
        return ""

    cookies_path = _resolve_cookies_path()
    if cookies_path is not None:
        if not _cookies_file_has_bilibili_domain(cookies_path):
            return (
                f"cookies file missing .bilibili.com entries: {cookies_path} "
                "(re-run scripts/export_bilibili_cookies.sh after visiting bilibili.com in Chrome)"
            )
        return ""

    if browser and _is_docker():
        return "browser cookies unavailable in Docker; set BILIBILI_YTDLP_COOKIES_FILE"

    raw = (settings.bilibili_ytdlp_cookies_file or "").strip()
    if raw:
        p = Path(raw)
        path = p if p.is_absolute() else PROJECT_ROOT / raw
        return f"cookies file missing: {path}"

    if _can_retry_with_browser():
        return ""

    return "no cookies configured (set BILIBILI_YTDLP_COOKIES_FILE or BILIBILI_YTDLP_COOKIES_BROWSER)"


def ytdlp_should_try() -> bool:
    return ytdlp_skip_reason() == ""


def ytdlp_availability_note() -> str:
    if ytdlp_should_try():
        if _prefer_browser_cookies():
            return f"yt-dlp bilibili: enabled (browser {_default_browser()}, auto)"
        cookies_file = (settings.bilibili_ytdlp_cookies_file or "").strip()
        browser = (settings.bilibili_ytdlp_cookies_browser or "").strip()
        if cookies_file:
            return f"yt-dlp bilibili: enabled (cookies file {cookies_file})"
        if browser:
            return f"yt-dlp bilibili: enabled (browser {browser})"
        return "yt-dlp bilibili: enabled"
    return f"yt-dlp bilibili: disabled — {ytdlp_skip_reason()}"


def configured_subtitle_languages() -> tuple[str, ...] | None:
    raw = getattr(settings, "bilibili_subtitle_languages", "") or ""
    parts = tuple(p.strip() for p in str(raw).split(",") if p.strip())
    return parts or None


def default_subtitle_languages() -> tuple[str, ...]:
    return configured_subtitle_languages() or ("ai-zh", "zh-Hans", "zh")


def default_download_dir() -> Path:
    raw = (getattr(settings, "bilibili_ytdlp_download_dir", "") or "").strip()
    if raw:
        path = Path(raw)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return PROJECT_ROOT / "data" / "ytdlp-downloads"


def extract_bvid(url_or_id: str) -> str:
    value = (url_or_id or "").strip()
    if not value:
        raise YtdlpError("empty bvid or url")
    if re.fullmatch(r"BV[\w]+", value, re.I):
        return value
    if re.fullmatch(r"av\d+", value, re.I):
        return value
    match = _BVID_RE.search(value)
    if match:
        return match.group(1)
    match = _AVID_RE.search(value)
    if match:
        return match.group(1)
    raise YtdlpError(f"cannot parse bvid from: {url_or_id!r}")


def video_url(bvid: str) -> str:
    bvid = extract_bvid(bvid)
    if bvid.lower().startswith("av"):
        return f"https://www.bilibili.com/video/{bvid}"
    return f"https://www.bilibili.com/video/{bvid}"


def infer_bilibili_subtitle_languages(payload: dict[str, Any]) -> tuple[str, ...]:
    manual: dict[str, Any] = payload.get("subtitles") or {}
    auto: dict[str, Any] = payload.get("automatic_captions") or {}
    ordered: list[str] = []
    seen: set[str] = set()

    def add(code: str) -> None:
        value = code.strip()
        if value and value not in seen:
            seen.add(value)
            ordered.append(value)

    for pref in default_subtitle_languages():
        if pref in manual or pref in auto:
            add(pref)
    for key in manual:
        add(key)
    for key in auto:
        if key.startswith("ai-"):
            add(key)
    return tuple(ordered)


def resolve_subtitle_languages(
    metadata: YtdlpMetadata | None = None,
    override: tuple[str, ...] | None = None,
) -> tuple[str, ...]:
    if override:
        return override
    configured = configured_subtitle_languages()
    if configured:
        return configured
    if metadata and metadata.subtitle_languages:
        return metadata.subtitle_languages
    return default_subtitle_languages()


def _default_timeout() -> float:
    return float(getattr(settings, "bilibili_ytdlp_timeout_sec", 90.0) or 90.0)


def _active_auth_mode(*, prefer_browser: bool = False) -> str:
    if prefer_browser or _prefer_browser_cookies():
        return "browser"
    browser = (settings.bilibili_ytdlp_cookies_browser or "").strip()
    if browser and not _is_docker():
        return "browser"
    if _writable_cookies_path():
        return "file"
    if _can_retry_with_browser():
        return "browser"
    return "none"


def _writable_cookies_path() -> str | None:
    source = _resolve_cookies_path()
    if source is None:
        return None
    cache = Path(tempfile.gettempdir()) / _COOKIE_CACHE_NAME
    try:
        shutil.copy2(source, cache)
    except OSError as e:
        logger.warning("bilibili cookies copy failed: %s", e)
        return str(source)
    return str(cache)


def _append_auth_args(cmd: list[str], *, auth_mode: str = "auto") -> None:
    browser = _default_browser()
    cookies_path = _writable_cookies_path()

    if auth_mode == "browser":
        if _is_docker():
            raise YtdlpAuthError("browser cookies unavailable in Docker")
        cmd.extend(["--cookies-from-browser", browser])
    elif auth_mode == "file":
        if cookies_path:
            cmd.extend(["--cookies", cookies_path])
        else:
            raise YtdlpAuthError("no cookies file configured")
    else:
        configured_browser = (settings.bilibili_ytdlp_cookies_browser or "").strip()
        if configured_browser and not _is_docker():
            cmd.extend(["--cookies-from-browser", configured_browser])
        elif _prefer_browser_cookies():
            cmd.extend(["--cookies-from-browser", browser])
        elif cookies_path:
            cmd.extend(["--cookies", cookies_path])
        elif not _is_docker():
            cmd.extend(["--cookies-from-browser", browser])


def _raise_if_auth_failure(combined: str, bvid: str) -> None:
    if _stderr_indicates_bilibili_auth_failure(combined):
        raise YtdlpAuthError(
            f"yt-dlp auth blocked for {bvid}",
            user_action=bilibili_cookies_user_action(),
        )


def export_bilibili_cookies_sync(
    *,
    browser: str | None = None,
    out_path: Path | None = None,
) -> Path:
    browser_name = (browser or settings.bilibili_ytdlp_cookies_browser or "chrome").strip()
    if not browser_name:
        raise YtdlpError("no browser configured for cookie export")

    out = out_path or _cookies_export_path()
    out.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--cookies-from-browser",
        browser_name,
        "--cookies",
        str(out),
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise YtdlpError(f"cookie export failed: {e}") from e

    if not out.is_file():
        detail = (proc.stderr or proc.stdout or "no output").strip()[:200]
        raise YtdlpError(f"cookie file not created: {detail}")

    if not _cookies_file_has_bilibili_domain(out):
        raise YtdlpError(
            "exported cookies missing .bilibili.com entries; open bilibili.com in Chrome first"
        )

    return out


def ensure_bilibili_cookies(*, force_refresh: bool = False) -> CookieEnsureResult:
    if not getattr(settings, "bilibili_ytdlp_enabled", True):
        return CookieEnsureResult(ok=True, message="bilibili yt-dlp disabled, skip cookies")

    if _prefer_browser_cookies():
        browser = _default_browser()
        if force_refresh:
            try:
                path = export_bilibili_cookies_sync()
                return CookieEnsureResult(
                    ok=True,
                    message=f"已刷新 {browser} B 站 cookies 缓存 → {path}（抓取仍优先用浏览器直连）",
                )
            except YtdlpError as e:
                logger.warning("bilibili browser cookie cache refresh failed: %s", e)
        return CookieEnsureResult(ok=True, message=f"yt-dlp bilibili: enabled (browser {browser}, auto)")

    auto_export = getattr(settings, "bilibili_auto_export_cookies", True)
    cookies_ready = ytdlp_should_try()

    if cookies_ready and not force_refresh and not auto_export:
        return CookieEnsureResult(ok=True, message=ytdlp_availability_note())

    if _is_docker():
        if cookies_ready and not force_refresh:
            return CookieEnsureResult(ok=True, message=ytdlp_availability_note())
        return CookieEnsureResult(
            ok=False,
            message="Bilibili cookies 无效或未配置（Docker 内无法访问本机 Chrome）",
            user_action=bilibili_cookies_user_action(),
        )

    if not auto_export:
        if cookies_ready:
            return CookieEnsureResult(ok=True, message=ytdlp_availability_note())
        return CookieEnsureResult(
            ok=False,
            message=ytdlp_skip_reason(),
            user_action=bilibili_cookies_user_action(),
        )

    try:
        path = export_bilibili_cookies_sync()
        browser = settings.bilibili_ytdlp_cookies_browser or "chrome"
        return CookieEnsureResult(ok=True, message=f"已从 {browser} 导出 Bilibili cookies → {path}")
    except YtdlpError as e:
        logger.warning("Bilibili cookie auto-export failed: %s", e)
        if cookies_ready and not force_refresh:
            return CookieEnsureResult(
                ok=True,
                message=f"cookie 导出失败，沿用现有文件: {e}",
            )
        return CookieEnsureResult(
            ok=False,
            message=f"Bilibili cookie 导出失败: {e}",
            user_action=bilibili_cookies_user_action(),
        )


async def ensure_bilibili_cookies_async(*, force_refresh: bool = False) -> CookieEnsureResult:
    return await asyncio.to_thread(ensure_bilibili_cookies, force_refresh=force_refresh)


def build_ytdlp_cmd(
    url: str,
    out_template: str,
    options: YtdlpDownloadOptions,
    *,
    auth_mode: str = "auto",
) -> list[str]:
    if not options.download_video and not options.download_subtitles:
        raise YtdlpError("at least one of download_video or download_subtitles must be true")

    cmd = [sys.executable, "-m", "yt_dlp", "--no-warnings", "-o", out_template]

    if options.download_video:
        cmd.extend(["-f", options.video_format, "--merge-output-format", options.merge_output_format])
    else:
        cmd.extend(["--skip-download", "--ignore-no-formats-error"])

    if options.download_subtitles:
        langs = options.subtitle_languages if options.subtitle_languages is not None else default_subtitle_languages()
        cmd.extend(
            [
                "--write-auto-sub",
                "--write-sub",
                "--sub-langs",
                ",".join(langs),
                "--convert-subs",
                options.subtitle_format,
            ]
        )

    _append_auth_args(cmd, auth_mode=auth_mode)
    cmd.append(url)
    return cmd


def _parse_metadata_payload(bvid: str, payload: dict[str, Any]) -> YtdlpMetadata:
    duration = payload.get("duration")
    tags_raw = payload.get("tags") or []
    tags = tuple(str(t).strip() for t in tags_raw if str(t).strip()) if isinstance(tags_raw, list) else ()
    uploader_id = payload.get("uploader_id")
    return YtdlpMetadata(
        bvid=str(payload.get("id") or bvid).strip(),
        url=video_url(bvid),
        title=str(payload.get("title") or "").strip(),
        description=str(payload.get("description") or "").strip(),
        channel=str(payload.get("uploader") or payload.get("channel") or "").strip(),
        upload_date=str(payload.get("upload_date") or "").strip(),
        duration_sec=int(duration) if duration is not None else None,
        view_count=int(payload["view_count"]) if payload.get("view_count") is not None else None,
        like_count=int(payload["like_count"]) if payload.get("like_count") is not None else None,
        comment_count=int(payload["comment_count"]) if payload.get("comment_count") is not None else None,
        uploader_id=str(uploader_id or "").strip(),
        tags=tags,
        subtitle_languages=infer_bilibili_subtitle_languages(payload),
    )


def _load_json_from_ytdlp_output(stdout: str) -> dict[str, Any]:
    for line in reversed((stdout or "").splitlines()):
        stripped = line.strip()
        if stripped.startswith("{"):
            return json.loads(stripped)
    return json.loads(stdout or "{}")


def fetch_metadata_sync(
    url_or_id: str,
    *,
    timeout_sec: float | None = None,
    auth_mode: str = "auto",
) -> YtdlpMetadata:
    if not getattr(settings, "bilibili_ytdlp_enabled", True):
        raise YtdlpError("yt-dlp is disabled (BILIBILI_YTDLP_ENABLED=false)")

    bvid = extract_bvid(url_or_id)
    url = video_url(bvid)
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-warnings",
        "--skip-download",
        "--ignore-no-formats-error",
        "--dump-single-json",
        url,
    ]
    _append_auth_args(cmd, auth_mode=auth_mode)
    timeout = timeout_sec if timeout_sec is not None else _default_timeout()

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise YtdlpError(f"yt-dlp metadata timeout after {timeout}s for {bvid}") from e
    except OSError as e:
        raise YtdlpError(f"yt-dlp spawn failed: {e}") from e

    combined = f"{proc.stderr or ''}\n{proc.stdout or ''}".strip()
    if proc.returncode != 0:
        if _stderr_indicates_bilibili_auth_failure(combined):
            _raise_if_auth_failure(combined, bvid)
        raise YtdlpError(f"yt-dlp metadata failed for {bvid}: {combined[:500]}")

    _raise_if_auth_failure(combined, bvid)

    try:
        payload = _load_json_from_ytdlp_output(proc.stdout or "")
    except json.JSONDecodeError as e:
        raise YtdlpError(f"yt-dlp metadata parse failed for {bvid}") from e

    return _parse_metadata_payload(bvid, payload)


def fetch_metadata_sync_with_retry(
    url_or_id: str,
    *,
    timeout_sec: float | None = None,
) -> YtdlpMetadata:
    mode = _active_auth_mode()
    try:
        return fetch_metadata_sync(url_or_id, timeout_sec=timeout_sec, auth_mode=mode)
    except YtdlpAuthError:
        if mode == "file" and _can_retry_with_browser():
            logger.info("cookies file auth failed for bilibili metadata, retrying with browser")
            return fetch_metadata_sync(url_or_id, timeout_sec=timeout_sec, auth_mode="browser")
        raise


async def fetch_metadata(url_or_id: str, *, timeout_sec: float | None = None) -> YtdlpMetadata:
    return await asyncio.to_thread(fetch_metadata_sync_with_retry, url_or_id, timeout_sec=timeout_sec)


def _collect_outputs(directory: Path, bvid: str) -> tuple[Path | None, list[Path]]:
    needle = bvid.lower()
    video_candidates = [
        p
        for p in directory.iterdir()
        if p.is_file() and needle in p.name.lower() and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".m4a"}
    ]
    video_path = sorted(video_candidates, key=lambda p: p.stat().st_size, reverse=True)[0] if video_candidates else None
    subtitle_paths = sorted(
        p for p in directory.iterdir() if p.is_file() and needle in p.name.lower() and p.suffix.lower() in {".srt", ".vtt"}
    )
    if not subtitle_paths:
        subtitle_paths = sorted(p for p in directory.glob("*.srt"))
    if not subtitle_paths:
        subtitle_paths = sorted(p for p in directory.glob("*.vtt"))
    return video_path, subtitle_paths


def download_sync(
    url_or_id: str,
    options: YtdlpDownloadOptions | None = None,
    *,
    auth_mode: str = "auto",
) -> YtdlpDownloadResult:
    if not getattr(settings, "bilibili_ytdlp_enabled", True):
        raise YtdlpError("yt-dlp is disabled (BILIBILI_YTDLP_ENABLED=false)")

    opts = options or YtdlpDownloadOptions()
    bvid = extract_bvid(url_or_id)
    url = video_url(bvid)
    output_dir = opts.output_dir or default_download_dir()
    output_dir.mkdir(parents=True, exist_ok=True)

    out_template = str(output_dir / "%(id)s.%(ext)s")
    cmd = build_ytdlp_cmd(url, out_template, opts, auth_mode=auth_mode)
    timeout = opts.timeout_sec if opts.timeout_sec is not None else _default_timeout()

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise YtdlpError(f"yt-dlp timeout after {timeout}s for {bvid}") from e
    except OSError as e:
        raise YtdlpError(f"yt-dlp spawn failed: {e}") from e

    result = YtdlpDownloadResult(
        bvid=bvid,
        url=url,
        output_dir=output_dir,
        stdout=(proc.stdout or "").strip(),
        stderr=(proc.stderr or "").strip(),
    )
    result.video_path, result.subtitle_paths = _collect_outputs(output_dir, bvid)
    combined = f"{result.stderr}\n{result.stdout}".strip()

    if proc.returncode != 0:
        err = combined or f"exit code {proc.returncode}"
        if _stderr_indicates_bilibili_auth_failure(combined):
            _raise_if_auth_failure(combined, bvid)
        raise YtdlpError(f"yt-dlp failed for {bvid}: {err[:500]}")

    if _stderr_indicates_bilibili_auth_failure(combined):
        _raise_if_auth_failure(combined, bvid)

    if opts.download_video and not result.video_path:
        raise YtdlpError(f"yt-dlp finished but video file missing for {bvid}")
    if opts.download_subtitles and not result.subtitle_paths:
        if _stderr_indicates_bilibili_auth_failure(combined):
            _raise_if_auth_failure(combined, bvid)
        raise YtdlpError(f"yt-dlp finished but subtitle files missing for {bvid}")

    return result


def download_sync_with_retry(
    url_or_id: str,
    options: YtdlpDownloadOptions | None = None,
) -> YtdlpDownloadResult:
    opts = options or YtdlpDownloadOptions()
    mode = _active_auth_mode()
    try:
        return download_sync(url_or_id, options, auth_mode=mode)
    except YtdlpAuthError:
        if mode == "file" and _can_retry_with_browser():
            logger.info("cookies file auth failed for bilibili download, retrying with browser")
            return download_sync(url_or_id, options, auth_mode="browser")
        raise
    except YtdlpError as e:
        if (
            mode == "file"
            and _can_retry_with_browser()
            and opts.download_subtitles
            and "subtitle files missing" in str(e)
        ):
            logger.info("bilibili subtitle missing with cookies file, retrying with browser")
            return download_sync(url_or_id, options, auth_mode="browser")
        raise


async def download(url_or_id: str, options: YtdlpDownloadOptions | None = None) -> YtdlpDownloadResult:
    return await asyncio.to_thread(download_sync_with_retry, url_or_id, options)


def _subtitle_lang_attempts(languages: tuple[str, ...] | None) -> list[tuple[str, ...]]:
    pref = languages if languages is not None else default_subtitle_languages()
    seen: set[tuple[str, ...]] = set()
    out: list[tuple[str, ...]] = []
    for lang in pref:
        item = (lang,)
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out or [pref]


def fetch_subtitle_text_sync(
    bvid: str,
    *,
    languages: tuple[str, ...] | None = None,
) -> tuple[str | None, str | None]:
    """返回 (subtitle_text, cookies_user_action)。"""
    if not ytdlp_should_try():
        return None, None

    langs = languages or default_subtitle_languages()
    auth_failed = False
    for lang_group in _subtitle_lang_attempts(langs):
        try:
            with tempfile.TemporaryDirectory(prefix="bili-subs-") as tmp:
                result = download_sync_with_retry(
                    bvid,
                    YtdlpDownloadOptions(
                        download_video=False,
                        download_subtitles=True,
                        subtitle_languages=lang_group,
                        output_dir=Path(tmp),
                    ),
                )
                sub_path = pick_subtitle_file(result.output_dir, result.bvid, lang_group)
                if not sub_path:
                    continue
                text = read_subtitle_plain_text(sub_path)
                if text and len(text.strip()) >= 40:
                    return text, None
        except YtdlpAuthError as e:
            auth_failed = True
            logger.warning("bilibili yt-dlp subtitle auth failed %s langs=%s: %s", bvid, lang_group, e)
        except YtdlpError as e:
            if _stderr_indicates_bilibili_auth_failure(str(e)) or "subtitle files missing" in str(e):
                auth_failed = True
            logger.debug("bilibili yt-dlp subtitle %s langs=%s: %s", bvid, lang_group, e)
        except OSError as e:
            logger.debug("bilibili yt-dlp read subtitle %s: %s", bvid, e)

    if auth_failed:
        return None, bilibili_cookies_user_action()
    return None, None