"""CLI entry points."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from fetch_anything.fetch import FetchError, SourceNotImplementedError, detect, fetch_sync
from fetch_anything.output import format_result_text, resolve_output_path
from fetch_anything.registry import format_source_table
from fetch_anything.types import FetchOptions
from fetch_anything.bilibili.ytdlp import ytdlp_availability_note as bilibili_availability_note
from fetch_anything.youtube.ytdlp import ytdlp_availability_note as youtube_availability_note


def _add_output_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--json", action="store_true", help="Output / save as JSON")
    parser.add_argument("--content", action="store_true", help="Output / save LLM-friendly content")
    parser.add_argument(
        "-o",
        "--output",
        nargs="?",
        const="",
        default=None,
        metavar="PATH",
        help="Save result to PATH (file or directory). Use -o alone to save in current directory",
    )
    parser.add_argument("--download", action="store_true", help="Download media files (source-specific)")
    parser.add_argument("--no-description", action="store_true", help="Skip description/metadata")
    parser.add_argument("--no-subtitles", action="store_true", help="Skip subtitles/body text")
    parser.add_argument("--output-dir", type=Path, help="Output directory for media downloads")
    parser.add_argument("--no-ensure-cookies", action="store_true", help="Skip cookie export/check")


def _options_from_args(args: argparse.Namespace) -> FetchOptions:
    return FetchOptions(
        fetch_description=not args.no_description,
        fetch_subtitles=not args.no_subtitles,
        download_media=args.download,
        output_dir=args.output_dir,
        ensure_cookies=not args.no_ensure_cookies,
    )


def _emit_result(result, args: argparse.Namespace) -> None:
    as_json = args.json or (args.output is not None and not args.content)
    as_content = args.content

    if args.output is not None:
        path = resolve_output_path(args.output, result, as_json=as_json, as_content=as_content)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            format_result_text(result, as_json=as_json, as_content=as_content),
            encoding="utf-8",
        )
        print(f"saved: {path.resolve()}")
        return

    print(format_result_text(result, as_json=args.json, as_content=args.content))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fetch",
        description="Fetch content from anti-bot web sources (YouTube, X, generic URLs).",
    )
    sub = parser.add_subparsers(dest="command")

    auto = sub.add_parser("auto", help="Auto-detect source and fetch (default)")
    auto.add_argument("target", help="URL or source-specific id")
    _add_output_args(auto)

    yt = sub.add_parser("youtube", help="Fetch YouTube video")
    yt.add_argument("target", help="YouTube URL or 11-char video id")
    _add_output_args(yt)

    bili = sub.add_parser("bilibili", help="Fetch Bilibili video")
    bili.add_argument("target", help="Bilibili URL or BV/av id")
    _add_output_args(bili)

    url = sub.add_parser("url", help="Fetch generic web page (planned)")
    url.add_argument("target", help="HTTP(S) URL")
    _add_output_args(url)

    x = sub.add_parser("x", help="Fetch X/Twitter post (planned)")
    x.add_argument("target", help="X/Twitter URL")
    _add_output_args(x)

    sub.add_parser("list", help="List supported sources")

    det = sub.add_parser("detect", help="Detect source without fetching")
    det.add_argument("target", help="URL or id")

    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(argv or sys.argv[1:])
    known = {"youtube", "bilibili", "url", "x", "list", "detect", "auto", "-h", "--help"}
    if raw and raw[0] not in known and not raw[0].startswith("-"):
        raw = ["auto", *raw]

    parser = _build_parser()
    args = parser.parse_args(raw)

    if args.command == "list":
        print(format_source_table())
        return 0

    if args.command == "detect":
        spec = detect(args.target)
        if spec is None:
            print("unknown")
            return 1
        print(f"{spec.name}\t{spec.status}\t{spec.label}")
        return 0

    source = None if args.command == "auto" else args.command
    options = _options_from_args(args)

    try:
        result = fetch_sync(args.target, options, source=source)
    except SourceNotImplementedError as e:
        print(f"not implemented: {e}", file=sys.stderr)
        print(format_source_table(), file=sys.stderr)
        return 2
    except FetchError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        if source in {None, "auto", "youtube"}:
            print(youtube_availability_note(), file=sys.stderr)
        elif source in {"bilibili"}:
            print(bilibili_availability_note(), file=sys.stderr)
        return 1

    _emit_result(result, args)
    if result.cookies_user_action:
        if "PO token" in result.cookies_user_action:
            label = "YouTube 字幕自愈（PO token）"
        elif result.source == "bilibili":
            label = "Bilibili cookies（请刷新登录后重试）"
        else:
            label = "YouTube cookies（请刷新登录后重试）"
        print(f"\n⚠️  {label}：", file=sys.stderr)
        print(result.cookies_user_action, file=sys.stderr)
    return 0


def main_youtube(argv: list[str] | None = None) -> int:
    raw = list(argv or sys.argv[1:])
    return main(["youtube", *raw])


def main_bilibili(argv: list[str] | None = None) -> int:
    raw = list(argv or sys.argv[1:])
    return main(["bilibili", *raw])


if __name__ == "__main__":
    raise SystemExit(main())
