---
description: Fetch content from a URL (auto-detect YouTube, Bilibili, X, web). Usage: /fetch <url>
argument-hint: <url>
---

抓取 `$ARGUMENTS` 的内容。先读取 skill `fetch-anything`（`skills/fetch-anything/SKILL.md`），再执行：

1. 识别来源：`fetch detect "$ARGUMENTS"`
2. 执行：`fetch "$ARGUMENTS" --json -o data/fetches/`（或 `--content`）
3. **失败自愈（禁止甩锅）**：
   - 立刻再跑一次同一条 `fetch`
   - YouTube 有简介无字幕 / 文案含 `PO token`：执行 `pip install -U bgutil-ytdlp-pot-provider yt-dlp`，再 `fetch`
   - 仍失败：确认 `node -v`；最后才请用户在 Chrome 刷新 youtube.com / bilibili.com 登录后由你再 fetch
4. 将输出呈现给用户

若来源为 `planned`（x、url），告知用户尚未实现并展示 `fetch list`。
