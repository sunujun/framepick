"""Private, immutable benchmark inputs. Inference only reads the re-encoded image."""

import csv
import fcntl
import hashlib
import io
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

import compare_signals
from compare_inference import CLASSES, MAX_EDGE
from compare_models import CONSENSUS, LOW_MEMORY, ROUTERS, SWITCH_FIELDS

ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}")
RUN_ID = re.compile(r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}")
MAX_SAMPLES = 1000


def save(path, value):
    temp = path.with_suffix(".tmp")
    temp.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )
    temp.replace(path)


def normalize(path):
    if not path.is_file() or path.stat().st_size > 20 * 1024**2:
        raise ValueError("20MB 이하의 이미지가 필요합니다.")
    return encode(path)


def encode(path):
    try:
        with Image.open(path, formats=["JPEG", "PNG", "WEBP"]) as img:
            if img.width * img.height > 24_000_000 or getattr(
                img, "is_animated", False
            ):
                raise ValueError("24MP 이하의 정지 이미지를 사용하세요.")
            rgb = ImageOps.exif_transpose(img).convert("RGBA")
            rgb.thumbnail((MAX_EDGE, MAX_EDGE), Image.Resampling.LANCZOS)
            canvas = Image.new("RGB", rgb.size, "white")
            canvas.paste(rgb, mask=rgb.getchannel("A"))
            out = io.BytesIO()
            canvas.save(out, "JPEG", quality=92, subsampling=0)
            return out.getvalue()
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as e:
        raise ValueError("읽을 수 없는 이미지입니다.") from e


def read_manifest(path):
    if not path.is_file() or path.stat().st_size > 4_000_000:
        raise ValueError("4MB 이하의 dataset.json을 확인하세요.")
    raw = json.loads(path.read_text("utf-8"))
    items = raw.get("items") if isinstance(raw, dict) else None
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_SAMPLES:
        raise ValueError(f"items에 1~{MAX_SAMPLES}개 화면을 넣어 주세요.")
    return items


def _host(url):
    if not url:
        return ""
    if not isinstance(url, str):
        raise TypeError("출처는 문자열이어야 합니다.")
    parsed = urlsplit(url)
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or parsed.username is not None
    ):
        raise ValueError("인증 정보가 없는 HTTP(S) 주소를 입력하거나 URL을 생략하세요.")
    host = parsed.hostname.encode("idna").decode().lower().rstrip(".")
    if not re.fullmatch("[a-z0-9][a-z0-9.-]{0,252}", host):
        raise ValueError("출처 호스트 이름을 확인하세요.")
    return host


def freeze(manifest, target):
    """Validate every item before the first model runs. No URLs are fetched."""
    base = manifest.resolve().parent
    samples, ids, digests = [], set(), set()
    target.mkdir(mode=0o700)
    for i, row in enumerate(read_manifest(manifest), 1):
        if not isinstance(row, dict):
            raise TypeError(f"{i}번 항목 형식이 잘못됐습니다.")
        key = row.get("id", f"{i:03d}")
        if not isinstance(key, str) or not ID.fullmatch(key) or key.lower() in ids:
            raise ValueError(f"{i}번 화면 ID가 중복되거나 형식이 잘못됐습니다.")
        label = row.get("label")
        if label not in CLASSES.values():
            raise ValueError(
                f"{key} 정답은 {', '.join(CLASSES.values())} 중 하나여야 합니다."
            )
        note = row.get("note", "")
        if not isinstance(note, str) or len(note) > 500:
            raise ValueError(f"{key} 메모는 500자 이하로 입력하세요.")
        image = row.get("image")
        if not isinstance(image, str) or Path(image).is_absolute():
            raise ValueError(f"{key} 이미지는 상대 경로여야 합니다.")
        path = (base / image).resolve()
        if not path.is_relative_to(base):
            raise ValueError(f"{key} 이미지가 데이터셋 폴더 밖에 있습니다.")
        encoded = normalize(path)
        digest = hashlib.sha256(encoded).hexdigest()
        if digest in digests:
            raise ValueError(f"{key} 이미지가 중복됩니다.")
        ids.add(key.lower())
        digests.add(digest)
        (target / f"{key}.jpg").write_bytes(encoded)
        samples.append(
            {
                "id": key,
                "host": _host(row.get("url")),
                "label": label,
                "note": note,
                "sha256": digest,
            }
        )
    # File names, local paths, notes and URL hosts never influence predictions.
    return samples, dataset_digest(samples)


def dataset_digest(samples):
    pairs = [[s["sha256"], s["label"]] for s in samples]
    digest = hashlib.sha256(
        json.dumps(pairs, separators=(",", ":")).encode()
    ).hexdigest()
    return digest


