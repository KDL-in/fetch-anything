# 多 Agent 安装参考

本 skill 遵循 [Agent Skills 开放标准](https://agentskills.io/specification)。**单一来源**在仓库 `skills/` 目录，各 Agent 通过 symlink 或安装脚本发现。

## 目录约定

| Agent | 项目级路径 | 全局路径 |
|-------|-----------|----------|
| **Agent Skills 标准** | `.agents/skills/` | `~/.agents/skills/` |
| **Cursor** | `.cursor/skills/` | `~/.cursor/skills/` |
| **Claude Code** | `.claude/skills/` | `~/.claude/skills/` |
| **OpenCode** | `.opencode/skills/` | `~/.config/opencode/skills/` |
| **Codex** | `.agents/skills/` | `~/.agents/skills/` |
| **CodeBuddy** | `.codebuddy/skills/` | `~/.codebuddy/skills/` |
| **GitHub Copilot** | `.github/skills/` | — |

OpenCode 同时兼容 `.claude/skills/` 与 `.agents/skills/`。Cursor 也兼容 `.claude/skills/` 与 `.codex/skills/`。

## 本仓库布局

```
fetch-anything/
├── skills/                    # Skill 源（自动发现）
├── .agents/skills  -> ../skills
├── .claude/skills  -> ../skills
├── .cursor/skills  -> ../skills
...
```

克隆本仓库后，运行安装脚本即可为指定 Agent 创建 symlink：

```bash
./scripts/install-skills.sh --interactive              # 交互式选择 Agent
./scripts/install-skills.sh --agent cursor             # 只装 Cursor
./scripts/install-skills.sh --agent claude --global   # 全局安装 Claude Code
./scripts/install-skills.sh --list-agents             # 查看支持的 Agent
```

完整安装步骤见 [install.md](install.md)。

## 安装到其他项目

### 方式 A — 子模块 + 安装脚本（推荐）

```bash
git submodule add <repo-url> vendor/fetch-anything
cd vendor/fetch-anything && pip install -e ".[dev]"
./scripts/install-skills.sh --agent cursor
```

### 方式 B — 全局安装

```bash
./scripts/install-skills.sh --global --agent cursor
```

将 skill 链接到 `~/.cursor/skills/`、`~/.claude/skills/` 等。GitHub Copilot 仅支持项目级。

### 方式 C — skills CLI（生态工具）

```bash
npx skills add <owner>/fetch-anything
```

## 验证

| Agent | 验证命令 |
|-------|----------|
| OpenCode | `opencode debug skill` |
| CodeBuddy | `/skills` |
| Cursor | Customize → Rules → 查看 Skills |
| Claude Code | `/skills` 或检查 skill 是否出现在列表 |

## 编写新 skill 时注意

1. `name` 必须与目录名一致（`fetch-anything`）
2. `SKILL.md` 保持精简（<500 行），细节放 `references/`
3. 可执行脚本放 `scripts/`，运行时脚本放仓库根 `scripts/`
4. 不要复制多份 SKILL.md；用 symlink 保持单一来源
