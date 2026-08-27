#!/usr/bin/env bash
# 检查 fetch-anything YouTube / Bilibili 抓取环境是否就绪
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
cd "${ROOT}"

ok=true

check() {
  if "$@"; then
    echo "OK   $*"
  else
    echo "FAIL $*"
    ok=false
  fi
}

check command -v python3
check python3 -c "import fetch_anything"
check command -v node
check python3 -m yt_dlp --version

if python3 -c "import importlib.metadata as m; m.version('bgutil-ytdlp-pot-provider')" 2>/dev/null; then
  echo "OK   bgutil-ytdlp-pot-provider installed"
else
  echo "WARN bgutil-ytdlp-pot-provider missing (YouTube auto-captions may fail)"
  echo "     fix: pip install -U bgutil-ytdlp-pot-provider yt-dlp"
fi

if [[ -f data/youtube_cookies.txt ]] && grep -qE '^\.youtube\.com|^youtube\.com' data/youtube_cookies.txt; then
  echo "OK   data/youtube_cookies.txt has .youtube.com entries"
elif [[ -n "${YOUTUBE_YTDLP_COOKIES_BROWSER:-}" ]]; then
  echo "OK   YOUTUBE_YTDLP_COOKIES_BROWSER=${YOUTUBE_YTDLP_COOKIES_BROWSER}"
else
  echo "OK   local Mac: fetch will use Chrome cookies automatically"
fi

python3 -c "from fetch_anything.youtube.ytdlp import ytdlp_availability_note; print(ytdlp_availability_note())" 2>/dev/null || true

echo ""
echo "自愈提示："
echo "  - YouTube 有简介无字幕：pip install -U bgutil-ytdlp-pot-provider yt-dlp 后重试 fetch"
echo "  - cookies / bot：在 Chrome 打开 youtube.com 或 bilibili.com 并登录后重试"

if [[ "${ok}" == true ]]; then
  exit 0
fi
exit 1
