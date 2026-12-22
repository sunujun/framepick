#!/bin/sh
# Install only the optional offline image encoder. The trained classifier is separate.
set -eu
cd "$(dirname "$0")"
umask 077
python=.venv/bin/python
if [ ! -x "$python" ]; then
    echo '먼저 ./setup.sh를 실행해 주세요.' >&2
    exit 1
fi
out=artifacts/sigdata
mkdir -p "$out"
tmp=$(mktemp -d "$out/.siglip-XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
if [ ! -d "$out/lib/mlx" ]; then
    if [ -e "$out/lib" ]; then
        echo "$out/lib 폴더에 기존 파일이 있어 자동 설치를 중단했습니다." >&2
        exit 1
    fi
    "$python" -m pip install --disable-pip-version-check --only-binary :all: --target "$tmp/lib" 'mlx==0.33.0'
    mv "$tmp/lib" "$out/lib"
fi
if [ ! -f "$out/model.safetensors" ]; then
    revision=7fd15f0689c79d79e38b1c2e2e2370a7bf2761ed
    curl --fail --location --retry 2 --proto '=https' --proto-redir '=https' \
        -o "$tmp/model.safetensors" \
        "https://huggingface.co/google/siglip-base-patch16-224/resolve/$revision/model.safetensors"
    "$python" - "$tmp/model.safetensors" <<'PY'
import hashlib, sys
from site_siglip import DIGEST
with open(sys.argv[1], "rb") as f:
    if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
        raise SystemExit("다운로드한 SigLIP의 SHA-256이 일치하지 않습니다.")
PY
    mv "$tmp/model.safetensors" "$out/model.safetensors"
fi
"$python" - <<'PY'
import site_siglip as sig
if not sig.available():
    raise SystemExit("SigLIP 원본 파일과 MLX, Metal을 확인하세요. 기존 파일은 덮어쓰지 않았습니다.")
print("SigLIP B/16-224 준비 완료", sig.signature())
PY
