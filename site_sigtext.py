"""Encode fixed English UI descriptions offline with Google's SigLIP B/16-224 text tower."""

import hashlib
import json
import string
import sys
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

import screen_search as base
import site_siglip as image

ROOT = Path(__file__).resolve().parent / "artifacts" / "textdata"
VOCAB = ROOT / "spiece.model"
SP_SHA = "1e5036bed065526c3c212dfbe288752391797c4bb1a284aa18c9a0b23fcaf8ec"
CONTEXT = 64
EOS = 1
# The Google tokenizer removes punctuation except for "<", ">" and "/".
_REMOVE = str.maketrans(
    "", "", "".join(c for c in string.punctuation if c not in "<>/")
)


@lru_cache(maxsize=1)
def tokenizer():
    model = VOCAB.read_bytes()
    if hashlib.sha256(model).hexdigest() != SP_SHA:
        raise ValueError("SigLIP 어휘 파일의 체크섬이 다릅니다.")
    lib = str(ROOT / "lib")
    if lib not in sys.path:
        sys.path.append(lib)
    import sentencepiece as spm

    return spm.SentencePieceProcessor(model_proto=model)


def tokenize(texts):
    # SigLIP explicitly pads with EOS, although SentencePiece reports a pad ID of 0.
    ids = np.full((len(texts), CONTEXT), EOS, dtype=np.int64)
    sp = tokenizer()
    for i, text in enumerate(texts):
        normalized = " ".join(text.lower().translate(_REMOVE).split())
        tokens = sp.encode(normalized)[: CONTEXT - 1]
        if not tokens:
            raise ValueError("설명에 텍스트를 입력하세요.")
        ids[i, : len(tokens)] = tokens
    return ids


def _forward(ids, w, mx):
    def dense(x, name):
        return mx.addmm(w[name + ".bias"], x, w[name + ".weight"].T)

    def norm(x, name):
        return mx.fast.layer_norm(x, w[name + ".weight"], w[name + ".bias"], 1e-6)

    x = w["embeddings.token_embedding.weight"][mx.array(ids, mx.int32)]
    x = x + w["embeddings.position_embedding.weight"]
    for layer in range(12):
        p = f"encoder.layers.{layer}."
        y = norm(x, p + "layer_norm1")
        q, k, v = (
            dense(y, p + f"self_attn.{c}_proj")
            .reshape(len(ids), CONTEXT, 12, 64)
            .transpose(0, 2, 1, 3)
            for c in "qkv"
        )
        # Original SigLIP uses full self-attention including the EOS padding.
        out = mx.fast.scaled_dot_product_attention(q, k, v, scale=0.125)
        out = out.transpose(0, 2, 1, 3).reshape(len(ids), CONTEXT, image.DIM)
        x = x + dense(out, p + "self_attn.out_proj")
        h = dense(norm(x, p + "layer_norm2"), p + "mlp.fc1")
        h = h * (0.5 + 0.5 * mx.tanh(0.7978845608028654 * h * (1 + 0.044715 * h * h)))
        x = x + dense(h, p + "mlp.fc2")
    # Pool from the last padded position before projecting into the shared space.
    result = np.asarray(
        dense(norm(x[:, -1], "final_layer_norm"), "head"), dtype=np.float32
    )
    norms = np.linalg.norm(result, axis=1, keepdims=True)
    if not np.isfinite(norms).all() or np.any(norms < 1e-8):
        raise ValueError("SigLIP 텍스트 벡터가 유효하지 않습니다.")
    return result / norms


def encode(texts):
    """Batch a prompt bank once at training time. No model download or serving dependency."""
    if not image.available():
        raise ValueError("먼저 SigLIP 모델과 MLX를 준비하세요.")
    ids = tokenize(texts)
    mx = image._mlx()
    w = {
        name.removeprefix("text_model."): data
        for name, data in mx.load(str(image.MODEL)).items()
        if name.startswith("text_model.")
    }
    result = np.empty((len(ids), image.DIM), dtype=np.float32)
    for start in range(0, len(ids), image.BATCH):
        batch = ids[start : start + image.BATCH]
        result[start : start + len(batch)] = _forward(batch, w, mx)
    return result


def descriptions(raw):
    groups = json.loads(raw)
    if not isinstance(groups, dict) or set(groups) != set(base.LABELS):
        raise ValueError("분류 유형과 설명이 일치하지 않습니다.")
    texts = []
    for label in base.LABELS:
        group = groups[label]
        if not isinstance(group, list) or len(group) != 6:
            raise ValueError("유형마다 설명이 6개씩 필요합니다.")
        if any(not isinstance(t, str) or not t.strip() for t in group):
            raise ValueError("유효한 설명이 필요합니다.")
        texts.extend(group)
    if len(set(texts)) != len(texts):
        raise ValueError("중복된 설명입니다.")
    return texts


