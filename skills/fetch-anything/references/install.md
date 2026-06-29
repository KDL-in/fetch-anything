# 安装引导

将 `fetch-anything` skill 安装到指定 Agent，并配置 Python 运行时。

## 前置条件

- Python 3.11+
- Node.js（yt-dlp 解 YouTube n-challenge）
- 网络访问

## 三步安装

### 1. 安装 Python 包

在仓库根目录：

```bash
pip install -e ".[dev]"
```

这会安装 `fetch` CLI、yt-dlp 与依赖。

### 2. 链接 Skill 到 Agent

**交互式（推荐新手）：**

```bash
./scripts/install-skills.sh --interactive
```

按提示选择安装范围与目标 Agent。

**指定 Agent：**

```bash
# 当前项目，只装 Cursor
./scripts/install-skills.sh --agent cursor

# 多个 Agent
./scripts/install-skills.sh --agent cursor --agent claude --agent opencode

# 全局安装（所有项目可用）
./scripts/install-skills.sh --global --agent cursor
```

**查看支持的 Agent：**

```bash
./scripts/install-skills.sh --list-agents
```

| `--agent` 值 | 工具 | 项目级路径 | 全局路径 |
|--------------|------|-----------|----------|
| `cursor` | Cursor | `.cursor/` | `~/.cursor/` |
| `claude` | Claude Code | `.claude/` | `~/.claude/` |
| `opencode` | OpenCode | `.opencode/` | `~/.config/opencode/` |
| `codex` | Codex CLI | `.agents/` | `~/.agents/` |
| `codebuddy` | CodeBuddy | `.codebuddy/` | `~/.codebuddy/` |
| `copilot` | GitHub Copilot | `.github/` | 仅项目级 |

别名：`claude-code` → `claude`，`github-copilot` → `copilot`，`agents` → `codex`。

### 3. 配置 YouTube Cookies

**本地 Mac：无需任何配置。** `fetch` 会自动使用 Chrome cookies。

**Docker / 服务器**（无浏览器）才需要在 `.env` 中设置：

```bash
YOUTUBE_YTDLP_COOKIES_FILE=data/youtube_cookies.txt
```

Agent 应自动运行 `scripts/export_youtube_cookies.sh`，不要要求用户手动操作。

验证环境（可选）：

```bash
skills/fetch-anything/scripts/check-env.sh
```

## 验证安装

| Agent | 如何确认 |
|-------|----------|
| Cursor | Settings → Rules → Skills 中出现 `fetch-anything` |
| Claude Code | `/skills` 或 skill 列表 |
| OpenCode | `opencode debug skill` |
| CodeBuddy | `/skills` |

试用 CLI：

```bash
fetch youtube VIDEO_ID --content
```

## 安装到其他项目

### 子模块 + 指定 Agent

```bash
git submodule add <repo-url> vendor/fetch-anything
cd vendor/fetch-anything
pip install -e ".[dev]"
./scripts/install-skills.sh --agent cursor
```

### 仅复制 skill 文件（不推荐）

若只需 SKILL.md 而无 Python 运行时，可手动 symlink：

```bash
ln -sfn /path/to/fetch-anything/skills/fetch-anything .cursor/skills/fetch-anything
```

YouTube 抓取仍需要 `pip install -e .` 与 cookies 配置。

### 生态 CLI

```bash
npx skills add <owner>/fetch-anything
```

适用于只需 skill 发现、目标仓库另有 Python 环境的场景。

## 故障排查

| 现象 | 处理 |
|------|------|
| Agent 看不到 skill | 确认打开的是安装了 symlink 的项目根目录；全局安装后重启 Agent |
| 全局安装 SKIP | 若 `~/.claude/skills` 等已是真实目录，脚本会自动链接 `fetch-anything` 子目录，无需手动处理 |
| `command not found: fetch` | 运行 `pip install -e ".[dev]"` |
| Copilot 全局安装被跳过 | GitHub Copilot 仅支持项目级 `.github/skills/` |

更多 Agent 路径细节见 [agents.md](agents.md)。
