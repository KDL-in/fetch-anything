"""yt-dlp 封装：按需下载 YouTube 视频与字幕。"""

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

_SRT_TIMESTAMP = re.compile(r"^\d{2}:\d{2}:\d{2}[,.]\d{3}\s*-->")
_VIDEO_ID_RE = re.compile(r"(?:v=|youtu\.be/|/shorts/)([\w-]{11})")
_COOKIE_CACHE_NAME = "fetch-anything-youtube-cookies.txt"


class YtdlpError(Exception):
    """yt-dlp 执行失败。"""


@dataclass
class YtdlpDownloadOptions:
    download_video: bool = False
    download_subtitles: bool = True
    subtitle_languages: tuple[str, ...] | None = None
    subtitle_format: str = "srt"
    video_format: str = "best[height<=480]/best"
    merge_output_format: str = "mp4"
    output_dir: Path | None = None
    timeout_sec: float | None = None


@dataclass
class YtdlpDownloadResult:
    video_id: str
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
    video_id: str
    url: str
    title: str = ""
    description: str = ""
    channel: str = ""
    upload_date: str = ""
    duration_sec: int | None = None
    language: str = ""
    subtitle_languages: tuple[str, ...] = field(default_factory=tuple)


def _cookies_file_explicitly_configured() -> bool:
    return bool((settings.youtube_ytdlp_cookies_file or "").strip())


def _prefer_browser_cookies() -> bool:
    """本地有浏览器时默认直连 Chrome，不依赖 cookies 文件。"""
    return _can_retry_with_browser() and not _cookies_file_explicitly_configured()


def _resolve_cookies_path() -> Path | None:
    """解析 cookies 文件；本地 Mac 默认走浏览器，不自动加载 data/youtube_cookies.txt。"""
    raw = (settings.youtube_ytdlp_cookies_file or "").strip()
    candidates: list[Path] = []
    if raw:
        p = Path(raw)
        candidates.append(p if p.is_absolute() else PROJECT_ROOT / raw)
    elif _is_docker() or not _can_retry_with_browser():
        candidates.append(PROJECT_ROOT / "data/youtube_cookies.txt")
    for path in candidates:
        if path.is_file():
            return path
    return None


def _cookies_file_has_youtube_domain(path: Path) -> bool:
    try:
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if line.startswith("#") or not line.strip():
                continue
            domain = line.split("\t", 1)[0].strip().lower()
            if domain in {".youtube.com", "youtube.com"}:
                return True
    except OSError:
        return False
    return False


def _stderr_indicates_youtube_auth_failure(stderr: str) -> bool:
    text = (stderr or "").lower()
    markers = (
        "sign in to confirm",
        "cookies are no longer valid",
        "not a bot",
        "http error 403",
        "login required",
    )
    return any(m in text for m in markers)


def _stderr_indicates_po_token_issue(stderr: str) -> bool:
    text = (stderr or "").lower()
    markers = (
        "po token was not provided",
        "po token",
        "missing subtitles languages because a po token",
        "requiring a po token",
    )
    return any(m in text for m in markers)


def _pot_provider_installed() -> bool:
    try:
        import importlib.metadata

        importlib.metadata.version("bgutil-ytdlp-pot-provider")
        return True
    except Exception:
        return False


def youtube_pot_user_action() -> str:
    return (
        "YouTube 自动字幕需要 PO token（常见「有简介无字幕」原因，不一定是 cookies）。\n"
        "Agent：自动执行 "
        "`pip install -U bgutil-ytdlp-pot-provider yt-dlp`，"
        "然后再次运行同一条 fetch。不要要求用户手动装依赖。\n"
        "若仍失败：确认 Node 可用（`node -v`），再重试 fetch；"
        "最后才提示用户在 Chrome 刷新 https://www.youtube.com 登录。"
    )


