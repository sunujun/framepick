#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))'; then
  echo "Python 3.12 이상이 필요합니다. Python 3.13에서 확인했습니다." >&2
  exit 1
fi
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
