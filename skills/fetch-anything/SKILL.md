---
name: fetch-anything
description: >-
  Fetches content from anti-bot web sources. Currently supports YouTube
  (description, subtitles, optional video download via yt-dlp). Use when the
  user asks to fetch, scrape, or download YouTube videos, subtitles,
  transcripts, or other hard-to-scrape web content. Future sources include X/Twitter.
license: MIT
compatibility: Requires Python 3.11+, pip install -e ., Node.js, yt-dlp, network access.
metadata:
  author: fetch-anything
  version: "0.1.0"
  agents: cursor,claude-code,opencode,codex,codebuddy,github-copilot
---

# Fetch Anything

从带反爬的互联网来源抓取内容。当前已实现 **YouTube**；后续扩展 X 等。

## 安装

首次使用或在新项目中启用本 skill 时，按 [references/install.md](references/install.md) 完成安装。

**最快路径：**

```bash
pip install -e ".[dev]"
./scripts/install-skills.sh --interactive   # 选择 Agent 与安装范围
```

需要 **Node.js**（yt-dlp 解 YouTube n-challenge）。详见 [references/youtube.md](references/youtube.md)。

## 前置条件

安装完成后直接运行 `fetch` CLI。**不要**要求用户配置 `.env` 或手动导出 cookies——本地 Mac 会自动使用 Chrome cookies。

可选验证：`skills/fetch-anything/scripts/check-env.sh`

## 默认行为

| 能力 | 默认 | 说明 |
|------|------|------|
| 简介 | ✅ | yt-dlp `--dump-single-json` |
| 字幕 | ✅ | 视频**原始语言**字幕；yt-dlp → transcript API → watch 页 |
| Cookies | ✅ 自动 | 本地 Mac 直连 Chrome；失效时自动刷新并重试 |
| 下载视频 | ❌ | 显式开启 |
| 视频分析 | ❌ | 后续迭代 |

## Agent 工作流

1. 确认 `pip install -e .` 已完成（若无则自动执行）
2. **直接运行** `fetch <url> --json -o data/fetches/` 或 `--content`
3. **Cookies 由你（Agent）自动处理**，禁止甩锅给用户：
   - 本地 Mac：fetch 自动用 Chrome cookies，无需 `.env`
   - 抓取失败且 JSON 含 `cookies_user_action`：**你**按字段指示自动重试 fetch；仍失败则提示用户在 Chrome 登录 YouTube，然后**你再次运行 fetch**
   - Docker/服务器：你自动运行 `./scripts/export_youtube_cookies.sh` 后重试
4. 将输出交给下游（摘要、分析等）

## 命令

| 层级 | 入口 | 说明 |
|------|------|------|
| CLI | `fetch <url>` | 自动识别来源 |
| CLI | `fetch youtube <url>` | YouTube 专用 |
| CLI | `fetch <url> --json -o` | 保存 JSON 到当前目录 |
| Agent | `/fetch <url>` | 自动抓取 |
| Agent | `/fetch:youtube <url>` | YouTube |
| Agent | `/fetch:list` | 列出来源 |

完整命令设计见 [references/commands.md](references/commands.md)。

## CLI 示例

```bash
fetch "https://www.youtube.com/watch?v=VIDEO_ID" --content
fetch youtube VIDEO_ID --json -o
fetch youtube VIDEO_ID --json -o data/fetches/
fetch youtube VIDEO_ID --download --output-dir data/ytdlp-downloads
fetch list
```

`fetch-youtube` 为兼容别名，等价于 `fetch youtube`。

## Python API

```python
from fetch_anything.fetch import fetch
from fetch_anything.types import FetchOptions

result = await fetch(url)
result = await fetch(url, FetchOptions(download_media=True), source="youtube")
print(result.to_content())
```

YouTube 低层 API：`from fetch_anything.youtube import YouTubeFetchOptions, fetch_youtube`

## Cookies（Agent 必读）

| 环境 | 行为 |
|------|------|
| 本地 Mac | **自动** `--cookies-from-browser chrome`，无需 `.env` |
| Docker / 无浏览器 | 自动 export 到 `data/youtube_cookies.txt` |
| 用户显式设 `YOUTUBE_YTDLP_COOKIES_FILE` | 仅用 cookies 文件（服务器场景） |

**禁止**让用户手动：配置 `.env`、运行 `export_youtube_cookies.sh`、理解 yt-dlp cookies 机制。

若 `cookies_user_action` 非空 → 读字段 → Agent 自动重试 → 最后才请用户登录 YouTube。

## 故障排查

| 现象 | Agent 处理 |
|------|-----------|
| 有简介无字幕 / `cookies_user_action` | 自动重试 fetch；仍失败 → 请用户 Chrome 登录 YouTube → 你再 fetch |
| `Sign in to confirm you're not a bot` | 同上，不要叫用户跑脚本 |
| `n challenge solving failed` | 确认 Node 已安装（`YOUTUBE_YTDLP_JS_RUNTIME=node`） |
| 无字幕 | 视频可能无字幕轨；可设 `YOUTUBE_TRANSCRIPT_LANGUAGES` |
| yt-dlp 过旧 | `pip install -U yt-dlp` |

## 参考

- 安装引导：[references/install.md](references/install.md)
- 命令体系：[references/commands.md](references/commands.md)
- YouTube / yt-dlp 细节：[references/youtube.md](references/youtube.md)
- 多 Agent 安装：[references/agents.md](references/agents.md)
