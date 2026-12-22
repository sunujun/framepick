#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
if [ ! -x .venv/bin/python ]; then
  echo "먼저 ./setup.sh 를 실행하세요." >&2
  exit 1
fi
exec .venv/bin/python setup_vl.py
