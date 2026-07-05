# Agent 指引

本仓库是 **fetch-anything**：从带反爬的互联网来源抓取内容的 skill 与 Python 包。

## Skill 发现

Skill 遵循 [Agent Skills 标准](https://agentskills.io/specification)，源文件在 `skills/fetch-anything/SKILL.md`。

各 Agent 通过项目级 symlink 自动发现（`.agents/skills`、`.cursor/skills`、`.claude/skills` 等指向 `skills/`）。

处理 YouTube 或 Bilibili 抓取任务前，**先读取** `skills/fetch-anything/SKILL.md`。

## 运行时依赖

```bash
pip install -e ".[dev]"
```

需要 Node.js 与 yt-dlp（随 pip 安装）。YouTube/Bilibili 反爬需 cookies，见 `.env.example`。

## 常用命令

```bash
fetch URL --content                # 自动识别来源
fetch youtube URL --json           # YouTube 结构化
fetch bilibili URL --json          # Bilibili 结构化
/fetch URL                         # Agent slash command
/fetch:youtube URL                 # Agent YouTube 专用
/fetch:bilibili URL                # Agent Bilibili 专用
./scripts/install-skills.sh        # 链接 skill 到各 Agent
```

## 安装到其他 Agent

```bash
./scripts/install-skills.sh --interactive           # 交互式选择 Agent
./scripts/install-skills.sh --agent cursor          # 指定 Agent
./scripts/install-skills.sh --global --agent claude # 全局安装
```

详见 [README.md](README.md) 与 `skills/fetch-anything/references/install.md`。
