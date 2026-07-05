# 命令体系

fetch-anything 使用 **两层命令**：CLI（终端）与 Agent slash command（各 IDE）。设计目标：一个入口 `fetch`，按来源扩展子命令。

## 总览

```
fetch                          CLI 主入口 / Agent /fetch
├── <url>                      自动识别来源（默认）
├── youtube <url>              YouTube
├── bilibili <url>             Bilibili
├── url <url>                  通用网页（planned）
├── x <url>                    X / Twitter（planned）
├── list                       列出支持的来源
└── detect <url>               仅识别来源
```

## CLI

安装后可用 `fetch`（`fetch-youtube` 为兼容别名）。

```bash
# 自动识别（推荐）
fetch "https://www.youtube.com/watch?v=VIDEO_ID"
fetch "https://youtu.be/VIDEO_ID"

# 显式来源
fetch youtube VIDEO_ID --content
fetch youtube VIDEO_ID --json
fetch youtube VIDEO_ID --download --output-dir data/ytdlp-downloads

fetch bilibili BV1ckKZ6HE9J --json -o data/fetches/
fetch bilibili BV1ckKZ6HE9J --download --output-dir data/ytdlp-downloads

# 元信息
fetch list
fetch detect "https://x.com/user/status/123"

# 全局输出选项（各子命令通用）
#   --json            结构化 JSON
#   --content         LLM 友好正文
#   -o, --output PATH 保存到文件或目录；-o 单独使用则保存到当前目录（自动命名）
#   --download        下载媒体（来源相关）
#   --no-description  跳过简介/元数据
#   --no-subtitles    跳过字幕/正文
#   --output-dir DIR  媒体下载目录

# 保存示例
fetch "URL" --json -o                          # ./VIDEO_ID.json
fetch "URL" --json -o data/fetches/            # data/fetches/VIDEO_ID.json
fetch "URL" --json -o data/fetches/out.json    # 指定文件名
fetch "URL" --content -o                       # ./VIDEO_ID.content.txt
```

### 来源状态

| source | 命令 | 状态 | 默认抓取 |
|--------|------|------|----------|
| `youtube` | `fetch youtube` / `fetch <yt-url>` | stable | 简介 + 字幕 |
| `bilibili` | `fetch bilibili` / `fetch <bili-url>` | stable | 简介 + AI/CC 字幕 |
| `url` | `fetch url` | planned | 正文 markdown |
| `x` | `fetch x` | planned | 推文 + 线程 |

## Agent Slash Commands

命令文件在仓库 `commands/`，通过 symlink 暴露给各 Agent：

| 文件 | 调用名 | 用途 |
|------|--------|------|
| `commands/fetch.md` | `/fetch` | 自动识别并抓取 `$ARGUMENTS` |
| `commands/fetch/youtube.md` | `/fetch:youtube` | 抓取 YouTube |
| `commands/fetch/bilibili.md` | `/fetch:bilibili` | 抓取 Bilibili |
| `commands/fetch/url.md` | `/fetch:url` | 通用网页（planned） |
| `commands/fetch/x.md` | `/fetch:x` | X/Twitter（planned） |
| `commands/fetch/list.md` | `/fetch:list` | 列出来源 |

OpenCode 额外支持 `!`command`` 注入 shell 输出；Claude Code 同样支持。

### 命名空间约定

子目录 `commands/fetch/` 在各 Agent 中映射为 `fetch:` 前缀（Claude Code、OpenCode 通用）。

新增来源时：

1. 在 `src/fetch_anything/registry.py` 注册 `SourceSpec`
2. 实现 `src/fetch_anything/<source>/` 抓取模块
3. 在 `fetch.py` 分发器接线
4. 添加 `commands/fetch/<source>.md`
5. 更新本文件与 `SKILL.md`

## Python API

```python
from fetch_anything.fetch import fetch, fetch_sync
from fetch_anything.types import FetchOptions

# 自动识别
result = await fetch("https://www.youtube.com/watch?v=VIDEO_ID")

# 显式来源
result = await fetch("VIDEO_ID", FetchOptions(download_media=True), source="youtube")
print(result.to_content())
```

## 与 Skill 的关系

| 类型 | 路径 | 触发 |
|------|------|------|
| Skill | `skills/fetch-anything/SKILL.md` | Agent 按 description 自动加载 |
| Command | `commands/fetch*.md` | 用户输入 `/fetch ...` |

Skill 教 Agent **怎么做**；Command 是用户 **一键触发** 的固定流程。两者共用同一套 CLI。