DEFAULT_PROMPTS = """{
  "대시보드": [
    "A screenshot of a web analytics dashboard showing several key metrics.",
    "An overview of current numbers and trends in cards with small charts.",
    "A monitoring page comparing live system status, uptime and incidents.",
    "An interactive dashboard with line graphs, bar charts and summary statistics.",
    "A data visualization website with a map, current readings and a chart legend.",
    "A control panel with several widgets for tracking performance over time."
  ],
  "목록": [
    "A screenshot of a website listing many items to browse and choose from.",
    "A search results page with filters and rows of matching links.",
    "A grid of thumbnails and titles in a product catalog or image gallery.",
    "An index of articles with short previews and links to each article.",
    "A directory of resources arranged by category for browsing.",
    "A searchable table of entries with sortable columns and pagination."
  ],
  "상세": [
    "A screenshot of a webpage explaining a single subject in detail.",
    "An article page with a large headline, paragraphs and illustrations.",
    "An individual product page with photos, a price and specifications.",
    "A documentation page about one topic with examples and a table of contents.",
    "A full profile or detail view for a particular item on a website.",
    "A long document with a heading and sections of text for reading."
  ],
  "로그인": [
    "A screenshot of the login page of a website.",
    "An account sign in form with email and password fields.",
    "A small centered card with a username field and a continue button.",
    "An authentication page with buttons to sign in through another provider.",
    "A registration form asking the user to create a new account.",
    "A password reset or verification page asking for an email or code."
  ],
  "설정": [
    "A screenshot of a preferences page for changing the behavior of a web app.",
    "A settings panel with labeled switches, checkboxes and dropdown menus.",
    "A form for choosing display, language, region and privacy preferences.",
    "A configuration screen with a sidebar of categories and a save changes button.",
    "A permissions dialog with multiple options to enable or disable.",
    "A customization panel with radio buttons and sliders for choosing settings."
  ],
  "편집": [
    "A screenshot of a browser based editor for creating or modifying content.",
    "A web code editor showing syntax highlighted source code and line numbers.",
    "An online document editor with a formatting toolbar above an editable text area.",
    "A graphic design workspace with a drawing canvas surrounded by editing tools.",
    "A web form for writing or editing a record with several input fields.",
    "A creative editing interface with a workspace, layers, tracks or a timeline."
  ],
  "캘린더": [
    "A screenshot of a calendar page on a website.",
    "A monthly calendar grid showing days of the week and numbered dates.",
    "A date picker popup with selectable days and arrows to navigate months.",
    "A schedule showing events arranged by day and time.",
    "An agenda view listing upcoming appointments under dates.",
    "A weekly planner with time slots and colored event blocks."
  ],
  "랜딩": [
    "A screenshot of a website homepage introducing a product or service.",
    "A landing page with a large marketing headline and a get started button.",
    "A hero section with a prominent illustration, a short pitch and a call to action.",
    "An introductory website highlighting the benefits and features of an app.",
    "A product launch page inviting visitors to try or download the software.",
    "A welcome page presenting an organization with a banner and introduction."
  ],
  "도구": [
    "A screenshot of an interactive online utility ready to use.",
    "An online calculator or converter with inputs and a result display.",
    "A navigable web map with zoom controls for exploring locations.",
    "An interactive simulation with controls to manipulate the view.",
    "A media player with play controls or a live chat interface.",
    "A working web tool that processes user input and shows the output."
  ],
  "기타": [
    "A screenshot of a webpage with its main content obscured.",
    "A consent notice blocking the page with a single accept button.",
    "A modal message over a darkened background awaiting confirmation.",
    "A sparse web page showing only a brief announcement.",
    "An interstitial warning or alert covering the browser window.",
    "A plain screen with a message and no clear task."
  ]
}
"""


def export():
    source = ROOT / "prompts.json"
    if not source.exists():
        source.write_text(DEFAULT_PROMPTS, encoding="utf-8")
    raw = source.read_bytes()
    texts = descriptions(raw)
    matrix = encode(texts).reshape(len(base.LABELS), -1, image.DIM)
    digest = hashlib.sha256(raw).hexdigest()
    with NamedTemporaryFile(dir=ROOT, suffix=".npz", delete=False) as tmp:
        np.savez_compressed(
            tmp,
            vectors=matrix,
            labels=base.LABELS,
            signature=image.signature(),
            digest=digest,
        )
    Path(tmp.name).replace(ROOT / "prompts.npz")
    print("SigLIP text", matrix.shape, digest)


if __name__ == "__main__":
    export()
