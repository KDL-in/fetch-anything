# fetch-anything

**从带反爬的互联网来源抓取内容的 Agent Skill 与 Python 包。当前支持 YouTube；后续扩展 X/Twitter 等。**

[![Agent Skills](https://img.shields.io/badge/Agent_Skills-compatible-blue)](https://agentskills.io)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

`fetch-anything` 把 YouTube 等难抓来源封装成可复用的 [Agent Skills](https://agentskills.io) skill。你的编码 Agent 读取 skill 后，通过 CLI 获取视频简介、字幕，并按需下载媒体文件。

## 能做什么

| 能力 | 默认 | 说明 |
|------|------|------|
| **简介** | ✅ | yt-dlp 元数据 |
| **字幕** | ✅ | 多语言 transcript |
| **下载视频** | ❌ | 显式开启 |

完整 skill 规范见 [skills/fetch-anything/SKILL.md](skills/fetch-anything/SKILL.md)。

## 安装

### 方式 A — 交互式安装（推荐）

克隆仓库后，运行安装向导，按提示选择 Agent 与安装范围：

```bash
git clone <repo-url> fetch-anything && cd fetch-anything
pip install -e ".[dev]"
./scripts/install-skills.sh --interactive
```

向导会询问：

1. **安装范围** — 仅当前项目，或全局（`~/.cursor`、`~/.claude` 等）
2. **目标 Agent** — Cursor、Claude Code、OpenCode、Codex、CodeBuddy、GitHub Copilot

### 方式 B — 指定 Agent

```bash
# 只装到 Cursor 和 Claude Code（当前项目）
./scripts/install-skills.sh --agent cursor --agent claude

# 全局安装到 Cursor
./scripts/install-skills.sh --global --agent cursor

# 查看支持的 Agent 列表
./scripts/install-skills.sh --list-agents
```

### 方式 C — 安装到所有 Agent

```bash
./scripts/install-skills.sh              # 当前项目，全部 Agent
./scripts/install-skills.sh --global     # 全局，全部 Agent（Copilot 仅项目级）
```

### 方式 D — 生态工具

若目标项目只需 skill 文件、不需要完整 Python 包：

```bash
npx skills add <owner>/fetch-anything
```

### 方式 E — 作为子模块引入其他项目

```bash
git submodule add <repo-url> vendor/fetch-anything
cd vendor/fetch-anything && pip install -e ".[dev]"
./scripts/install-skills.sh --agent cursor
```

## 快速开始

### 1. 配置环境

```bash
cp .env.example .env
# 本地 Mac 可设 YOUTUBE_YTDLP_COOKIES_BROWSER=chrome
# 或运行 scripts/export_youtube_cookies.sh 导出 cookies
```

验证：

```bash
skills/fetch-anything/scripts/check-env.sh
```

### 2. 用 Agent 抓取

在已安装 skill 的 Agent 中：

> 抓取这个 YouTube 视频的字幕：https://www.youtube.com/watch?v=VIDEO_ID

### 3. 用 CLI 抓取

```bash
fetch "https://www.youtube.com/watch?v=VIDEO_ID" --content
fetch youtube VIDEO_ID --json -o data/fetches/
```

## 工具兼容性

本 skill 遵循 [agentskills.io](https://agentskills.io) 开放标准：

| 工具 | 安装命令 |
|------|----------|
| **Cursor** | `./scripts/install-skills.sh --agent cursor` |
| **Claude Code** | `./scripts/install-skills.sh --agent claude` |
| **OpenCode** | `./scripts/install-skills.sh --agent opencode` |
| **Codex CLI** | `./scripts/install-skills.sh --agent codex` |
| **CodeBuddy** | `./scripts/install-skills.sh --agent codebuddy` |
| **GitHub Copilot** | `./scripts/install-skills.sh --agent copilot` |
| **全部 Agent** | `./scripts/install-skills.sh --interactive` |

全局安装加 `--global`。详细路径约定见 [skills/fetch-anything/references/agents.md](skills/fetch-anything/references/agents.md)。

## 目录结构

```text
fetch-anything/
├── skills/fetch-anything/   ← Skill 源（SKILL.md、references/）
├── src/fetch_anything/      ← Python 包
├── scripts/
│   └── install-skills.sh    ← Agent 安装脚本
└── .cursor/skills -> ../skills   ← 项目级 symlink 示例
```

## 常见问题

### 安装后 Agent 找不到 skill？

- 项目级安装：用 Agent 打开**本仓库根目录**
- 全局安装：重启 Agent，或运行 `./scripts/install-skills.sh --global --agent <name>`
- Cursor：Settings → Rules → 查看 Skills 列表

### `Sign in to confirm you're not a bot`？

配置 YouTube cookies，见 `.env.example` 与 `scripts/export_youtube_cookies.sh`。

### 只需要 skill，不需要 Python 包？

可以用 `npx skills add`，但 YouTube 抓取仍依赖本仓库的 `fetch` CLI 与 yt-dlp，建议完整安装。

## 开发

```bash
pip install -e ".[dev]"
pytest
```

Agent 开发指引见 [AGENTS.md](AGENTS.md)。

## License

MIT
