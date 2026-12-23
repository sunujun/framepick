"""Origin-local, nearest-sequence learning from explicitly completed UI demos.

Only the label and a bounded numeric sequence are retained. No names, values,
URLs, screenshots, timing or untrusted extra fields enter the training files.
"""

import argparse
import fcntl
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from screen_search import LABELS

ROOT = Path(__file__).resolve().parent
TASKS = tuple(t for t in LABELS if t != "기타")
ROLES = (
    "button",
    "link",
    "input",
    "toggle",
    "image",
    "card",
    "list",
    "heading",
    "navigation",
    "other",
)
TYPES = (
    "none",
    "search",
    "text",
    "textarea",
    "select",
    "checkbox",
    "radio",
    "button",
    "summary",
    "tab",
    "link",
)
SCOPES = ("nav", "dialog", "form", "main", "header", "footer", "aside", "body")
DEMO_EVENTS = ("click", "type", "select", "toggle")
EVENTS = DEMO_EVENTS + ("hover", "focus", "details")
MAX_ACTIONS = 32
MAX_RECORDINGS = 64
MAX_BYTES = 512 * 1024
RESERVED = {
    4699,
    4806,
    4807,
    4809,
    4811,
    4813,
    4815,
    4817,
    4819,
    4821,
    4823,
    4825,
    4829,
    4831,
    4833,
    4835,
    4837,
    4838,
    4839,
    4840,
    4841,
    4842,
    9222,
    9229,
    9230,
    9515,
}
BAD = "시연 기록을 확인할 수 없습니다."
LOCAL = "포트를 명시한 로컬 HTTP 개발 주소만 사용하세요."
ERRORS = (OSError, ValueError, TypeError, OverflowError, RecursionError)


def _origin(url, *, cli=False):
    if (
        not isinstance(url, str)
        or len(url) > 2048
        or re.search(r"[\s\\\x00-\x1f\x7f]", url)
    ):
        raise ValueError(LOCAL)
    match = re.fullmatch(
        r"http://(localhost|127\.0\.0\.1|\[::1\]):([1-9][0-9]{3,4})(?:[/?#].*)?", url
    )
    if not match or (cli and ("?" in url or "#" in url)):
        raise ValueError(LOCAL)
    host, raw = match.groups()
    port = int(raw)
    configured = {os.getenv("FRAMEPICK_PORT"), os.getenv("FRAMEPICK_TRACKING_PORT")}
    if not 1024 <= port <= 65535 or port in RESERVED or raw in configured:
        raise ValueError(LOCAL)
    return f"http://{host}:{port}".encode("ascii")


def _bit(obj, key):
    value = obj.get(key, False)
    if type(value) is not bool:
        raise ValueError(BAD)
    return int(value)


def _counts(state):
    counts = state.get("counts", {})
    if not isinstance(counts, dict):
        raise TypeError(BAD)
    result = [counts.get(r, 0) for r in ROLES]
    if any(type(v) is not int or not 0 <= v <= 500 for v in result):
        raise ValueError(BAD)
    return result


def _action(row, *, demonstration=False):
    if not isinstance(row, dict):
        raise TypeError(BAD)
    event = row.get("event")
    if demonstration and (event not in DEMO_EVENTS or row.get("origin") != "demo"):
        raise ValueError(BAD)
    codes = [
        options.index(row.get(key))
        for options, key in (
            (ROLES, "role"),
            (TYPES, "inputType"),
            (SCOPES, "scope"),
            (EVENTS, "event"),
        )
    ]
    box = row.get("box")
    if (
        not isinstance(box, list)
        or len(box) != 4
        or any(
            type(v) not in (int, float) or not math.isfinite(v) or not 0 <= v <= 1
            for v in box
        )
    ):
        raise ValueError(BAD)
    x, y, w, h = box
    if x + w > 1.00001 or y + h > 1.00001 or min(w, h) <= 0:
        raise ValueError(BAD)
    before, after, delta = (row.get(k) for k in ("before", "after", "delta"))
    if not all(isinstance(s, dict) for s in (before, after, delta)):
        raise ValueError(BAD)
    a, b = _counts(before), _counts(after)
    # Quantize the screen box and compress counts before writing anything.
    flags = [_bit(s, k) for s in (before, after) for k in ("focus", "expanded")]
    flags.extend((_bit(delta, "style"), _bit(delta, "changed")))
    changes = [max(-3, min(3, j - i)) for i, j in zip(a, b, strict=True)]
    return (
        codes
        + [round(v * 64) for v in box]
        + flags
        + [v.bit_length() for v in a + b]
        + changes
    )


def _digest(secret, message):
    return hmac.new(secret, message, hashlib.sha256).digest()


