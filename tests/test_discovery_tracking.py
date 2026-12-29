"""Standalone local discovery experiment, including regression replay metadata."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

import discovery_tracking as tracking
import site_experiments


def report():
    row = dict(id="001", scenario="dialog-exit", version="a"*40, build="before", truth=True,
               project="VTC Visualizer", url="https://secret.test", goal="secret",
               previous=dict(reached=False, defect=None, ms=3, reason="secret"),
               agent=dict(reached=True, defect=True, ms=10, route=["secret"],
                          steps=[dict(sha256="b"*64, image="/secret.jpg", label="secret")]),
               regression=dict(sha256="d"*64, file="secret.mjs", verified=True,
                               source=dict(status="red", ms=2, url="https://secret.test"),
                               before=dict(status="red", ms=3, error="secret"),
                               after=dict(status="green", ms=4)))
    agent = dict(count=1, recall=100, fpr=None, alerts=1, off_route_alerts=0, generated=1,
                 verified=1, replay_ms=9, generation_ms=1, end_to_end_ms=20, reproduced=1,
                 timeouts=0, precision=100, coverage=100, attempted=1, off_route_fp=0)
    previous = dict(count=1, recall=0, fpr=None, precision=None, attempted=1, coverage=0,
                    generated=0, verified=0, total_ms=3)
    return dict(mode="benchmark", status="complete", id="20261228-031000-abcdef12",
                summary=dict(previous=previous, agent=agent), cases=[row],
                protocol=dict(model="qwen4", seed=42, temperature=0, max_steps=6,
                              runner_sha256="c"*64, prompt="secret", path="/secret"))


def test_record_is_local_private_and_retryable(tmp_path, monkeypatch):
    data = tmp_path / "검사"
    other = tmp_path / "other"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", other.as_uri())
    sample = report()
    result = tracking.record(data, sample)
    assert tracking.record(data, {**sample, "tracking": result}) == result
    assert not other.exists()
    client = site_experiments.client_for(data)
    exp = client.get_experiment_by_name("Framepick - UI discovery")
    assert exp.experiment_id == result["experiment_id"]
    runs = client.search_runs([exp.experiment_id])
    assert len(runs) == 3
    assert all(r.info.status == "FINISHED" and "secret" not in str(r.data) for r in runs)
    parent = client.get_run(result["parent_id"])
    assert parent.data.tags["discovery_report_id"] == sample["id"]
    assert parent.data.params["runner_sha256"] == "c"*64
    assert set(result["children"]) == {"previous", "agent"}
    metrics = {}
    for method, rid in result["children"].items():
        run = client.get_run(rid)
        assert parent.data.tags["discovery_child_" + method] == rid
        assert run.data.tags["mlflow.parentRunId"] == result["parent_id"]
        assert run.data.params["method"] == method
        wanted = {k: v for k, v in sample["summary"][method].items() if v is not None}
        assert run.data.metrics == wanted
        metrics.update({f"{method}.{key}": v for key, v in wanted.items()})
    assert parent.data.metrics == metrics
    root = Path(unquote(urlsplit(parent.info.artifact_uri).path))
    assert root.resolve().is_relative_to(data.resolve())
    assert {p.name for p in root.iterdir()} == {"cases.json", "summary.json", "protocol.json"}
    assert all("secret" not in p.read_text() for p in root.iterdir())
    assert json.loads((root / "summary.json").read_bytes()) == sample["summary"]
    case, = json.loads((root / "cases.json").read_bytes())
    assert case["previous"]["defect"] is None
    assert case["agent"]["step_sha256"] == ["b"*64]
    assert case["project"] == "VTC Visualizer"
    assert case["regression"] == dict(sha256="d"*64, verified=True, source=dict(status="red", ms=2),
                                      before=dict(status="red", ms=3), after=dict(status="green", ms=4))
    sample["cases"][0]["regression"]["after"]["ms"] += 1
    with pytest.raises(ValueError):
        tracking.record(data, sample)
    assert len(client.search_runs([exp.experiment_id])) == 3


def test_unknown_metadata_and_missing_optional_regression():
    sample = report()
    row = sample["cases"][0]
    row.update(project="secret", regression=None)
    sample["summary"]["agent"]["secret"] = 1
    payload = tracking._payload(sample)
    assert payload["cases"][0]["regression"] is None
    assert "secret" not in json.dumps(payload)
    del row["project"], row["regression"]
    assert tracking._payload(sample) == payload


def test_discovery_replay_error_preserved():
    sample = report()
    sample["cases"][0]["regression"].update(verified=False, source=dict(status="error", ms=12))
    replay = tracking._payload(sample)["cases"][0]["regression"]
    assert replay["source"] == {"status": "error", "ms": 12}
    assert replay["verified"] is False


@pytest.mark.parametrize("path,invalid", [
    (("status",), "running"), (("mode",), "live"), (("id",), "invalid'"), (("cases",), []),
    (("summary", "agent", "count"), 2), (("summary", "agent", "coverage"), float("nan")),
    (("summary", "previous", "precision"), True), (("protocol", "runner_sha256"), "secret"),
    (("cases", 0, "agent", "ms"), -1), (("cases", 0, "regression", "after", "status"), "secret"),
    (("cases", 0, "regression", "sha256"), "secret"), (("cases", 0, "regression", "verified"), 1),
    (("cases", 0, "regression", "before", "ms"), float("inf")),
])
def test_invalid_report_does_not_create_store(tmp_path, path, invalid):
    sample = report()
    target = sample
    for name in path[:-1]:
        target = target[name]
    target[path[-1]] = invalid
    with pytest.raises(ValueError):
        tracking.record(tmp_path, sample)
    assert not (tmp_path / "mlflow").exists()


def test_failure_and_concurrent_retries(tmp_path, monkeypatch):
    client = site_experiments.client_for(tmp_path)
    monkeypatch.setattr(site_experiments, "client_for", lambda data: client)

    def interrupt(*args):
        raise OSError("interrupted")

    with monkeypatch.context() as patch:
        patch.setattr(client, "log_artifact", interrupt)
        with pytest.raises(OSError):
            tracking.record(tmp_path, report())
    exp = client.get_experiment_by_name(tracking.EXPERIMENT)
    runs = client.search_runs([exp.experiment_id])
    assert len(runs) == 3 and all(r.info.status == "FAILED" for r in runs)
    with ThreadPoolExecutor(max_workers=2) as pool:
        a, b = pool.map(lambda _: tracking.record(tmp_path, report()), range(2))
    assert a == b
    assert len(client.search_runs([exp.experiment_id], "attributes.status = 'FINISHED'")) == 3


def test_external_artifacts_refused(tmp_path):
    client = site_experiments.client_for(tmp_path)
    client.create_experiment(tracking.EXPERIMENT, artifact_location=(tmp_path / "other").as_uri())
    with pytest.raises(ValueError):
        tracking.record(tmp_path, report())


def test_blind_review_keeps_both_scripts_and_redacts_evidence():
    sample=report()
    sample["purpose"]=True
    sample["summary"]["agent"].update(reproduction_rate=100,review_ms=15,rejected=1,held=0,suppressed=1)
    row=sample["cases"][0]
    row["previous_regression"]=row["regression"]
    row["agent"]["review"]=dict(status="aligned",ms=15,reason="secret",original_alert=True)
    data=tracking._payload(sample)
    assert data["summary"]["agent"]["reproduction_rate"]==100
    assert data["cases"][0]["previous_regression"]==data["cases"][0]["regression"]
    assert data["cases"][0]["review"]==dict(status="aligned",ms=15,original_alert=True)
    assert "secret" not in json.dumps(data)
