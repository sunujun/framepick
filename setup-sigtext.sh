#!/bin/sh
# Only the offline prompt generation step requires the text tower.
set -eu
cd "$(dirname "$0")"
umask 077
out=artifacts/textdata
python=.venv/bin/python
if [ ! -x "$python" ]; then
    echo '먼저 ./setup.sh를 실행해 주세요.' >&2
    exit 1
fi
if [ ! -f artifacts/sigdata/model.safetensors ] || [ ! -d artifacts/sigdata/lib/mlx ]; then
    ./setup-siglip.sh
fi
mkdir -p "$out"
fetch() {
    if [ ! -f "$1" ]; then
        tmp=$(mktemp "$out/.sigtext-XXXXXXXX")
        curl --fail --location --retry 2 --proto '=https' --proto-redir '=https' -o "$tmp" "$2"
        printf '%s  %s\n' "$3" "$tmp" | shasum -a 256 -c -
        mv "$tmp" "$1"
    fi
    printf '%s  %s\n' "$3" "$1" | shasum -a 256 -c -
}
if [ ! -d "$out/lib/sentencepiece" ]; then
    "$python" -m pip install --disable-pip-version-check --only-binary :all: --no-deps --target "$out/lib" 'sentencepiece==0.2.1'
fi
google=https://huggingface.co/google/siglip-base-patch16-224/resolve/7fd15f0689c79d79e38b1c2e2e2370a7bf2761ed
fetch "$out/spiece.model" "$google/spiece.model" 1e5036bed065526c3c212dfbe288752391797c4bb1a284aa18c9a0b23fcaf8ec
"$python" -m site_sigtext
if [ "${1:-}" = "--verify" ]; then
    mkdir -p "$out/verify"
    fetch "$out/tokenizer.json" "$google/tokenizer.json" c6e405cb7c670d56636a9402c81023a55bc6c3c53d89cf02b92f5c5005bfe920
    fetch "$out/verify/text_model.onnx" \
        https://huggingface.co/Xenova/siglip-base-patch16-224/resolve/4649052661e53c7000355844105f8a1792088239/onnx/text_model.onnx \
        3aa7fdbd20eaa8740cce17bf82913de641fcb632a768fed59f661cdcd0c32553
    if [ ! -d "$out/verify/deps/tokenizers" ]; then
        "$python" -m pip install --disable-pip-version-check --only-binary :all: --no-deps --target "$out/verify/deps" 'tokenizers==0.22.2'
    fi
    if [ ! -d "$out/verify/deps/onnxruntime" ] && [ ! -d artifacts/sigdata/verify/deps/onnxruntime ]; then
        "$python" -m pip install --disable-pip-version-check --only-binary :all: --no-deps --target "$out/verify/deps" 'onnxruntime==1.32.0'
    fi
    "$python" -m pytest -q tests/test_site_sigtext.py
fi
