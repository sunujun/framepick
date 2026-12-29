"""QA tracking must never export prompts, URLs, image files or free-form answers."""
import json
from pathlib import Path
from urllib.parse import urlsplit, unquote

import pytest

import qa_tracking as tracking
import site_experiments


METHODS = ("playwright", "hybrid", "ai", "generic", "assisted")


def example():
    cases = []
    for idx, version in enumerate(("c9a4620", "4142daa")):
        row = dict(
            id=f"{idx+1:03d}", scenario="scroll-restore", version=version,
            truth=not idx, control=False, images={"before": "a"*64, "after": "b"*64},
            browser_ms=10, assert_ms=1, evidence="secret", url="http://127.0.0.1/secret",
            goal="secret", checks=[dict(passed=bool(idx), source="scenario", detail="secret")],
            selector="#secret", observations={"content": "secret"},
        )
        for method in METHODS:
            row[method] = dict(defect=not idx, ms=11, reason="secret")
        row["ai"]["defect"] = None
        cases.append(row)
    stats = dict(tp=1, fp=0, tn=1, fn=0, recall=100, fpr=0, abstained=0,
                 total_ms=22.1, mean_ms=11.05, debug="secret")
    summary = {m: dict(stats) for m in METHODS}
    summary["ai"].update(tp=0, fn=1, recall=0, abstained=2)
    summary.update(load_ms=100, browser_ms=3, elapsed_ms=155, evidence="secret")
    protocol = dict(engines={"chromium": "160.0.8195.19", "webkit": "27.2"},
                    node="v22.13.1", revisions=["1"*40,"2"*40], seed=42, temperature=0,
                    weights_sha256="a"*64, judge_sha256="b"*64, fusion="union-v1",
                    scenario_sha256="f"*64, runner_sha256="c"*64, board_sha256="d"*64,
                    model_sha256="e"*64, code_sha256="c"*64, url="https://secret.test",
                    prompt="secret", text="secret", path="/Users/secret", goal="secret",
                    nested={"selector": "#secret"})
    return dict(id="20261228-123456-abcdef01", mode="fold", model="Qwen3-VL-4B-Instruct · Q4_K_M",
                status="complete", cases=cases, summary=summary, protocol=protocol,
                title="secret", error="secret")


def test_local_anonymous_run_and_retry(tmp_path, monkeypatch):
    monkeypatch.setenv("MLFLOW_TRACKING_URI", (tmp_path/"other").as_uri())
    data = tmp_path/"로컬 QA"
    report = example()
    result = tracking.record(data, report)
    assert result == tracking.record(data, {**report, "tracking": result})
    assert set(result["children"]) == set(METHODS)
    client = site_experiments.client_for(data)
    experiment = client.get_experiment_by_name("Framepick - UI QA")
    assert result["experiment_id"] == experiment.experiment_id
    runs = client.search_runs([experiment.experiment_id])
    assert len(runs) == 6
    assert not (tmp_path/"other").exists()
    parent = client.get_run(result["parent_id"])
    assert parent.data.metrics["hybrid.recall"] == 100
    assert parent.data.metrics["elapsed_ms"] == 155
    for name, rid in result["children"].items():
        child = client.get_run(rid)
        assert child.data.tags["mlflow.parentRunId"] == parent.info.run_id
        assert child.data.metrics["mean_ms"] == 11.05
        assert child.data.metrics["recall"] == report["summary"][name]["recall"]
    for run in runs:
        assert run.info.status == "FINISHED"
        assert "secret" not in str(run.data)
        path = Path(unquote(urlsplit(run.info.artifact_uri).path))
        assert path.resolve().is_relative_to(data.resolve())
        for file in path.rglob("*"):
            if file.is_file():
                assert file.suffix == ".json"
                assert "secret" not in file.read_text()
    root = Path(unquote(urlsplit(parent.info.artifact_uri).path))
    protocol = json.loads((root/"protocol.json").read_bytes())
    assert protocol["code_sha256"] == "c"*64
    assert protocol["engines"] == report["protocol"]["engines"]
    assert protocol["node"] == "v22.13.1"
    assert protocol["revisions"] == ["1"*40,"2"*40]
    cases = json.loads((root/"cases.json").read_bytes())
    assert cases[0]["images"] == report["cases"][0]["images"]
    assert cases[0]["ai"]["defect"] is None
    assert cases[0]["scenario"] == "scroll-restore"
    assert json.loads((root/"summary.json").read_bytes())["ai"]["abstained"] == 2
    report["summary"]["elapsed_ms"] += 10
    with pytest.raises(ValueError):
        tracking.record(data, report)
    assert len(client.search_runs([experiment.experiment_id])) == 6


def test_partial_write_is_failed_and_can_retry(tmp_path, monkeypatch):
    client = site_experiments.client_for(tmp_path)
    monkeypatch.setattr(site_experiments, "client_for", lambda data: client)
    def fail(*args, **kwargs):
        raise OSError("offline test")
    with monkeypatch.context() as patch:
        patch.setattr(client, "log_artifact", fail)
        with pytest.raises(OSError, match="offline test"):
            tracking.record(tmp_path, example())
    exp = client.get_experiment_by_name(tracking.EXPERIMENT)
    runs = client.search_runs([exp.experiment_id])
    assert runs and all(r.info.status == "FAILED" for r in runs)
    result = tracking.record(tmp_path, example())
    assert client.get_run(result["parent_id"]).info.status == "FINISHED"


def test_refuse_external_artifacts(tmp_path):
    client = site_experiments.client_for(tmp_path)
    other = tmp_path / "external"
    client.create_experiment(tracking.EXPERIMENT, artifact_location=other.as_uri())
    with pytest.raises(ValueError):
        tracking.record(tmp_path, example())
    assert not other.exists()


@pytest.mark.parametrize("field,value", [("status", "running"), ("mode", "custom"),
                                          ("id", "x' OR tags.key = 'a"), ("cases", [])])
def test_reject_before_tracking(tmp_path, field, value):
    report = example()
    report[field] = value
    with pytest.raises(ValueError):
        tracking.record(tmp_path, report)
    assert not (tmp_path/"mlflow").exists()


def test_v2_anonymous_dom_and_regression_provenance(tmp_path):
    report=example()
    for key in ('explored','verified'):
        report['summary'][key]=dict(report['summary']['playwright'])
        for row in report["cases"]:
            row[key]=dict(row["playwright"])
            row["probe"]=dict(kind="scroll",defect=row["truth"],reason="secret",ms=1.2,plan_ms=4)
    report["regression"]=dict(generated=1,ms=150,sha256="b"*64,results=[
        dict(scenario="scroll-restore",kind="scroll",before="fail",after="pass",before_ms=50,
             after_ms=60,source="secret")])
    t=tracking.record(tmp_path,report)
    assert t==tracking.record(tmp_path,report)
    assert len(t['children'])==7
    client=site_experiments.client_for(tmp_path)
    r=client.get_run(t["parent_id"])
    assert r.data.metrics["regression.confirmed"]==1
    assert r.data.metrics["regression.generated"]==1
    assert r.data.metrics["dom.inconclusive"]==0
    root=Path(unquote(urlsplit(r.info.artifact_uri).path))
    assert json.loads((root/"regression.json").read_text())["sha256"]=="b"*64
    assert all("secret" not in f.read_text() for f in root.glob("*.json"))
