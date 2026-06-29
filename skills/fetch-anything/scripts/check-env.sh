#!/usr/bin/env bash
# 检查 fetch-anything YouTube 抓取环境是否就绪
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

if [[ -f data/youtube_cookies.txt ]] && grep -qE '^\.youtube\.com|^youtube\.com' data/youtube_cookies.txt; then
  echo "OK   data/youtube_cookies.txt has .youtube.com entries"
elif [[ -n "${YOUTUBE_YTDLP_COOKIES_BROWSER:-}" ]]; then
  echo "OK   YOUTUBE_YTDLP_COOKIES_BROWSER=${YOUTUBE_YTDLP_COOKIES_BROWSER}"
else
  echo "WARN no cookies configured (set YOUTUBE_YTDLP_COOKIES_BROWSER or run scripts/export_youtube_cookies.sh)"
fi

python3 -c "from fetch_anything.youtube.ytdlp import ytdlp_availability_note; print(ytdlp_availability_note())"

echo ""
echo "提示：若抓取有简介但无字幕，请重新打开 Chrome 访问 https://www.youtube.com 并登录，"
echo "      然后在 .env 中设置 YOUTUBE_YTDLP_COOKIES_BROWSER=chrome"

if [[ "${ok}" == true ]]; then
  exit 0
fi
exit 1
