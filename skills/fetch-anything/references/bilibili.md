# Bilibili（yt-dlp）

B 站抓取通过 yt-dlp BiliBili extractor，本地 Mac 默认 `--cookies-from-browser chrome`。

## 默认行为

| 项 | 说明 |
|----|------|
| 简介 | `--dump-single-json` |
| 字幕 | 默认 `ai-zh,zh-Hans,zh`（AI/CC 字幕） |
| Cookies | 本地 Chrome 自动；失效时提示用户刷新 bilibili.com 登录 |
| 视频下载 | `--download`，默认 1080P 以内 |

## CLI

```bash
fetch "https://www.bilibili.com/video/BVxxx"
fetch bilibili BVxxx --json -o data/fetches/
fetch bilibili BVxxx --download --output-dir data/ytdlp-downloads
```

## 环境变量

见 `.env.example` 中 `BILIBILI_*`。本地 Mac 通常无需配置。

## Cookies 失效

JSON 输出中 `cookies_user_action` 非空时：

1. Agent 先自动重试 `fetch`
2. 仍失败 → 请用户在 Chrome 打开 https://www.bilibili.com 并**刷新登录态**（大会员/已购课程需同一账号）
3. Agent 再次运行 `fetch`

Docker / 无浏览器：

```bash
./scripts/export_bilibili_cookies.sh
# 可选冒烟
./scripts/export_bilibili_cookies.sh "https://www.bilibili.com/video/BVxxx"
```

## 常见问题

| 现象 | 处理 |
|------|------|
| `HTTP 412 Precondition Failed` | 无有效 cookies；刷新 B 站登录 |
| 只有弹幕无 CC/AI 字幕 | 需登录；部分视频无 AI 字幕 |
| 1080P60 / 4K 不可用 | 需大会员；普通 1080P 通常可用 |

## Python API

```python
from fetch_anything.bilibili import fetch_bilibili, BilibiliFetchOptions

result = await fetch_bilibili("BV1ckKZ6HE9J")
result = await fetch_bilibili("BVxxx", BilibiliFetchOptions(download_video=True))
```