def ytdlp_skip_reason() -> str:
    if not getattr(settings, "youtube_ytdlp_enabled", True):
        return "YOUTUBE_YTDLP_ENABLED=false"

    js_runtime = (settings.youtube_ytdlp_js_runtime or "").strip()
    if js_runtime and not shutil.which(js_runtime):
        return f"js runtime {js_runtime!r} not found (install Node)"

    if _prefer_browser_cookies():
        return ""

    browser = (settings.youtube_ytdlp_cookies_browser or "").strip()
    if browser and not Path("/.dockerenv").exists():
        return ""

    cookies_path = _resolve_cookies_path()
    if cookies_path is not None:
        if not _cookies_file_has_youtube_domain(cookies_path):
            return (
                f"cookies file missing .youtube.com entries: {cookies_path} "
                "(re-run scripts/export_youtube_cookies.sh after visiting youtube.com in Chrome)"
            )
        return ""

    if browser and Path("/.dockerenv").exists():
        return "browser cookies unavailable in Docker; set YOUTUBE_YTDLP_COOKIES_FILE"

    raw = (settings.youtube_ytdlp_cookies_file or "").strip()
    if raw:
        p = Path(raw)
        path = p if p.is_absolute() else PROJECT_ROOT / raw
        return f"cookies file missing: {path}"

    if _can_retry_with_browser():
        return ""

    return "no cookies configured (set YOUTUBE_YTDLP_COOKIES_FILE or YOUTUBE_YTDLP_COOKIES_BROWSER)"


def ytdlp_should_try() -> bool:
    return ytdlp_skip_reason() == ""


def ytdlp_availability_note() -> str:
    if ytdlp_should_try():
        if _prefer_browser_cookies():
            return f"yt-dlp: enabled (browser {_default_browser()}, auto)"
        cookies_file = (settings.youtube_ytdlp_cookies_file or "").strip()
        browser = (settings.youtube_ytdlp_cookies_browser or "").strip()
        if cookies_file:
            return f"yt-dlp: enabled (cookies file {cookies_file})"
        if browser:
            return f"yt-dlp: enabled (browser {browser})"
        return "yt-dlp: enabled"
    return f"yt-dlp: disabled — {ytdlp_skip_reason()}"


def _is_docker() -> bool:
    return Path("/.dockerenv").exists()


def _cookies_export_path() -> Path:
    raw = (settings.youtube_ytdlp_cookies_file or "").strip()
    if raw:
        p = Path(raw)
        if p.is_absolute():
            if str(p).startswith("/data/"):
                return PROJECT_ROOT / "data" / p.name
            return p
        return PROJECT_ROOT / raw
    return PROJECT_ROOT / "data" / "youtube_cookies.txt"


_YOUTUBE_COOKIE_REMINDER = (
    "请重新打开 Chrome，访问 https://www.youtube.com 并确认已登录，"
    "然后重新运行抓取。"
)


class YtdlpAuthError(YtdlpError):
    """YouTube cookies 失效或需要重新登录。"""

    def __init__(self, message: str, *, user_action: str | None = None):
        super().__init__(message)
        self.user_action = user_action or youtube_cookies_user_action()


def _default_browser() -> str:
    return (settings.youtube_ytdlp_cookies_browser or "chrome").strip() or "chrome"


def _can_retry_with_browser() -> bool:
    return not _is_docker()


def _active_auth_mode(*, prefer_browser: bool = False) -> str:
    if prefer_browser or _prefer_browser_cookies():
        return "browser"
    browser = (settings.youtube_ytdlp_cookies_browser or "").strip()
    if browser and not _is_docker():
        return "browser"
    if _writable_cookies_path():
        return "file"
    if _can_retry_with_browser():
        return "browser"
    return "none"


def youtube_cookies_user_action(*, reason: str = "expired") -> str:
    browser = _default_browser()

    if _is_docker():
        return (
            "Agent：在项目根目录自动运行 `./scripts/export_youtube_cookies.sh` 后重试 fetch。"
            "若仍失败，提示用户在宿主机 Chrome 登录 https://www.youtube.com 后由 Agent 再试。"
        )

    if reason == "subtitles_failed":
        lead = "已自动尝试 Chrome cookies，但字幕仍未获取。"
    else:
        lead = "YouTube cookies 自动刷新后仍无效。"

    return (
        f"{lead}\n"
        f"Agent：直接再次运行 fetch（会自动使用 {browser} cookies），"
        "不要要求用户配置 .env 或手动运行脚本。\n"
        f"若重试仍失败：提示用户在 {browser} 打开 https://www.youtube.com 并登录，"
        "然后 Agent 再次运行 fetch。"
    )


