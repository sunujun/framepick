"""Run with .venv/bin/python tests/bench_server.py --count 480.

Use a fresh temporary library and an in-process HTTP client. The synthetic
records include native-length feature prints and OCR boxes. Add --native to
measure real model calls on the batch imports without artificial latency. No user
screenshots, external requests or machines' private libraries are used.
"""

import argparse
import io
import json
import os
import random
import statistics
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def png(seed=0):
    im = Image.new("RGB", (1120, 760), "#edf0f8")
    draw = ImageDraw.Draw(im)
    draw.rectangle((0, 0, 226, 760), fill="#17192c")
    for i in range(11):
        draw.text(
            (18, 40 + 57 * i), f"Project {seed} / {i}", fill="#ccccdf", font_size=20
        )
        draw.rounded_rectangle(
            (257, 30 + i * 65, 1090, 86 + i * 65), radius=9, fill="white"
        )
        draw.text(
            (290, 47 + 65 * i),
            f"Project {seed}  |  Issue #{i}    pending review",
            fill="#1e222b",
            font_size=19,
        )
    stream = io.BytesIO()
    im.save(stream, "PNG")
    return stream.getvalue()


def seed(server, size):
    server.init()
    rng = random.Random(211)
    w, h, raw, preview = server.decode(png())
    with server.db() as c:
        for i in range(1, size + 1):
            reports = [
                {
                    "text": f"상품 {i}의 프로젝트 메모 {j} · Ticket {rng.randrange(10_000)}",
                    "x": round(rng.random() * 0.7, 6),
                    "y": round(rng.random() * 0.95, 6),
                    "w": 0.23,
                    "h": 0.017,
                    "confidence": 0.87,
                }
                for j in range(90)
            ]
            vec = [round(rng.normalvariate(0, 0.036), 6) for _ in range(960)]
            r = {
                "regions": reports,
                "text": "\n".join(item["text"] for item in reports),
                "category": "목록",
                "rawCategory": "목록",
                "tags": ["카드", "목록", "라이트", "가로형"],
                "theme": "라이트",
                "colors": ["#182347", "#edf0f8", "#1e222b", "#ccccdf", "#ffffff"],
                "engine": "synthetic",
                "suggestions": [],
                "evidence": [],
                "embedding": vec,
            }
            c.execute(
                """INSERT INTO screens
                (digest,title,width,height,created,report,category,tags,source,verified)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    f"{i:064x}",
                    f"화면 예시 {i}",
                    w,
                    h,
                    server.now(),
                    server.js(r),
                    r["category"],
                    server.js(r["tags"]),
                    "sample",
                    int(i % 4 == 0),
                ),
            )
            c.execute("INSERT INTO media VALUES (?,?,?)", (i, raw, preview))
            if i % 4 == 0:
                c.execute(
                    "INSERT INTO feedback(screen,predicted,actual,old_tags,new_tags,created) VALUES(?,?,?,?,?,?)",
                    (
                        i,
                        r["category"],
                        r["category"],
                        server.js(r["tags"]),
                        server.js(r["tags"]),
                        server.now(),
                    ),
                )
    return len(server.js(r).encode())


def timed(client, endpoint, runs):
    warmup = client.get(endpoint)
    warmup.raise_for_status()
    values = []
    for _ in range(runs):
        start = time.perf_counter()
        result = client.get(endpoint)
        result.raise_for_status()
        values.append(round((time.perf_counter() - start) * 1_000, 2))
    return {
        "median_ms": round(statistics.median(values), 2),
        "min_ms": min(values),
        "bytes": len(warmup.content),
    }


def batch(server, client, duplicate, native):
    # Emulate fixed 50 ms model latency, independent of hardware and the native
    # helper. This measures queueing and redundant analysis, not AI throughput.
    analyze = server.analyze

    def fake(raw):
        time.sleep(0.05)
        return analyze(raw)

    payloads = [png(60 if duplicate else i + 100) for i in range(4)]

    def add(payload):
        result = client.post(
            "/api/import", files={"file": ("sample.png", payload, "image/png")}
        )
        result.raise_for_status()
        return result.json()["duplicate"]

    with patch.object(
        server, "analyze", side_effect=analyze if native else fake
    ) as model:
        start = time.perf_counter()
        with ThreadPoolExecutor(max_workers=4) as pool:
            duplicates = list(pool.map(add, payloads))
        return {
            "ms": round(1000 * (time.perf_counter() - start), 2),
            "analyses": model.call_count,
            "duplicates": sum(duplicates),
        }


def run(size, runs, native=False):
    with (
        tempfile.TemporaryDirectory(prefix="fp-bench-") as data,
        patch.dict(
            os.environ, FRAMEPICK_DATA=data, FRAMEPICK_VISION="on" if native else "off"
        ),
    ):
        import server

        with patch.object(server, "DATA", Path(data)):
            report_size = seed(server, size)
            start = time.perf_counter()
            with TestClient(server.app, headers={"x-framepick": "local"}) as client:
                result = {
                    "screens": size,
                    "runs": runs,
                    "report_bytes": report_size,
                    "startup_ms": round(1000 * (time.perf_counter() - start), 2),
                }
                assert client.get(
                    "/api/search", params={"q": f"상품 {size}의"}
                ).json() == [size]
                assert len(client.get("/api/library").json()["items"]) == size
                for endpoint in (
                    "/api/library",
                    f"/api/search?q=상품%20{size}의",
                    "/api/screens/1",
                ):
                    result[endpoint] = timed(client, endpoint, runs)
                thumb = client.get("/media/1/thumb")
                replay = client.get(
                    "/media/1/thumb",
                    headers={
                        "If-None-Match": thumb.headers.get("etag", '"unavailable"')
                    },
                )
                result["thumb"] = {
                    "first": len(thumb.content),
                    "again": len(replay.content),
                    "status": replay.status_code,
                }
                result["batch_latency"] = (
                    "native" if native else "50 ms simulated + fallback analysis"
                )
                result["duplicate_batch"] = batch(server, client, True, native)
                result["distinct_batch"] = batch(server, client, False, native)
                result["batch_engine"] = client.get(f"/api/screens/{size + 1}").json()[
                    "engine"
                ]
                print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=480)
    parser.add_argument("--runs", type=int, default=9)
    parser.add_argument(
        "--native",
        action="store_true",
        help="Use installed local Vision helper in upload tests",
    )
    args = parser.parse_args()
    if not (2 <= args.count <= 2_000 and 1 <= args.runs <= 100):
        parser.error("Expected 2–2000 screens and 1–100 runs.")
    run(args.count, args.runs, args.native)
