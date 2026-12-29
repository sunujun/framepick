"""Journey logging keeps free-form browser observations on the QA side."""
import json
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest

import journey_tracking as tracking
import site_experiments


def report():
    row = dict(id="001", project="Tempo", scenario="menu-escape", version="a"*40,
               build="before", truth=True, goal="secret", url="https://secret.test")
    summary = {}
    for method in ("single", "guided", "agent"):
        row[method] = dict(reached=True, defect=True, ms=10, reason="secret",
                           steps=[dict(label="secret", image="/Users/secret",
                                       selector="#secret", sha256="b"*64)])
        summary[method] = dict(tp=1, fp=0, tn=0, fn=0, reached=1, count=1,
                               unresolved=0, positives=1, negatives=0, recall=100,
                               fpr=None, evaluated_fpr=None, evaluated_recall=100, mean_ms=10,
                               load_ms=5, total_ms=15, debug="secret")
    row["single"].update(reached=False, defect=None)
    summary["single"].update(tp=0, fn=1, reached=0, unresolved=1, recall=0, evaluated_recall=None)
    return dict(mode="benchmark", status="complete", id="20261228-031000-abcdef12",
                summary=summary, cases=[row], protocol=dict(model="qwen4", seed=42,
                    runner_sha256="c"*64, max_steps=6, prompt="secret", path="/Users/secret"))


def test_local_record_and_idempotent_retry(tmp_path, monkeypatch):
    data = tmp_path / "검사 결과"
    other = tmp_path / "other"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", other.as_uri())
    example = report()
    result = tracking.record(data, example)
    assert tracking.record(data, {**example, "tracking": result}) == result
    assert not other.exists()
    client = site_experiments.client_for(data)
    assert result["experiment_id"] == client.get_experiment_by_name("Framepick - UI journeys").experiment_id
    runs = client.search_runs([result["experiment_id"]])
    assert len(runs) == 4
    assert all(r.info.status == "FINISHED" and "secret" not in str(r.data) for r in runs)
    parent = client.get_run(result["parent_id"])
    assert parent.data.metrics["agent.recall"] == 100
    assert parent.data.metrics["single.unresolved"] == 1
    assert parent.data.metrics["guided.evaluated_recall"] == 100
    assert "single.evaluated_recall" not in parent.data.metrics
    assert parent.data.params["runner_sha256"] == "c"*64
    assert set(result["children"]) == {"single", "guided", "agent"}
    for rid in result["children"].values():
        run = client.get_run(rid)
        assert run.data.tags["mlflow.parentRunId"] == result["parent_id"]
        assert run.data.metrics["total_ms"] == 15
        assert "fpr" not in run.data.metrics
    root = Path(unquote(urlsplit(parent.info.artifact_uri).path))
    assert root.resolve().is_relative_to(data.resolve())
    assert {p.name for p in root.iterdir()} == {"cases.json", "summary.json", "protocol.json"}
    assert all("secret" not in p.read_text() for p in root.iterdir())
    assert json.loads((root / "summary.json").read_bytes())["agent"]["fpr"] is None
    case = json.loads((root / "cases.json").read_bytes())[0]
    assert case["version"] == "a"*40 and case["single"]["defect"] is None
    assert "b"*64 in json.dumps(case["agent"])
    example["summary"]["guided"]["mean_ms"] += 1
    with pytest.raises(ValueError):
        tracking.record(data, example)
    assert len(client.search_runs([result["experiment_id"]])) == 4


def test_partial_failure_retry(tmp_path, monkeypatch):
    client = site_experiments.client_for(tmp_path)
    monkeypatch.setattr(site_experiments, "client_for", lambda data: client)
    def fail(*args):
        raise OSError("interrupted")
    with monkeypatch.context() as patch:
        patch.setattr(client, "log_artifact", fail)
        with pytest.raises(OSError):
            tracking.record(tmp_path, report())
    exp = client.get_experiment_by_name(tracking.EXPERIMENT)
    runs = client.search_runs([exp.experiment_id])
    assert runs and all(r.info.status == "FAILED" for r in runs)
    result = tracking.record(tmp_path, report())
    assert client.get_run(result["parent_id"]).info.status == "FINISHED"


def test_external_artifacts_refused(tmp_path):
    client = site_experiments.client_for(tmp_path)
    client.create_experiment(tracking.EXPERIMENT, artifact_location=(tmp_path / "other").as_uri())
    with pytest.raises(ValueError):
        tracking.record(tmp_path, report())


@pytest.mark.parametrize("field,value", [("status", "running"), ("mode", "live"),
                                         ("id", "invalid'"), ("cases", [])])
def test_invalid_report_before_opening_store(tmp_path, field, value):
    with pytest.raises(ValueError):
        tracking.record(tmp_path, {**report(), field: value})
    assert not (tmp_path / "mlflow").exists()


def test_redaction_of_other_projects_and_untrusted_step_metadata():
    sample = report()
    row = sample["cases"][0]
    row["project"] = "secret"
    row["guided"]["route"] = ["click:secret"]
    sample["summary"]["agent"]["secret"] = 42
    assert "secret" not in json.dumps(tracking._payload(sample))


@pytest.mark.parametrize("field,value", [("count", 2), ("mean_ms", float("nan")),
                                         ("total_ms", -1), ("reached", True)])
def test_invalid_summary_rejected_before_write(tmp_path, field, value):
    sample = report()
    sample["summary"]["agent"][field] = value
    with pytest.raises(ValueError):
        tracking.record(tmp_path, sample)
    assert not (tmp_path / "mlflow").exists()


def test_concurrent_retry_produces_one_run_family(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    sample = report()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: tracking.record(tmp_path, sample), range(2)))
    assert results[0] == results[1]
    client = site_experiments.client_for(tmp_path)
    assert len(client.search_runs([results[0]["experiment_id"]])) == 4
