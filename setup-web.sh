#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="$PATH:/opt/homebrew/opt/node@22/bin:/opt/homebrew/bin:/usr/local/bin"
if ! command -v npm >/dev/null || ! node -e 'let [a,b]=process.versions.node.split(".").map(Number); process.exit(a>22 || a===22 && b>=13?0:1)'; then
  echo "웹 검사에는 Node.js 22.13 이상과 npm이 필요합니다." >&2
  exit 1
fi
npm ci --ignore-scripts --no-audit --no-fund
npm run browser
echo "Framepick을 다시 실행한 뒤 웹 검사를 여세요."
