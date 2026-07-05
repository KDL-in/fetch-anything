# /fetch:bilibili

抓取 Bilibili 视频：简介、AI/CC 字幕，可选下载视频。

```bash
fetch bilibili "$ARGUMENTS" --json -o data/fetches/
```

若输出 JSON 含 `cookies_user_action`，请提示用户在 Chrome **刷新** https://www.bilibili.com 登录后重试。