def model_image(folder, sample):
    data = (folder / "images" / (sample["id"] + ".jpg")).read_bytes()
    if hashlib.sha256(data).hexdigest() != sample["sha256"]:
        raise ValueError("평가 도중 입력 이미지가 변경됐습니다.")
    return data


ROUTE_FIELDS = (
    "first",
    "confidence",
    "reviewed",
    "first_ms",
    "review_ms",
    "first_error",
    "review_error",
)


def csv_output(report):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    fields = ROUTE_FIELDS if any(m["id"] in ROUTERS for m in report["models"]) else ()
    if any(m["id"] == CONSENSUS for m in report["models"]):
        fields += compare_signals.FIELDS
    if any(m["id"] in LOW_MEMORY for m in report["models"]):
        fields += SWITCH_FIELDS
    writer.writerow(
        [
            "sample",
            "model",
            "label",
            "predicted",
            "correct",
            "ms",
            "peak_mib",
            "error",
            *fields,
        ]
    )
    positions = {s["id"]: i for i, s in enumerate(report.get("samples", []), 1)}
    for model in report["models"]:
        for index, row in enumerate(model["rows"], 1):
            writer.writerow(
                [
                    positions.get(row.get("id"), index),
                    model["id"],
                    row["label"],
                    row["predicted"],
                    int(row["label"] == row["predicted"]),
                    row["ms"],
                    row["peak_mib"],
                    row["error"],
                    *(row.get(k) for k in fields),
                ]
            )
    return stream.getvalue().encode("utf-8-sig")


def mlflow_url(report, model_id=None):
    link = report.get("tracking")
    if not link:
        return None
    port = os.getenv("FRAMEPICK_TRACKING_PORT") or "4807"
    port = (
        port if re.fullmatch(r"[0-9]{1,5}", port) and 0 < int(port) < 65536 else "4807"
    )
    run = link["parent_id"] if not model_id else link["children"].get(model_id)
    exp = link["experiment_id"]
    if not run or not re.fullmatch(r"[a-f0-9]{32}", run) or not str(exp).isdecimal():
        return None
    return f"http://127.0.0.1:{port}/#/experiments/{exp}/runs/{run}"


def runner_active(data):
    try:
        with (data / "comparisons" / ".lock").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except FileNotFoundError:
        return False
    return False


def mark_interrupted(report):
    report["status"] = "failed"
    report["error"] = (
        "실행이 중단됐습니다. 앞서 측정한 결과를 확인하거나 같은 입력으로 다시 비교하세요."
    )
    for model in report["models"]:
        if model["status"] == "running":
            model["status"] = "failed"


def load_report(data, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise FileNotFoundError
    directory = data / "comparisons" / run_id
    path = directory / "report.json"
    if directory.is_symlink() or path.is_symlink() or not path.is_file():
        raise FileNotFoundError
    report = json.loads(path.read_text(encoding="utf-8"))
    if report["id"] != run_id:
        raise ValueError("실험 식별자 불일치")
    if report["status"] == "running" and not runner_active(data):
        # A SIGKILL or an unexpected restart releases the writer's kernel lock.
        mark_interrupted(report)
    return report


def brief(report):
    return {
        **{k: report[k] for k in ("id", "created", "title", "count", "status")},
        "models": len(report["models"]),
        "done": sum(len(model["rows"]) for model in report["models"]),
    }


def expose(report):
    base = "/api/comparisons/" + report["id"]
    samples = {
        s["id"]: {
            **{k: s[k] for k in ("id", "host", "label", "note")},
            "image": f"{base}/images/{s['id']}.jpg",
            "predictions": {},
        }
        for s in report["samples"]
    }
    models = []
    for m in report["models"]:
        for pred in m["rows"]:
            samples[pred["id"]]["predictions"][m["id"]] = {
                "label": pred["predicted"],
                "ms": pred["ms"],
                "error": pred["error"],
                "peak_mib": pred["peak_mib"],
                **{
                    k: pred[k]
                    for k in (*ROUTE_FIELDS, *compare_signals.FIELDS, *SWITCH_FIELDS)
                    if k in pred
                },
            }
        models.append(
            {
                **{k: v for k, v in m.items() if k not in ("rows", "params")},
                "mlflow": mlflow_url(report, m["id"]),
            }
        )
    return {
        **brief(report),
        "models": models,
        "samples": list(samples.values()),
        "protocol": report["protocol"],
        "params": report["params"],
        "error": report.get("error") or report.get("warning"),
        "csv": f"{base}/results.csv" if any(m["done"] for m in models) else None,
        "mlflow": mlflow_url(report),
    }
