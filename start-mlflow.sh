#!/bin/bash
set -eu
cd "$(dirname "$0")"
umask 077
data="${FRAMEPICK_DATA:-$PWD/.local}"
port="${FRAMEPICK_TRACKING_PORT:-4807}"
if [ ! -x .venv/bin/mlflow ]; then echo "먼저 ./setup.sh를 실행하세요."; exit 1; fi
mkdir -p "$data/mlflow/artifacts"
data="$(cd "$data" && pwd -P)"
export MLFLOW_DISABLE_TELEMETRY=true MLFLOW_DISABLE_AGENT_HINT=1 DO_NOT_TRACK=1
exec .venv/bin/mlflow server --host 127.0.0.1 --port "$port" --workers 1 \
  --backend-store-uri "sqlite:///$data/mlflow/experiments.db" \
  --default-artifact-root "file://$data/mlflow/artifacts" --no-serve-artifacts \
  --allowed-hosts "127.0.0.1:$port,localhost:$port" --cors-allowed-origins "http://127.0.0.1:$port,http://localhost:$port"
