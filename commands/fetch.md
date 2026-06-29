---
description: Fetch content from a URL (auto-detect YouTube, X, web). Usage: /fetch <url>
argument-hint: <url>
---

抓取 `$ARGUMENTS` 的内容。先读取 skill `fetch-anything`（`skills/fetch-anything/SKILL.md`），再执行：

1. 识别来源：`fetch detect "$ARGUMENTS"`
2. 若来源为 `youtube` 且未指定选项，默认抓取简介 + 字幕
3. 执行：`fetch "$ARGUMENTS" --content` 或 `fetch "$ARGUMENTS" --json -o` 保存到当前目录
4. 将输出呈现给用户；若需结构化数据，改用 `--json`
5. 失败时检查 cookies 与环境：`skills/fetch-anything/scripts/check-env.sh`

若来源为 `planned`（x、url），告知用户尚未实现并展示 `fetch list`。