def _raise_if_auth_failure(combined: str, video_id: str) -> None:
    if _stderr_indicates_youtube_auth_failure(combined):
        raise YtdlpAuthError(
            f"yt-dlp auth blocked for {video_id}",
            user_action=youtube_cookies_user_action(),
        )


@dataclass
class CookieEnsureResult:
    ok: bool
    message: str
    user_action: str | None = None


def export_youtube_cookies_sync(
    *,
    browser: str | None = None,
    out_path: Path | None = None,
) -> Path:
    browser_name = (browser or settings.youtube_ytdlp_cookies_browser or "chrome").strip()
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

    if not _cookies_file_has_youtube_domain(out):
        raise YtdlpError(
            "exported cookies missing .youtube.com entries; open youtube.com in Chrome first"
        )

    return out


def ensure_youtube_cookies(*, force_refresh: bool = False) -> CookieEnsureResult:
    if not getattr(settings, "youtube_ytdlp_enabled", True):
        return CookieEnsureResult(ok=True, message="yt-dlp disabled, skip cookies")

    if _prefer_browser_cookies():
        browser = _default_browser()
        if force_refresh:
            try:
                path = export_youtube_cookies_sync()
                return CookieEnsureResult(
                    ok=True,
                    message=f"已刷新 {browser} cookies 缓存 → {path}（抓取仍优先用浏览器直连）",
                )
            except YtdlpError as e:
                logger.warning("browser cookie cache refresh failed: %s", e)
        return CookieEnsureResult(ok=True, message=f"yt-dlp: enabled (browser {browser}, auto)")

    auto_export = getattr(settings, "youtube_auto_export_cookies", True)
    cookies_ready = ytdlp_should_try()

    if cookies_ready and not force_refresh and not auto_export:
        return CookieEnsureResult(ok=True, message=ytdlp_availability_note())

    if _is_docker():
        if cookies_ready and not force_refresh:
            return CookieEnsureResult(ok=True, message=ytdlp_availability_note())
        return CookieEnsureResult(
            ok=False,
            message="YouTube cookies 无效或未配置（Docker 内无法访问本机 Chrome）",
            user_action=youtube_cookies_user_action(),
        )

    if not auto_export:
        if cookies_ready:
            return CookieEnsureResult(ok=True, message=ytdlp_availability_note())
        return CookieEnsureResult(
            ok=False,
            message=ytdlp_skip_reason(),
            user_action=youtube_cookies_user_action(),
        )

    try:
        path = export_youtube_cookies_sync()
        browser = settings.youtube_ytdlp_cookies_browser or "chrome"
        return CookieEnsureResult(ok=True, message=f"已从 {browser} 导出 YouTube cookies → {path}")
    except YtdlpError as e:
        logger.warning("YouTube cookie auto-export failed: %s", e)
        if cookies_ready and not force_refresh:
            return CookieEnsureResult(
                ok=True,
                message=f"cookie 导出失败，沿用现有文件: {e}",
            )
        return CookieEnsureResult(
            ok=False,
            message=f"YouTube cookie 导出失败: {e}",
            user_action=youtube_cookies_user_action(),
        )


async def ensure_youtube_cookies_async(*, force_refresh: bool = False) -> CookieEnsureResult:
    return await asyncio.to_thread(ensure_youtube_cookies, force_refresh=force_refresh)


def ensure_youtube_pot_provider(*, force_reinstall: bool = False) -> CookieEnsureResult:
    """确保 yt-dlp PO token 插件可用；缺失时自动 pip 安装。"""
    if _pot_provider_installed() and not force_reinstall:
        return CookieEnsureResult(ok=True, message="yt-dlp POT provider: installed")

    cmd = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "-U",
        "bgutil-ytdlp-pot-provider",
        "yt-dlp",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return CookieEnsureResult(
            ok=False,
            message=f"PO token 插件安装失败: {e}",
            user_action=youtube_pot_user_action(),
        )

    if proc.returncode != 0 or not _pot_provider_installed():
        detail = (proc.stderr or proc.stdout or "").strip()[:300]
        return CookieEnsureResult(
            ok=False,
            message=f"PO token 插件安装失败: {detail or f'exit {proc.returncode}'}",
            user_action=youtube_pot_user_action(),
        )

    return CookieEnsureResult(
        ok=True,
        message="已安装/升级 bgutil-ytdlp-pot-provider 与 yt-dlp（YouTube 自动字幕 PO token）",
    )


