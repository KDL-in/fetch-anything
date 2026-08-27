---
name: fetch-anything
description: >-
  Fetches content from anti-bot web sources. Currently supports YouTube
  and Bilibili (description, subtitles, optional video download via yt-dlp).
  Use when the user asks to fetch, scrape, or download YouTube or Bilibili
  videos, subtitles, transcripts, or other hard-to-scrape web content.
license: MIT
compatibility: Requires Python 3.11+, pip install -e ., Node.js, yt-dlp, network access.
metadata:
  author: fetch-anything
  version: "0.1.0"
  agents: cursor,claude-code,opencode,codex,codebuddy,github-copilot
---

# Fetch Anything

从带反爬的互联网来源抓取内容。当前已实现 **YouTube** 与 **Bilibili**；后续扩展 X 等。

## 安装

首次使用或在新项目中启用本 skill 时，按 [references/install.md](references/install.md) 完成安装。

**最快路径：**

```bash
pip install -e ".[dev]"
./scripts/install-skills.sh --interactive   # 选择 Agent 与安装范围
```

需要 **Node.js**（yt-dlp 解 YouTube n-challenge）。Bilibili 无需 Node。详见 [references/youtube.md](references/youtube.md) 与 [references/bilibili.md](references/bilibili.md)。

## 前置条件

安装完成后直接运行 `fetch` CLI。**不要**要求用户配置 `.env` 或手动导出 cookies——本地 Mac 会自动使用 Chrome cookies。

可选验证：`skills/fetch-anything/scripts/check-env.sh`

## 默认行为

| 能力 | 默认 | 说明 |
|------|------|------|
| 简介 | ✅ | yt-dlp `--dump-single-json` |
| 字幕 | ✅ | YouTube：原始语言 + 多路回退；Bilibili：默认 `ai-zh` AI 字幕 |
| Cookies | ✅ 自动 | 本地 Mac 直连 Chrome；失效时提示用户刷新 bilibili.com / youtube.com |
| 下载视频 | ❌ | 显式开启 |
| 视频分析 | ❌ | 后续迭代 |

## Agent 工作流

1. 确认 `pip install -e .` 已完成（若无则自动执行）
2. **直接运行** `fetch <url> --json -o data/fetches/` 或 `--content`
3. **失败时按自愈顺序自动修复**（禁止甩锅给用户、禁止先问「要不要装依赖」）：

| 优先级 | 现象 | Agent 动作 |
|--------|------|------------|
| 1 | 任意失败 / JSON 有 `cookies_user_action` | **立刻再跑一次** 同一条 `fetch` |
| 2 | YouTube **有简介无字幕**，或文案含 `PO token` | 执行 `pip install -U bgutil-ytdlp-pot-provider yt-dlp`，再 `fetch`（**多数不是 cookies**） |
| 3 | `n challenge` / JS 相关 | 确认 `node -v`；缺则安装 Node，再 `fetch` |
| 4 | 仍失败 / 明确 bot·登录错误 | 提示用户在 Chrome **刷新** youtube.com 或 bilibili.com 登录，**你再** `fetch` |
| 5 | Docker 无浏览器 | YouTube：`./scripts/export_youtube_cookies.sh`；Bilibili：`./scripts/export_bilibili_cookies.sh` 后重试 |

4. 将输出交给下游（摘要、分析等）

本地 Mac：cookies 默认走 Chrome，**不要**要求用户配 `.env` 或手动跑 export 脚本。

代码层也会在字幕失败时尝试自动安装 PO token 插件；若 CLI 仍打印 `PO token` 指引，Agent 必须按上表第 2 步执行并重试。

## 命令

| 层级 | 入口 | 说明 |
|------|------|------|
| CLI | `fetch <url>` | 自动识别来源 |
| CLI | `fetch youtube <url>` | YouTube 专用 |
| CLI | `fetch <url> --json -o` | 保存 JSON 到当前目录 |
| Agent | `/fetch <url>` | 自动抓取 |
| Agent | `/fetch:youtube <url>` | YouTube |
| CLI | `fetch bilibili <url>` | Bilibili 专用 |
| CLI | `fetch <bilibili-url>` | 自动识别 B 站 |
| Agent | `/fetch:bilibili <url>` | Bilibili |

完整命令设计见 [references/commands.md](references/commands.md)。

## CLI 示例

```bash
fetch "https://www.youtube.com/watch?v=VIDEO_ID" --content
fetch youtube VIDEO_ID --json -o
fetch youtube VIDEO_ID --json -o data/fetches/
fetch youtube VIDEO_ID --download --output-dir data/ytdlp-downloads
fetch bilibili BV1ckKZ6HE9J --json -o data/fetches/
fetch bilibili BV1ckKZ6HE9J --download --output-dir data/ytdlp-downloads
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

## Cookies 与自愈（Agent 必读）

| 环境 | 行为 |
|------|------|
| 本地 Mac | **自动** `--cookies-from-browser chrome`（YouTube / Bilibili 均适用） |
| Docker / 无浏览器 | 自动 export 到 `data/youtube_cookies.txt` 或 `data/bilibili_cookies.txt` |
| YouTube 自动字幕 | 依赖 `bgutil-ytdlp-pot-provider`（PO token）；缺失时 fetch / Agent **自动 pip 安装** |
| 用户显式设 `YOUTUBE_YTDLP_COOKIES_FILE` | 仅用 cookies 文件（服务器场景） |

**禁止**让用户手动：配置 `.env`、运行 export 脚本、理解 yt-dlp / PO token 机制。

若 `cookies_user_action` 非空：
- 含 `PO token` → Agent 执行 `pip install -U bgutil-ytdlp-pot-provider yt-dlp` → 再 fetch
- 含 cookies / 登录 → Agent 重试 → 最后才请用户刷新站点登录

## 故障排查

| 现象 | Agent 处理 |
|------|-----------|
| 有简介无字幕 / `PO token` | **先** `pip install -U bgutil-ytdlp-pot-provider yt-dlp` 再 fetch；不要当成 cookies |
| 有简介无字幕 / `cookies_user_action`（无 PO 字样） | 自动重试；仍失败 → 请用户 Chrome **刷新** 对应站点登录 → 你再 fetch |
| B 站 `HTTP 412` / 仅弹幕无 CC | 同上，需有效 B 站登录 cookies |
| `Sign in to confirm you're not a bot` | 同上，不要叫用户跑脚本 |
| `n challenge solving failed` | 确认 Node 已安装（`YOUTUBE_YTDLP_JS_RUNTIME=node`） |
| 无字幕 | 视频可能真无字幕轨；可设 `YOUTUBE_TRANSCRIPT_LANGUAGES` |
| yt-dlp 过旧 | `pip install -U yt-dlp bgutil-ytdlp-pot-provider` |

## 参考

- 安装引导：[references/install.md](references/install.md)
- 命令体系：[references/commands.md](references/commands.md)
- YouTube / yt-dlp 细节：[references/youtube.md](references/youtube.md)
- Bilibili / yt-dlp 细节：[references/bilibili.md](references/bilibili.md)
- 多 Agent 安装：[references/agents.md](references/agents.md)
