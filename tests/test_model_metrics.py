"""Validate the paired benchmark and its actual on-disk MLflow export."""

import csv
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

import model_metrics as metrics
import site_experiments
from vision import CATEGORIES


def row(key, label, predicted, ms, peak=42):
    return {
        "id": f"secret-{key}",
        "url": "https://secret.example",
        "label": label,
        "predicted": predicted,
        "ms": ms,
        "peak_mib": peak,
        "error": None if predicted else "Request failed on /Users/secret/file",
    }


def test_summary_counts_failures_as_misses_and_keeps_their_peak():
    rows = [
        row(1, "목록", "목록", 100),
        row(2, "목록", "설정", 550),
        row(3, "설정", "설정", 200),
        row(4, "설정", None, 900, 901),
        row(5, "설정", "도구", 300),
    ]
    scores = metrics.summarize(rows)
    assert (scores["done"], scores["correct"], scores["failed"]) == (5, 2, 1)
    assert scores["accuracy"] == 40
    assert scores["median_ms"] == 250
    assert scores["p90_ms"] == 550
    assert scores["mean_ms"] == 287.5
    assert scores["mean_all_ms"] == 410
    assert scores["peak_mib"] == 901
    by_label = {c["label"]: c for c in scores["classes"]}
    assert set(by_label) == set(CATEGORIES)
    assert by_label["목록"]["recall"] == 50
    assert by_label["목록"]["precision"] == 100
    assert by_label["설정"]["f1"] == 40
    assert by_label["도구"]["predicted"] == 1
    assert by_label["도구"]["precision"] == 0
    assert by_label["도구"]["recall"] is by_label["도구"]["f1"] is None
    assert scores["macro_f1"] == pytest.approx((200 / 3 + 40) / 2)


def test_empty_failed_and_missing_samples_are_not_fast_successes():
    empty = metrics.summarize([])
    assert empty["done"] == empty["failed"] == empty["correct"] == 0
    assert empty["accuracy"] is empty["peak_mib"] is empty["macro_f1"] is None
    bad = row(1, "목록", "목록", 15, None)
    bad["error"] = "invalid payload"
    scores = metrics.summarize([bad, row(2, "목록", "unknown", 10, None)])
    assert scores["failed"] == 2
    assert scores["accuracy"] == scores["macro_f1"] == 0
    assert scores["mean_ms"] is scores["peak_mib"] is None
    assert scores["mean_all_ms"] == 12.5
    assert (
        metrics.summarize([row(i, "기타", "기타", i) for i in range(1, 11)])["p90_ms"]
        == 9
    )


@pytest.mark.parametrize("number", [-1, float("inf"), float("nan")])
def test_invalid_measurements_do_not_propagate(number):
    with pytest.raises(ValueError):
        metrics.summarize([row(1, "설정", "설정", number)])


def example():
    a = row(1, "목록", "목록", 15, 72)
    b = row(2, "설정", None, 40)
    return {
        "id": "20261223-221421-e842befb",
        "title": "secret title",
        "status": "complete",
        "params": {
            "protocol": "images-v1",
            "seed": 123,
            "machine": "/Users/secret",
            "path": "/Users/secret",
        },
        "count": 2,
        "models": [
            {
                "id": key,
                "status": "complete",
                "load_ms": 10,
                "accuracy": 100,  # export recomputes from the paired rows
                "params": {"quantization": "Q4_K_M", "url": "https://secret.example"},
                "rows": rows,
            }
            for key, rows in [("qwen4", [a, b]), ("gemma4", [b.copy(), a.copy()])]
        ],
    }


@pytest.mark.parametrize(
    "kind", ["duplicate", "label", "key", "count", "model", "partial", "manifest"]
)
def test_reject_unpaired_runs_before_creating_experiment(tmp_path, kind):
    report = example()
    mod = report["models"][1]
    if kind == "duplicate":
        mod["rows"][1] = mod["rows"][0]
    elif kind == "label":
        mod["rows"][0]["label"] = "목록"
    elif kind == "key":
        mod["rows"][0]["id"] = "absent"
    elif kind == "count":
        report["count"] = 3
    elif kind == "model":
        mod["id"] = "qwen4"
    elif kind == "partial":
        mod["status"] = "running"
    elif kind == "manifest":
        report["samples"] = [r.copy() for r in mod["rows"]]
        report["samples"][0]["label"] = "목록"
    with pytest.raises(ValueError):
        metrics.track(tmp_path, report)
    assert not (tmp_path / "mlflow").exists()


def test_local_runs_anonymous_and_nested(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", (tmp_path / "other").as_uri())
    store = tmp_path / "로컬 데이터"
    ids = metrics.track(store, example())
    assert not (tmp_path / "other").exists()
    client = site_experiments.client_for(store)
    parent = client.get_run(ids["parent_id"])
    assert parent.info.experiment_id == ids["experiment_id"]
    assert parent.info.status == "FINISHED"
    assert "secret" not in str(parent.data)
    assert parent.data.metrics["qwen4.accuracy"] == 50
    assert "50.00" in parent.data.tags["mlflow.note.content"]
    assert set(ids["children"]) == {"qwen4", "gemma4"}
    for run_id in ids["children"].values():
        child = client.get_run(run_id)
        assert child.info.status == "FINISHED"
        assert child.data.tags["mlflow.parentRunId"] == ids["parent_id"]
        assert child.data.params["seed"] == "123"
        assert child.data.params["quantization"] == "Q4_K_M"
        assert child.data.metrics["peak_mib"] == 72
        assert child.data.metrics["accuracy"] == 50
        assert child.data.metrics["failed"] == 1
        assert child.data.metrics["class.설정.recall"] == 0
        assert child.data.metrics["class.목록.f1"] == 100
        assert "secret" not in str(child.data)
        uri = urlsplit(child.info.artifact_uri)
        assert uri.scheme == "file"
        preds = Path(unquote(uri.path)) / "predictions.csv"
        assert preds.resolve().is_relative_to(store.resolve())
        assert "secret" not in preds.read_text()
        with preds.open(encoding="utf-8-sig") as handle:
            rows = list(csv.DictReader(handle))
        assert [r["label"] for r in rows] == ["목록", "설정"]
        assert [r["failed"] for r in rows] == ["0", "1"]
    repeat = metrics.track(store, example())
    assert repeat["experiment_id"] == ids["experiment_id"]
    assert repeat["parent_id"] != ids["parent_id"]


def test_recording_failure_closes_open_runs(tmp_path, monkeypatch):
    client = site_experiments.client_for(tmp_path)
    monkeypatch.setattr(site_experiments, "client_for", lambda data: client)

    def fail(*args, **kwargs):
        raise OSError("write failed")

    monkeypatch.setattr(client, "log_artifact", fail)
    with pytest.raises(OSError, match="write failed"):
        metrics.track(tmp_path, example())
    experiment = client.get_experiment_by_name(metrics.EXPERIMENT)
    runs = client.search_runs([experiment.experiment_id])
    assert len(runs) == 2
    assert all(run.info.status == "FAILED" for run in runs)
