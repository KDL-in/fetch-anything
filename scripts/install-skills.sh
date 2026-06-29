#!/usr/bin/env bash
# 将 skills/ 链接到各 Agent 的发现目录
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILLS_SRC="${ROOT}/skills"
MODE="project"
SKILL_NAME=""
INTERACTIVE=false
declare -a SELECTED_AGENTS=()
LINKED_COUNT=0
SKIP_COUNT=0
DEFAULT_SKILL_NAME="fetch-anything"

# 支持的 Agent（canonical id）
ALL_AGENTS=(cursor claude opencode codex codebuddy copilot)

usage() {
  cat <<'EOF'
Usage: install-skills.sh [OPTIONS]

将 fetch-anything skill 链接到 Agent 的发现目录。

Options:
  --global              安装到用户主目录（默认：当前项目）
  --agent NAME          只安装到指定 Agent（可重复）
  --skill NAME          只链接指定 skill（默认 fetch-anything）
  --interactive, -i     交互式选择 Agent 与安装范围
  --list-agents         列出支持的 Agent
  -h, --help            显示帮助

Agent 名称（--agent）:
  cursor          Cursor
  claude          Claude Code（别名：claude-code）
  opencode        OpenCode
  codex           Codex CLI（别名：agents）
  codebuddy       CodeBuddy
  copilot         GitHub Copilot（别名：github-copilot）

Examples:
  ./scripts/install-skills.sh
  ./scripts/install-skills.sh --agent cursor --agent claude
  ./scripts/install-skills.sh --global --agent cursor
  ./scripts/install-skills.sh --interactive
  ./scripts/install-skills.sh --list-agents
EOF
}

normalize_agent() {
  case "$1" in
    cursor) echo "cursor" ;;
    claude|claude-code) echo "claude" ;;
    opencode) echo "opencode" ;;
    codex|agents) echo "codex" ;;
    codebuddy) echo "codebuddy" ;;
    copilot|github-copilot) echo "copilot" ;;
    *) echo "" ;;
  esac
}

agent_label() {
  case "$1" in
    cursor) echo "Cursor" ;;
    claude) echo "Claude Code" ;;
    opencode) echo "OpenCode" ;;
    codex) echo "Codex CLI" ;;
    codebuddy) echo "CodeBuddy" ;;
    copilot) echo "GitHub Copilot" ;;
    *) echo "$1" ;;
  esac
}

agent_project_parent() {
  case "$1" in
    cursor) echo "${ROOT}/.cursor" ;;
    claude) echo "${ROOT}/.claude" ;;
    opencode) echo "${ROOT}/.opencode" ;;
    codex) echo "${ROOT}/.agents" ;;
    codebuddy) echo "${ROOT}/.codebuddy" ;;
    copilot) echo "${ROOT}/.github" ;;
    *) return 1 ;;
  esac
}

agent_global_parent() {
  case "$1" in
    cursor) echo "${HOME}/.cursor" ;;
    claude) echo "${HOME}/.claude" ;;
    opencode) echo "${HOME}/.config/opencode" ;;
    codex) echo "${HOME}/.agents" ;;
    codebuddy) echo "${HOME}/.codebuddy" ;;
    copilot) echo "" ;;
    *) return 1 ;;
  esac
}

list_agents() {
  echo "Supported agents:"
  for agent in "${ALL_AGENTS[@]}"; do
    local project_dir global_dir
    project_dir="$(agent_project_parent "${agent}")"
    global_dir="$(agent_global_parent "${agent}")"
    printf "  %-10s  %s\n" "${agent}" "$(agent_label "${agent}")"
    printf "             project: %s\n" "${project_dir}"
    if [[ -n "${global_dir}" ]]; then
      printf "             global:  %s\n" "${global_dir}"
    else
      printf "             global:  (project only)\n"
    fi
  done
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --global) MODE="global"; shift ;;
    --agent)
      local_agent="$(normalize_agent "${2:-}")"
      if [[ -z "${local_agent}" ]]; then
        echo "ERROR: unknown agent: ${2:-}" >&2
        echo "Run with --list-agents to see supported values." >&2
        exit 1
      fi
      SELECTED_AGENTS+=("${local_agent}")
      shift 2
      ;;
    --skill) SKILL_NAME="${2:-}"; shift 2 ;;
    --interactive|-i) INTERACTIVE=true; shift ;;
    --list-agents) list_agents; exit 0 ;;
    -h|--help) usage; exit 0 ;;
    --skills-only|--commands-only)
      echo "WARN: $1 is deprecated (install only links skills now)" >&2
      shift
      ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

relpath() {
  python3 -c "import os,sys; print(os.path.relpath(sys.argv[1], sys.argv[2]))" "$1" "$2"
}

link_path() {
  local parent="$1"
  local subdir="$2"
  local target="$3"
  local link_path="${parent}/${subdir}"

  if [[ ! -e "${target}" ]]; then
    echo "ERROR: target not found: ${target}" >&2
    return 1
  fi

  mkdir -p "${parent}"
  if [[ -e "${link_path}" && ! -L "${link_path}" ]]; then
    echo "SKIP ${link_path} exists and is not a symlink"
    SKIP_COUNT=$((SKIP_COUNT + 1))
    return 0
  fi
  rm -f "${link_path}"

  if [[ "${MODE}" == "project" ]]; then
    local rel
    rel="$(relpath "${target}" "${parent}")"
    ln -sfn "${rel}" "${link_path}"
    echo "LINK ${link_path} -> ${rel}"
  else
    ln -sfn "${target}" "${link_path}"
    echo "LINK ${link_path} -> ${target}"
  fi
  LINKED_COUNT=$((LINKED_COUNT + 1))
}

