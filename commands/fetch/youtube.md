---
description: Fetch YouTube video description and subtitles. Usage: /fetch:youtube <url>
argument-hint: <youtube-url-or-id>
---

抓取 YouTube 视频 `$ARGUMENTS`（简介 + 字幕，默认不下载视频）。先读 `skills/fetch-anything/SKILL.md`。

```bash
fetch youtube "$ARGUMENTS" --json -o data/fetches/
```

需要正文：`--content`。需要下载：加 `--download --output-dir data/ytdlp-downloads`。

**失败自愈（Agent 自动做，不要叫用户配 .env）：**

1. 再跑一次同一条 `fetch`
2. 有简介无字幕 / `PO token`：`pip install -U bgutil-ytdlp-pot-provider yt-dlp` 后再 fetch
3. `n challenge`：确认 Node 已安装
4. 仍失败：请用户在 Chrome 打开 youtube.com 并登录，**你再** fetch
