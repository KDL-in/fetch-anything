---
description: Fetch YouTube video description and subtitles. Usage: /fetch:youtube <url>
argument-hint: <youtube-url-or-id>
---

抓取 YouTube 视频 `$ARGUMENTS`（简介 + 字幕，默认不下载视频）。

执行：

```bash
fetch youtube "$ARGUMENTS" --content
```

需要 JSON：`fetch youtube "$ARGUMENTS" --json`

需要下载视频：加 `--download --output-dir data/ytdlp-downloads`

cookies 问题：运行 `scripts/export_youtube_cookies.sh`，详见 `skills/fetch-anything/references/youtube.md`。