link_skills() {
  local parent="$1"
  local skills_dir="${parent}/skills"
  local skill_name="${SKILL_NAME:-${DEFAULT_SKILL_NAME}}"

  if [[ -e "${skills_dir}" && ! -L "${skills_dir}" ]]; then
    link_path "${skills_dir}" "${skill_name}" "${SKILLS_SRC}/${skill_name}"
    return
  fi

  if [[ -n "${SKILL_NAME}" ]]; then
    mkdir -p "${skills_dir}"
    link_path "${skills_dir}" "${SKILL_NAME}" "${SKILLS_SRC}/${SKILL_NAME}"
  else
    link_path "${parent}" "skills" "${SKILLS_SRC}"
  fi
}

prompt_interactive() {
  echo ""
  echo "==> fetch-anything 安装向导"
  echo ""
  echo "选择安装范围："
  echo "  1) 当前项目（推荐，仅在本仓库生效）"
  echo "  2) 全局（~/.cursor、~/.claude 等，所有项目可用）"
  read -r -p "请输入 1 或 2 [1]: " scope_choice
  case "${scope_choice:-1}" in
    2) MODE="global" ;;
    *) MODE="project" ;;
  esac

  echo ""
  echo "选择要安装的 Agent（空格分隔编号，输入 all 选择全部）："
  local i=1
  for agent in "${ALL_AGENTS[@]}"; do
    printf "  %d) %s (%s)\n" "${i}" "$(agent_label "${agent}")" "${agent}"
    ((i++)) || true
  done
  read -r -p "请选择 [all]: " agent_choice

  SELECTED_AGENTS=()
  if [[ -z "${agent_choice}" || "${agent_choice}" == "all" || "${agent_choice}" == "a" ]]; then
    SELECTED_AGENTS=("${ALL_AGENTS[@]}")
  else
    for num in ${agent_choice}; do
      if [[ "${num}" =~ ^[0-9]+$ ]] && (( num >= 1 && num <= ${#ALL_AGENTS[@]} )); then
        SELECTED_AGENTS+=("${ALL_AGENTS[$((num - 1))]}")
      else
        local normalized
        normalized="$(normalize_agent "${num}")"
        if [[ -n "${normalized}" ]]; then
          SELECTED_AGENTS+=("${normalized}")
        else
          echo "WARN: 忽略无效选项: ${num}" >&2
        fi
      fi
    done
  fi

  if [[ ${#SELECTED_AGENTS[@]} -eq 0 ]]; then
    echo "ERROR: 未选择任何 Agent" >&2
    exit 1
  fi

  echo ""
  echo "将安装到: ${SELECTED_AGENTS[*]} (${MODE})"
  read -r -p "确认？[Y/n]: " confirm
  if [[ "${confirm}" =~ ^[Nn] ]]; then
    echo "已取消。"
    exit 0
  fi
}

if [[ "${INTERACTIVE}" == true ]]; then
  prompt_interactive
fi

if [[ ${#SELECTED_AGENTS[@]} -eq 0 ]]; then
  SELECTED_AGENTS=("${ALL_AGENTS[@]}")
fi

installed=0
skipped=0
failed=0

for agent in "${SELECTED_AGENTS[@]}"; do
  if [[ "${MODE}" == "project" ]]; then
    parent="$(agent_project_parent "${agent}")" || continue
  else
    parent="$(agent_global_parent "${agent}")" || continue
    if [[ -z "${parent}" ]]; then
      echo "SKIP $(agent_label "${agent}") — 不支持全局安装，请在本项目内使用"
      skipped=$((skipped + 1))
      continue
    fi
  fi
  echo ""
  echo "==> $(agent_label "${agent}") (${agent})"
  before_linked="${LINKED_COUNT}"
  link_skills "${parent}"
  if [[ "${LINKED_COUNT}" -gt "${before_linked}" ]]; then
    installed=$((installed + 1))
  else
    failed=$((failed + 1))
  fi
done

echo ""
if [[ "${installed}" -gt 0 ]]; then
  if [[ "${MODE}" == "project" ]]; then
    echo "==> 完成：已在当前项目为 ${installed} 个 Agent 创建链接。"
  else
    echo "==> 完成：已全局安装到 ${installed} 个 Agent（共 ${LINKED_COUNT} 个链接）。重启 Agent 以加载 skill。"
  fi
fi
if [[ "${skipped}" -gt 0 ]]; then
  echo "    跳过 ${skipped} 个（不支持全局安装）。"
fi
if [[ "${failed}" -gt 0 ]]; then
  echo "WARN ${failed} 个 Agent 未能创建任何链接，请检查上方 SKIP 提示。" >&2
fi
if [[ "${installed}" -eq 0 && "${skipped}" -eq 0 ]]; then
  echo "ERROR: 未成功安装到任何 Agent。" >&2
  exit 1
fi
echo ""
echo "下一步："
echo "  1. pip install -e \".[dev]\"     # 安装 Python 包与 yt-dlp"
echo "  2. cp .env.example .env          # 配置 YouTube cookies"
echo "  3. skills/fetch-anything/scripts/check-env.sh   # 验证环境"
