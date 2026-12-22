#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
if [ ! -x .venv/bin/python ]; then echo "먼저 ./setup.sh 를 실행하세요." >&2;exit 1;fi
exec .venv/bin/python -m uvicorn server:app --host 127.0.0.1 --port "${FRAMEPICK_PORT:-4699}" --no-access-log
