# YouTube 抓取参考

## 模块结构

```
src/fetch_anything/youtube/
├── ytdlp.py       # yt-dlp 封装：下载、元数据、cookies
├── transcript.py  # 字幕多路回退
└── fetch.py       # 编排层：简介 + 字幕 + 可选视频
```

## 环境变量

| 变量 | 默认 | 说明 |
|------|------|------|
| `YOUTUBE_YTDLP_ENABLED` | `true` | 总开关 |
| `YOUTUBE_YTDLP_COOKIES_BROWSER` | 空 | 本地 Mac 推荐 `chrome`；失效时重新打开浏览器访问 YouTube |
| `YOUTUBE_YTDLP_COOKIES_FILE` | 空 | cookies 文件路径（服务器环境） |
| `YOUTUBE_YTDLP_JS_RUNTIME` | `node` | n-challenge 求解 |
| `YOUTUBE_YTDLP_TIMEOUT_SEC` | `90` | 单次超时（秒） |
| `YOUTUBE_YTDLP_DOWNLOAD_DIR` | `data/ytdlp-downloads` | 默认输出目录 |
| `YOUTUBE_TRANSCRIPT_LANGUAGES` | 空 | 留空=视频原始语言；指定时如 `zh-Hans,en` |
| `YOUTUBE_AUTO_EXPORT_COOKIES` | `true` | 宿主机自动从浏览器导出 |

## 字幕抓取优先级

1. **yt-dlp**（需 cookies + Node；自动字幕常需 **PO token** 插件 `bgutil-ytdlp-pot-provider`）
2. **youtube-transcript-api**
3. **watch 页解析** captionTracks

cookies / PO token 问题时，结果 JSON 的 `cookies_user_action` 会给出 **给 Agent 的修复指令**（自动重试 / pip 安装 / 最后才请用户登录）。

### PO token（有简介无字幕）

YouTube 对部分客户端的自动字幕强制 PO token。未安装插件时 yt-dlp 会提示类似：

`There are missing subtitles languages because a PO token was not provided`

处理（Agent / 代码自动做，勿甩给用户）：

```bash
pip install -U bgutil-ytdlp-pot-provider yt-dlp
fetch "https://www.youtube.com/watch?v=VIDEO_ID" --json -o data/fetches/
```

`fetch_youtube` 在拉字幕前会调用 `ensure_youtube_pot_provider()`；字幕失败时也会再尝试安装并重试。

## yt-dlp 维护

```bash
pip install -U yt-dlp bgutil-ytdlp-pot-provider
python -m yt_dlp --version
```

## 低层 API

```python
from pathlib import Path
from fetch_anything.youtube.ytdlp import (
    YtdlpDownloadOptions,
    download_sync,
    fetch_metadata_sync,
)

meta = fetch_metadata_sync("VIDEO_ID")
result = download_sync("VIDEO_ID", YtdlpDownloadOptions(download_video=False, download_subtitles=True))
```

## 后续规划

- X (Twitter) 抓取
- 视频内容分析（帧提取、ASR 等）