@contextmanager
def _store(origin, *, create=False, write=False):
    root = Path(os.getenv("FRAMEPICK_DATA") or ROOT / ".local")
    folder = root / "demonstrations"
    if root.is_symlink() or folder.is_symlink():
        raise ValueError(BAD)
    if create:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        folder.mkdir(mode=0o700, exist_ok=True)
    elif not folder.is_dir():
        yield None
        return
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise ValueError(BAD)
        fcntl.flock(fd, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
        keyfile = folder / ".key"
        if not keyfile.exists() and create:
            if any(folder.glob("*.json")):
                raise ValueError(BAD)
            _atomic(keyfile, secrets.token_bytes(32))
        if not keyfile.exists():
            yield None
            return
        secret = _read(keyfile, 32)
        if len(secret) != 32:
            raise ValueError(BAD)
        key = _digest(secret, b"demo-v1\0" + origin)
        # Separate lookup and authentication keys prevent cross-origin imports.
        yield folder / (_digest(key, b"name").hex() + ".json"), _digest(key, b"record")
    finally:
        os.close(fd)


def _read(path, size):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_nlink != 1
            or info.st_mode & 0o077
            or info.st_size > size
        ):
            raise ValueError(BAD)
        return f.read(size + 1)


def _atomic(path, data):
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".write-")
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), 0o600)
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def _encode(value):
    return json.dumps(
        value, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode()


def _load(store):
    if store is None:
        return []
    path, key = store
    if path.is_symlink():
        raise ValueError(BAD)
    if not path.exists():
        return []
    data = json.loads(_read(path, MAX_BYTES))
    if not isinstance(data, dict) or data.get("version") != 1:
        raise ValueError(BAD)
    rows = data.get("demos")
    if (
        not isinstance(rows, list)
        or len(rows) > MAX_RECORDINGS
        or not hmac.compare_digest(
            _digest(key, _encode(rows)).hex(), data.get("tag", "")
        )
    ):
        raise ValueError(BAD)
    return rows


def save(url, category, items):
    """Append one complete, manually labelled sequence. Never prune older demos."""
    origin = _origin(url, cli=True)
    if (
        category not in TASKS
        or not isinstance(items, list)
        or not 1 <= len(items) <= MAX_ACTIONS
    ):
        raise ValueError(BAD)
    actions = [_action(item, demonstration=True) for item in items]
    with _store(origin, create=True, write=True) as store:
        rows = _load(store)
        if len(rows) >= MAX_RECORDINGS:
            raise ValueError("저장 한도에 도달했습니다.")
        rows.append([category, actions])
        path, key = store
        raw = _encode(
            {"version": 1, "demos": rows, "tag": _digest(key, _encode(rows)).hex()}
        )
        if len(raw) > MAX_BYTES:
            raise ValueError(BAD)
        _atomic(path, raw)
    return len(actions)


def _forget(url):
    with _store(_origin(url, cli=True), write=True) as store:
        if not store:
            return False
        path, _ = store
        if path.is_symlink():
            raise ValueError(BAD)
        if not path.exists():
            return False
        path.unlink()
        return True


# A hover is evidence about a possible click, not an actual click. A focus on
# a search box and a completed query also have different observable effects.
COMPATIBILITY = {
    "hover": {"click": 0.85, "select": 0.4, "toggle": 0.5},
    "focus": {"type": 0.9, "click": 0.65, "select": 0.75, "toggle": 0.5},
    "details": {"click": 0.95},
}


def _similarity(a, b):
    if a[0] != b[0]:
        return 0.0
    event = (
        1.0
        if a[3] == b[3]
        else COMPATIBILITY.get(EVENTS[a[3]], {}).get(EVENTS[b[3]], 0.0)
    )
    geometry = max(0.0, 1.0 - sum(abs(a[k] - b[k]) for k in range(4, 8)) / 64)
    flags = sum(a[k] == b[k] for k in range(8, 14)) / 6
    layout = 1.0 - sum(min(3, abs(a[k] - b[k])) for k in range(14, 34)) / 60
    changes = 1.0 - sum(min(3, abs(a[k] - b[k])) for k in range(34, 44)) / 30
    return (
        0.18
        + 0.19 * (a[1] == b[1])
        + 0.13 * (a[2] == b[2])
        + 0.18 * geometry
        + 0.12 * event
        + 0.06 * flags
        + 0.06 * layout
        + 0.08 * changes
    )


def _alignment(query, example):
    """Maximum-weight monotone matching with gaps for unprobed controls."""
    prev = [0.0] * (1 + len(example))
    for a in query:
        current = [0.0]
        for j, b in enumerate(example, 1):
            score = _similarity(a, b)
            current.append(
                max(
                    current[-1], prev[j], prev[j - 1] + (score if score >= 0.6 else 0.0)
                )
            )
        prev = current
    small, big = sorted((len(query), len(example)))
    return min(1.0, prev[-1] / small * (0.8 + 0.2 * small / big))


def suggest(url, items):
    """Return total same-origin demonstrated actions and nearest task scores."""
    try:
        origin = _origin(url)
        with _store(origin) as store:
            rows = _load(store)
        count = sum(len(actions) for _, actions in rows)
        if (
            not count
            or not isinstance(items, list)
            or not 1 <= len(items) <= MAX_ACTIONS
        ):
            return count, []
        query = [_action(i) for i in items]
        best = {}
        for category, actions in rows:
            score = _alignment(query, actions)
            if score >= 0.60:
                best[category] = max(best.get(category, 0.0), score)
        ranked = sorted(best, key=lambda k: (-best[k], TASKS.index(k)))[:3]
        return count, [{"category": k, "score": round(best[k], 6)} for k in ranked]
    except ERRORS:
        return 0, []


def inspect_actions(url):
    """Read back only the compact control sequence, never arbitrary page text."""
    with _store(_origin(url, cli=True)) as store:
        demos = _load(store)
    if not demos:
        return ["해당 출처에 저장된 시연이 없습니다."]
    controls = (
        "버튼",
        "링크",
        "입력란",
        "전환 버튼",
        "이미지",
        "카드",
        "목록",
        "제목",
        "메뉴",
        "기타",
    )
    types = (
        "기타",
        "검색란",
        "한 줄 입력란",
        "여러 줄 입력란",
        "선택 목록",
        "체크박스",
        "라디오 버튼",
        "버튼",
        "펼침 항목",
        "탭",
        "링크",
    )
    areas = ("메뉴", "대화상자", "양식", "본문", "머리글", "바닥글", "측면", "페이지")
    actions = ("클릭", "입력 완료", "선택", "전환")
    lines = [f"시연 {len(demos)}회 · 조작 {sum(len(x) for _, x in demos)}건"]
    seen = {}
    for seq, (category, items) in enumerate(demos, 1):
        if category not in TASKS or not items or len(items) > MAX_ACTIONS:
            raise ValueError(BAD)
        steps = []
        for code in items:
            if len(code) != 44 or any(type(i) != int for i in code):
                raise ValueError(BAD)
            role, kind, scope, event = code[:4]
            if any(
                not 0 <= i < len(options)
                for i, options in zip(
                    code[:4], (controls, types, areas, actions), strict=True
                )
            ):
                raise ValueError(BAD)
            response = []
            if code[9] != code[11]:
                response.append("펼침" if code[11] else "접힘")
            if any(code[34:]):
                response.append("요소 수 변화")
            elif code[8] != code[10]:
                response.append("포커스 이동")
            if not response and code[12]:
                response.append("스타일 변화")
            desc = f"{areas[scope]}의 {types[kind] if kind else controls[role]} {actions[event]}"
            steps.append(desc + (" (" + ", ".join(response) + ")" if response else ""))
        lines.append(f"{seq}. {category} · " + " → ".join(steps))
        key = tuple(map(tuple, items))
        if key in seen and seen[key][0] != category:
            lines.append(
                f"   {seen[key][1]}번과 같은 조작 기록에 다른 유형이 지정됐습니다."
            )
        else:
            seen[key] = (category, seq)
    return lines


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(2, "로컬 주소와 --task 또는 --forget 중 하나를 지정하세요.\n")


def main(argv=None):
    parser = _Parser(
        prog="record-action",
        allow_abbrev=False,
        description="로컬 앱에서 직접 보여 준 조작 순서를 이 기기에 학습합니다.",
    )
    parser.add_argument("url", metavar="URL", help="예시 http://127.0.0.1:5173")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--list",
        action="store_true",
        help="이 출처에 학습한 조작 순서와 작업 유형을 확인합니다.",
    )
    mode.add_argument("--task", choices=TASKS, help="이 시연의 화면 유형")
    mode.add_argument(
        "--forget",
        action="store_true",
        help="동일한 출처의 모든 시연을 삭제합니다. 경로가 달라도 함께 삭제됩니다.",
    )
    args = parser.parse_args(argv)
    try:
        _origin(args.url, cli=True)
    except ValueError:
        print(LOCAL, file=sys.stderr)
        return 1
    try:
        if args.list:
            print("\n".join(inspect_actions(args.url)))
            return 0
        if args.forget:
            print(
                "해당 출처의 시연을 삭제했습니다."
                if _forget(args.url)
                else "해당 출처에 저장된 시연이 없습니다."
            )
            return 0
        print(
            "같은 출처의 로컬 앱에만 적용합니다. 시연은 Enter로 완료해야 저장됩니다.",
            file=sys.stderr,
            flush=True,
        )
        result = subprocess.run(
            ["node", str(ROOT / "audit" / "demonstrate.mjs"), args.url],
            stdout=subprocess.PIPE,
            timeout=155,
            check=False,
        )
        if result.returncode:
            return 2 if result.returncode == 2 else 1
        if len(result.stdout) > 65536:
            raise ValueError(BAD)
        report = json.loads(result.stdout)
        if not isinstance(report, dict) or report.get("mode") != "local-demo":
            raise ValueError(BAD)
        if report.get("items") == []:
            print("관찰한 동작이 없어 저장하지 않았습니다.", file=sys.stderr)
            return 2
        n = save(args.url, args.task, report.get("items"))
        print(f"{args.task} 시연의 동작 {n}개를 저장했습니다.")
        return 0
    except KeyboardInterrupt:
        print("시연을 취소했습니다.", file=sys.stderr)
        return 2
    except (*ERRORS, subprocess.SubprocessError):
        print(
            "시연을 저장하거나 처리하지 못했습니다. 로컬 실행 환경, 저장 권한 및 출처별 시연 한도(64회)를 확인하세요.",
            file=sys.stderr,
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
