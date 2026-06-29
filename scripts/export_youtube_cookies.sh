#!/usr/bin/env bash
# 从本机 Chrome 导出 YouTube cookies，供 yt-dlp 使用。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${ROOT}/data/youtube_cookies.txt"
BROWSER="${YOUTUBE_COOKIE_BROWSER:-chrome}"
PROBE_URL="${1:-}"

mkdir -p "${ROOT}/data"

echo "==> Exporting cookies from ${BROWSER} to ${OUT}"

set +e
python -m yt_dlp --cookies-from-browser "${BROWSER}" --cookies "${OUT}"
set -e

if [[ ! -f "${OUT}" ]]; then
  echo "ERROR: 未生成 cookies 文件 ${OUT}" >&2
  exit 1
fi

if ! grep -qE '^\.youtube\.com|^youtube\.com' "${OUT}"; then
  echo "ERROR: 导出文件中没有 .youtube.com cookie。" >&2
  echo "请先在 Chrome 打开 youtube.com 并登录，再重新运行本脚本。" >&2
  exit 1
fi

YT_COUNT="$(grep -cE '^\.youtube\.com|^youtube\.com' "${OUT}" || true)"
echo "==> 已写入 ${YT_COUNT} 条 YouTube cookie"

if [[ -n "${PROBE_URL}" ]]; then
  echo "==> 可选冒烟：${PROBE_URL}"
  python -m yt_dlp \
    --no-warnings \
    --cookies "${OUT}" \
    --js-runtimes node \
    --remote-components ejs:github \
    --skip-download \
    --ignore-no-formats-error \
    --write-auto-sub --write-sub \
    --sub-langs en \
    --convert-subs srt \
    -o "/tmp/yt-cookie-probe-%(id)s.%(ext)s" \
    "${PROBE_URL}"
fi

echo "==> Done. 本地 Mac 推荐在 .env 中设置："
echo "YOUTUBE_YTDLP_COOKIES_BROWSER=chrome"
echo ""
echo "若 cookies 失效，请重新打开 ${BROWSER} 并访问 https://www.youtube.com 后重试。"
