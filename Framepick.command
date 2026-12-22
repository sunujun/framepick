#!/bin/bash
set -eu
cd "$(dirname "$0")"
port="${FRAMEPICK_PORT:-4699}"
if ! [[ "$port" =~ ^[1-9][0-9]{0,4}$ ]] || [ "$port" -gt 65535 ]; then
  echo "FRAMEPICK_PORT를 1~65535 중에서 선택하세요." >&2
  exit 1
fi
url="http://127.0.0.1:$port"
ready(){
  /usr/bin/curl --noproxy '*' -fsS --max-time 2 "$url/" 2>/dev/null | grep -q '<title>Framepick'
}
if ready; then /usr/bin/open "$url/";exit 0;fi
(
  for attempt in {1..36}; do
    if ready; then /usr/bin/open "$url/";exit 0;fi
    sleep .35
  done
) &
exec ./start.sh