async def ensure_youtube_pot_provider_async(*, force_reinstall: bool = False) -> CookieEnsureResult:
    return await asyncio.to_thread(ensure_youtube_pot_provider, force_reinstall=force_reinstall)


def configured_subtitle_languages() -> tuple[str, ...] | None:
    raw = getattr(settings, "youtube_transcript_languages", "") or ""
    parts = tuple(p.strip() for p in str(raw).split(",") if p.strip())
    return parts or None


def default_subtitle_languages() -> tuple[str, ...]:
    """用户显式配置的字幕语言；未配置时返回空 tuple（表示使用视频原始语言）。"""
    return configured_subtitle_languages() or ()


def _lang_matches(candidate: str, target: str) -> bool:
    code = candidate.lower().replace("_", "-")
    base = target.lower().replace("_", "-")
    if code == base:
        return True
    code_root = code.split("-")[0]
    base_root = base.split("-")[0]
    return bool(code_root and base_root and code_root == base_root)


def infer_original_subtitle_languages(payload: dict[str, Any]) -> tuple[str, ...]:
    """从 yt-dlp metadata 推断视频原始语言字幕（优先人工字幕）。"""
    manual: dict[str, Any] = payload.get("subtitles") or {}
    auto: dict[str, Any] = payload.get("automatic_captions") or {}
    video_lang = str(payload.get("language") or "").strip()

    ordered: list[str] = []
    seen: set[str] = set()

    def add(code: str) -> None:
        value = code.strip()
        if value and value not in seen:
            seen.add(value)
            ordered.append(value)

    if video_lang:
        for key in manual:
            if _lang_matches(key, video_lang):
                add(key)
        for key in auto:
            if _lang_matches(key, video_lang):
                add(key)
        add(video_lang)

    if not ordered:
        for key in manual:
            add(key)
            break

    if not ordered:
        for key in auto:
            add(key)
            break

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
    return ()


def default_download_dir() -> Path:
    raw = (getattr(settings, "youtube_ytdlp_download_dir", "") or "").strip()
    if raw:
        path = Path(raw)
        return path if path.is_absolute() else PROJECT_ROOT / path
    return PROJECT_ROOT / "data" / "ytdlp-downloads"


def extract_video_id(url_or_id: str) -> str:
    value = (url_or_id or "").strip()
    if not value:
        raise YtdlpError("empty video id or url")
    if re.fullmatch(r"[\w-]{11}", value):
        return value
    match = _VIDEO_ID_RE.search(value)
    if match:
        return match.group(1)
    raise YtdlpError(f"cannot parse video id from: {url_or_id!r}")


