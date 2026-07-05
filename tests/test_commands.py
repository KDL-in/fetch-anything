from pathlib import Path

import pytest

from fetch_anything.cli import main
from fetch_anything.fetch import SourceNotImplementedError, fetch_sync
from fetch_anything.output import resolve_output_path
from fetch_anything.registry import detect_source, list_sources
from fetch_anything.types import FetchResult


def test_detect_youtube_url():
    spec = detect_source("https://www.youtube.com/watch?v=S8UTk-lm3DY")
    assert spec is not None
    assert spec.name == "youtube"


def test_detect_youtube_id():
    assert detect_source("S8UTk-lm3DY").name == "youtube"


def test_detect_bilibili_url():
    spec = detect_source("https://www.bilibili.com/video/BV1ckKZ6HE9J/")
    assert spec is not None
    assert spec.name == "bilibili"


def test_detect_bvid():
    assert detect_source("BV1ckKZ6HE9J").name == "bilibili"


def test_list_sources_includes_bilibili():
    names = {s.name for s in list_sources()}
    assert "bilibili" in names


def test_resolve_output_path_bvid(tmp_path: Path):
    result = FetchResult(source="bilibili", url="https://x", extra={"bvid": "BV1test"})
    path = resolve_output_path(str(tmp_path) + "/", result, as_json=True, as_content=False)
    assert path == tmp_path / "BV1test.json"


def test_detect_x_url():
    spec = detect_source("https://x.com/karpathy/status/1234567890")
    assert spec is not None
    assert spec.name == "x"


def test_detect_generic_url():
    spec = detect_source("https://example.com/article")
    assert spec is not None
    assert spec.name == "url"


def test_list_sources_includes_planned():
    names = {s.name for s in list_sources()}
    assert names >= {"youtube", "bilibili", "x", "url"}


def test_fetch_x_not_implemented():
    with pytest.raises(SourceNotImplementedError):
        fetch_sync("https://x.com/karpathy/status/1", source="x")


def test_cli_list(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "youtube" in out
    assert "planned" in out


def test_cli_detect_youtube(capsys):
    assert main(["detect", "https://youtu.be/S8UTk-lm3DY"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("youtube")


def test_cli_detect_unknown(capsys):
    assert main(["detect", "not-a-url"]) == 1
    assert capsys.readouterr().out.strip() == "unknown"


def test_resolve_output_path_cwd_json():
    result = FetchResult(source="youtube", url="https://x", extra={"video_id": "abc12345678"})
    path = resolve_output_path("", result, as_json=True, as_content=False)
    assert path.name == "abc12345678.json"
    assert path.parent == Path.cwd()


def test_resolve_output_path_directory(tmp_path: Path):
    result = FetchResult(source="youtube", url="https://x", extra={"video_id": "vid"})
    out_dir = tmp_path / "fetches"
    path = resolve_output_path(str(out_dir) + "/", result, as_json=True, as_content=False)
    assert path == out_dir / "vid.json"


def test_resolve_output_path_explicit_file(tmp_path: Path):
    result = FetchResult(source="youtube", url="https://x", extra={"video_id": "vid"})
    target = tmp_path / "custom.json"
    path = resolve_output_path(str(target), result, as_json=True, as_content=False)
    assert path == target
