---
description: Fetch generic web page content (planned). Usage: /fetch:url <url>
argument-hint: <https-url>
---

抓取网页 `$ARGUMENTS` 的正文（计划中）。

当前先检测：

```bash
fetch detect "$ARGUMENTS"
```

若 `fetch url` 尚未实现，告知用户该来源 status 为 planned，并建议使用 `fetch youtube` 或等待后续版本。