def watch_url(video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={video_id}"


def subtitle_to_plain_text(content: str) -> str:
    parts: list[str] = []
    for line in content.splitlines():
        stripped = line.strip()
        if not stripped or stripped.isdigit():
            continue
        if _SRT_TIMESTAMP.match(stripped):
            continue
        parts.append(stripped)
    return re.sub(r"\s+", " ", " ".join(parts)).strip()


def _subtitle_lang_score(path: Path, languages: tuple[str, ...]) -> int:
    name = path.name.lower()
    for i, lang in enumerate(languages):
        code = lang.lower().replace("_", "-")
        if f".{code}." in name or name.endswith(f".{code}.srt") or name.endswith(f".{code}.vtt"):
            return i
        base = code.split("-")[0]
        if base and f".{base}" in name:
            return i + 1
    return 100


def pick_subtitle_file(
    directory: Path,
    video_id: str,
    languages: tuple[str, ...] | None = None,
) -> Path | None:
    langs = languages if languages is not None else default_subtitle_languages()
    candidates = sorted(list(directory.glob("*.srt")) + list(directory.glob("*.vtt")))
    if not candidates:
        return None
    preferred = [p for p in candidates if video_id in p.name]
    pool = preferred or candidates
    if not langs:
        return pool[0]
    return min(pool, key=lambda p: _subtitle_lang_score(p, langs))


def read_subtitle_plain_text(path: Path) -> str:
    return subtitle_to_plain_text(path.read_text(encoding="utf-8", errors="replace"))


def ytdlp_version() -> str:
    try:
        proc = subprocess.run(
            [sys.executable, "-m", "yt_dlp", "--version"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if proc.returncode != 0:
        return "unknown"
    return (proc.stdout or "").strip() or "unknown"


def _cookies_source_path() -> Path | None:
    return _resolve_cookies_path()


def _writable_cookies_path() -> str | None:
    source = _cookies_source_path()
    if source is None:
        return None
    cache = Path(tempfile.gettempdir()) / _COOKIE_CACHE_NAME
    try:
        shutil.copy2(source, cache)
    except OSError as e:
        logger.warning("yt-dlp cookies copy failed: %s", e)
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
        configured_browser = (settings.youtube_ytdlp_cookies_browser or "").strip()
        if configured_browser and not _is_docker():
            cmd.extend(["--cookies-from-browser", configured_browser])
        elif _prefer_browser_cookies():
            cmd.extend(["--cookies-from-browser", browser])
        elif cookies_path:
            cmd.extend(["--cookies", cookies_path])
        elif not _is_docker():
            cmd.extend(["--cookies-from-browser", browser])

    js_runtime = (settings.youtube_ytdlp_js_runtime or "").strip()
    if js_runtime:
        cmd.extend(["--js-runtimes", js_runtime, "--remote-components", "ejs:github"])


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
        cmd.append("--skip-download")
        cmd.append("--ignore-no-formats-error")

    if options.download_subtitles:
        langs = options.subtitle_languages if options.subtitle_languages is not None else default_subtitle_languages()
        if not langs:
            raise YtdlpError("subtitle languages not resolved; pass subtitle_languages or fetch metadata first")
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


def _default_timeout() -> float:
    return float(getattr(settings, "youtube_ytdlp_timeout_sec", 90.0) or 90.0)


def _parse_metadata_payload(video_id: str, payload: dict[str, Any]) -> YtdlpMetadata:
    duration = payload.get("duration")
    language = str(payload.get("language") or "").strip()
    subtitle_languages = infer_original_subtitle_languages(payload)
    return YtdlpMetadata(
        video_id=video_id,
        url=watch_url(video_id),
        title=str(payload.get("title") or "").strip(),
        description=str(payload.get("description") or "").strip(),
        channel=str(payload.get("channel") or payload.get("uploader") or "").strip(),
        upload_date=str(payload.get("upload_date") or "").strip(),
        duration_sec=int(duration) if duration is not None else None,
        language=language,
        subtitle_languages=subtitle_languages,
    )


def fetch_metadata_sync(
    url_or_id: str,
    *,
    timeout_sec: float | None = None,
    auth_mode: str = "auto",
) -> YtdlpMetadata:
    if not getattr(settings, "youtube_ytdlp_enabled", True):
        raise YtdlpError("yt-dlp is disabled (YOUTUBE_YTDLP_ENABLED=false)")

    video_id = extract_video_id(url_or_id)
    url = watch_url(video_id)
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
        raise YtdlpError(f"yt-dlp metadata timeout after {timeout}s for {video_id}") from e
    except OSError as e:
        raise YtdlpError(f"yt-dlp spawn failed: {e}") from e

    combined = f"{proc.stderr or ''}\n{proc.stdout or ''}".strip()
    if proc.returncode != 0:
        if _stderr_indicates_youtube_auth_failure(combined):
            _raise_if_auth_failure(combined, video_id)
        raise YtdlpError(f"yt-dlp metadata failed for {video_id}: {combined[:500]}")

    _raise_if_auth_failure(combined, video_id)

    try:
        payload = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as e:
        raise YtdlpError(f"yt-dlp metadata parse failed for {video_id}") from e

    return _parse_metadata_payload(video_id, payload)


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
            logger.info("cookies file auth failed for metadata, retrying with browser")
            return fetch_metadata_sync(url_or_id, timeout_sec=timeout_sec, auth_mode="browser")
        raise


async def fetch_metadata(url_or_id: str, *, timeout_sec: float | None = None) -> YtdlpMetadata:
    return await asyncio.to_thread(fetch_metadata_sync_with_retry, url_or_id, timeout_sec=timeout_sec)


def _collect_outputs(directory: Path, video_id: str) -> tuple[Path | None, list[Path]]:
    video_candidates = [
        p
        for p in directory.iterdir()
        if p.is_file() and video_id in p.name and p.suffix.lower() in {".mp4", ".mkv", ".webm", ".m4a"}
    ]
    video_path = sorted(video_candidates, key=lambda p: p.stat().st_size, reverse=True)[0] if video_candidates else None
    subtitle_paths = sorted(
        p for p in directory.iterdir() if p.is_file() and video_id in p.name and p.suffix.lower() in {".srt", ".vtt"}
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
    if not getattr(settings, "youtube_ytdlp_enabled", True):
        raise YtdlpError("yt-dlp is disabled (YOUTUBE_YTDLP_ENABLED=false)")

    opts = options or YtdlpDownloadOptions()
    video_id = extract_video_id(url_or_id)
    url = watch_url(video_id)
    output_dir = opts.output_dir or default_download_dir()
    output_dir.mkdir(parents=True, exist_ok=True)

    out_template = str(output_dir / "%(id)s.%(ext)s")
    cmd = build_ytdlp_cmd(url, out_template, opts, auth_mode=auth_mode)
    timeout = opts.timeout_sec if opts.timeout_sec is not None else _default_timeout()

    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as e:
        raise YtdlpError(f"yt-dlp timeout after {timeout}s for {video_id}") from e
    except OSError as e:
        raise YtdlpError(f"yt-dlp spawn failed: {e}") from e

    result = YtdlpDownloadResult(
        video_id=video_id,
        url=url,
        output_dir=output_dir,
        stdout=(proc.stdout or "").strip(),
        stderr=(proc.stderr or "").strip(),
    )
    result.video_path, result.subtitle_paths = _collect_outputs(output_dir, video_id)
    combined = f"{result.stderr}\n{result.stdout}".strip()

    if proc.returncode != 0:
        err = combined or f"exit code {proc.returncode}"
        if _stderr_indicates_youtube_auth_failure(combined):
            _raise_if_auth_failure(combined, video_id)
        raise YtdlpError(f"yt-dlp failed for {video_id}: {err[:500]}")

    if _stderr_indicates_youtube_auth_failure(combined):
        _raise_if_auth_failure(combined, video_id)

    if opts.download_video and not result.video_path:
        raise YtdlpError(f"yt-dlp finished but video file missing for {video_id}")
    if opts.download_subtitles and not result.subtitle_paths:
        if _stderr_indicates_youtube_auth_failure(combined):
            _raise_if_auth_failure(combined, video_id)
        raise YtdlpError(f"yt-dlp finished but subtitle files missing for {video_id}")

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
            logger.info("cookies file auth failed for download, retrying with browser")
            return download_sync(url_or_id, options, auth_mode="browser")
        raise
    except YtdlpError as e:
        if (
            mode == "file"
            and _can_retry_with_browser()
            and opts.download_subtitles
            and "subtitle files missing" in str(e)
        ):
            logger.info("subtitle missing with cookies file, retrying with browser")
            return download_sync(url_or_id, options, auth_mode="browser")
        raise


async def download(url_or_id: str, options: YtdlpDownloadOptions | None = None) -> YtdlpDownloadResult:
    return await asyncio.to_thread(download_sync_with_retry, url_or_id, options)


def _subtitle_lang_attempts(languages: tuple[str, ...] | None) -> list[tuple[str, ...]]:
    pref = languages if languages is not None else default_subtitle_languages()
    if not pref:
        return []
    seen: set[tuple[str, ...]] = set()
    out: list[tuple[str, ...]] = []
    for lang in pref:
        item = (lang,)
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def fetch_subtitle_text_sync(
    video_id: str,
    *,
    languages: tuple[str, ...] | None = None,
    allow_pot_repair: bool = True,
) -> tuple[str | None, str | None]:
    """返回 (subtitle_text, agent_action)。agent_action 可能是 cookies 或 PO token 修复指引。"""
    if not ytdlp_should_try():
        return None, None

    langs = languages
    if not langs:
        try:
            metadata = fetch_metadata_sync_with_retry(video_id)
            langs = metadata.subtitle_languages
        except YtdlpError as e:
            logger.debug("metadata for subtitle langs %s: %s", video_id, e)
            langs = ()

    auth_failed = False
    pot_failed = False
    last_stderr = ""

    def _attempt(lang_groups: list[tuple[str, ...]]) -> str | None:
        nonlocal auth_failed, pot_failed, last_stderr
        for lang_group in lang_groups:
            try:
                with tempfile.TemporaryDirectory(prefix="yt-subs-") as tmp:
                    result = download_sync_with_retry(
                        video_id,
                        YtdlpDownloadOptions(
                            download_video=False,
                            download_subtitles=True,
                            subtitle_languages=lang_group,
                            output_dir=Path(tmp),
                        ),
                    )
                    last_stderr = f"{result.stderr}\n{result.stdout}"
                    if _stderr_indicates_po_token_issue(last_stderr):
                        pot_failed = True
                    sub_path = pick_subtitle_file(result.output_dir, result.video_id, lang_group)
                    if not sub_path:
                        continue
                    text = read_subtitle_plain_text(sub_path)
                    if text and len(text.strip()) >= 40:
                        return text
            except YtdlpAuthError as e:
                auth_failed = True
                last_stderr = str(e)
                logger.warning("yt-dlp subtitle auth failed %s langs=%s: %s", video_id, lang_group, e)
            except YtdlpError as e:
                err = str(e)
                last_stderr = err
                if _stderr_indicates_po_token_issue(err):
                    pot_failed = True
                if _stderr_indicates_youtube_auth_failure(err):
                    auth_failed = True
                elif "subtitle files missing" in err:
                    # 缺字幕文件：可能是 PO token 藏掉了自动字幕，也可能真的无轨
                    pot_failed = pot_failed or not _pot_provider_installed()
                logger.debug("yt-dlp subtitle %s langs=%s: %s", video_id, lang_group, e)
            except OSError as e:
                logger.debug("yt-dlp read subtitle %s: %s", video_id, e)
        return None

    attempts = _subtitle_lang_attempts(langs)
    # 无解析到语言时也试常见英文自动字幕（PO token 修好后常有 en / en-orig）
    if not attempts:
        attempts = [("en-orig",), ("en",), ("en-US",)]

    text = _attempt(attempts)
    if text:
        return text, None

    need_pot = pot_failed or _stderr_indicates_po_token_issue(last_stderr) or not _pot_provider_installed()
    if allow_pot_repair and need_pot and not auth_failed:
        repair = ensure_youtube_pot_provider(force_reinstall=not _pot_provider_installed())
        if repair.ok:
            # 装好插件后重新拉元数据语言再试
            try:
                metadata = fetch_metadata_sync_with_retry(video_id)
                langs = languages or metadata.subtitle_languages or ("en-orig", "en", "en-US")
            except YtdlpError:
                langs = languages or ("en-orig", "en", "en-US")
            pot_failed = False
            text = _attempt(_subtitle_lang_attempts(langs) or [("en-orig",), ("en",)])
            if text:
                return text, None
            if pot_failed or not text:
                return None, youtube_pot_user_action()
        else:
            return None, repair.user_action or youtube_pot_user_action()

    if auth_failed:
        return None, youtube_cookies_user_action()
    if pot_failed:
        return None, youtube_pot_user_action()
    # 有简介路径常见：字幕被 PO 藏起但 stderr 未留下标记
    if allow_pot_repair and not _pot_provider_installed():
        return None, youtube_pot_user_action()
    return None, None
