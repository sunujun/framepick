"""Synthetic, offline checks of independent scoring and split report integrity."""
import pytest

from evaluation import verify_split as audit


def sample(i, truth, calls, *, raw=None, reached=True, error=False):
    row = dict(id=f"{i:03}", truth=truth, build="before", scenario=f"fixture-{i}",
               version="a" * 40, project="Synthetic")
    for method, n in zip(audit.METHODS, calls, strict=True):
        item = dict(model_calls=n, reached=reached, raw=raw, defect=raw if reached else None,
                    ms=7, steps=[], review=dict(ms=1, original_alert=raw is True, reason="private text",
                                               status="incomplete" if error else "aligned"))
        if error:
            item.update(error=True, route=[], finished=False)
            item["review"]["reason"] = "test failure"
        elif method == "agent":
            item["proof"] = dict(mode="hybrid" if n else "browser", reason="private text")
        row[method] = item
        if raw:
            red = dict(ms=3, status="red")
            replay = dict(before=red, after=dict(ms=4, status="green"), source=red,
                          verified=truth and reached, sha256="a" * 64)
            prefix = "previous_" if method == "previous" else ""
            row[prefix + "regression"] = replay
            row[prefix + "generation_ms"] = 1
    return row


@pytest.mark.parametrize("method,calls,browser", [("previous", 8, 1), ("agent", 3, 2)])
def test_benchmark_counts_calls_even_on_failure_but_excludes_errors_from_browser_only(method, calls, browser):
    from evaluation import split_benchmark as benchmark

    rows = [sample(1, True, (4, 0), raw=True), sample(2, False, (2, 1), raw=True, reached=False),
            sample(3, False, (0, 0), raw=False), sample(4, True, (0, 0), reached=False, error=True),
            sample(5, False, (2, 2), reached=False, error=True)]
    stats = audit.metrics(rows, method, 10)
    assert stats == benchmark.summarize(rows, method, 10)
    assert (stats["model_calls"], stats["browser_only"]) == (calls, browser)
    assert (stats["recall"], stats["fpr"], stats["unresolved_rate"]) == (50, 33.33, 60)
    assert (stats["off_route_fp"], stats["generated"], stats["reproduction_rate"]) == (1, 2, 50)
    assert (stats["total_ms"], stats["end_to_end_ms"]) == (45, 61)
    assert benchmark.FILES == audit.FILES
    assert benchmark.GROUPS == audit.GROUPS == "vwx"
    assert benchmark.FRESH == audit.FRESH_GROUPS == ("y", "z", "aa")


@pytest.mark.parametrize("calls", [True, -1, 1.0, "0", None])
def test_corrupt_call_counts_rejected_even_for_errors(calls):
    for method in audit.METHODS:
        with pytest.raises(ValueError, match="model_calls"):
            audit.split_fields(dict(model_calls=calls, error=True), method)


def test_proof_is_private_and_only_on_non_error_agent_observations():
    row = sample(1, False, (1, 0), raw=False)
    for method in audit.METHODS:
        audit.split_fields(row[method], method)
    with pytest.raises(ValueError, match="proof"):
        audit.split_fields(row["agent"], "previous")
    with pytest.raises(ValueError, match="proof"):
        audit.split_fields(row["previous"], "agent")
    for bad in (None, {}, dict(mode="other", reason="test"), dict(mode="browser", reason=" "),
                dict(mode="hybrid", reason="private text"), dict(mode="browser", reason="different")):
        with pytest.raises(ValueError, match="proof"):
            audit.split_fields(dict(row["agent"], proof=bad), "agent")

    summary = {m: audit.metrics([row], m, 1) for m in audit.METHODS}
    payload = audit.recovery.sanitized(dict(id="example", protocol={}, cases=[row]), summary)
    assert payload["summary"]["agent"]["browser_only"] == 1
    assert "private text" not in str(payload)
    assert "model_calls" not in str(payload["cases"])


def test_partial_and_final_reports_reject_counter_tampering_without_calling_mlflow(monkeypatch):
    key = "20261201-000000-aaaaaaaa"
    rows = [sample(1, False, (0, 0), reached=False, error=True),
            sample(2, False, (1, 2), reached=False, error=True)]
    rows[1].update(scenario=rows[0]["scenario"], build="after", version="b" * 40)
    refs = [({k: v for k, v in r.items() if k not in audit.METHODS}, ["key:Tab"], {}) for r in rows]
    report = dict(id=key, mode="benchmark", discovery=True, purpose=True, recovery=True,
                  separate=True, cases=rows, status="running", protocol={}, loads=dict(previous=1),
                  total=4, done=2, summary={})
    monkeypatch.setattr(audit, "read", lambda _: report)

    def references(protocol, fresh, baseline=None):
        assert protocol == {} and not fresh and baseline is None
        return refs, audit.ROOT

    monkeypatch.setattr(audit, "references", references)
    monkeypatch.setattr(audit.previous, "template", lambda _: "audit/discovery.mjs")
    agents = [r.pop("agent") for r in rows]
    assert audit.verify(key, partial=True)["done"] == 2
    with pytest.raises(ValueError, match="Run status"):
        audit.verify(key)

    for row, agent in zip(rows, agents, strict=True):
        row["agent"] = agent
    report["loads"]["agent"] = 1
    report.update(status="complete", done=4, summary={m: audit.metrics(rows, m, 1) for m in audit.METHODS})
    assert audit.verify(key, partial=True)["summary"]["agent"]["model_calls"] == 2
    with pytest.raises(ValueError, match="MLflow"):
        audit.verify(key)
    report["summary"]["previous"]["browser_only"] = 1
    with pytest.raises(ValueError, match="browser_only"):
        audit.verify(key, partial=True)


def test_benchmark_export_matches_auditor_without_live_tracking():
    import discovery_tracking

    projects = {task["project"] for group in audit.GROUPS
                for task in audit.read(audit.CASES / group / "cases.json")}
    assert projects and projects.issubset(discovery_tracking.PROJECTS)
    row = sample(1, True, (2, 0), raw=True)
    row["project"] = sorted(projects)[0]
    summary = {m: audit.metrics([row], m, 1) for m in audit.METHODS}
    report = dict(id="20261201-000000-aaaaaaaa", status="complete", mode="benchmark",
                  cases=[row], protocol={"model": "qwen4"}, summary=summary)
    assert discovery_tracking._payload(report) == audit.recovery.sanitized(report, summary)


def test_fresh_cohort_uses_two_letter_group_and_cannot_be_forged(monkeypatch):
    from unittest.mock import MagicMock

    folder = MagicMock()
    files = {name: MagicMock() for name in ("reference.json", "fresh.json", "final.json")}
    folder.__truediv__.side_effect = files.__getitem__
    monkeypatch.setattr(audit, "WORK", folder)
    pins = {files["reference.json"]: "1" * 64, files["fresh.json"]: "2" * 64, files["final.json"]: "4" * 64}
    monkeypatch.setattr(audit, "digest", lambda paths: pins[paths[0]])
    first, second = (dict(reference_sha256=tag * 64) for tag in "12")
    assert audit.cohort(dict(reference_sha256="4"*64)) == (("ab","ac","ad"),files["final.json"])
    assert audit.cohort(first) == ("vwx", files["reference.json"])
    for explicit in (True, False):
        assert audit.cohort(second, explicit) == (("y", "z", "aa"), files["fresh.json"])
    with pytest.raises(ValueError, match="reference_sha256"):
        audit.cohort(first, fresh=True)
    with pytest.raises(ValueError, match="reference_sha256"):
        audit.cohort(dict(reference_sha256="3" * 64))


def test_pinned_runner_version_is_independent_of_cohort(monkeypatch):
    from unittest.mock import MagicMock

    assert audit.FILES == (*audit.LEGACY_FILES, "audit/evidence.mjs")
    assert audit.LEGACY_FILES == (*audit.recovery.FILES, "vl_engine.py", "evidence.py",
                                 "evaluation/split_benchmark.py")
    monkeypatch.setattr(audit.previous, "template", lambda _: "import 'audit/discovery.mjs'")
    source = MagicMock()
    entry = source / "audit/evidence.mjs"
    entry.is_symlink.return_value = False
    baseline = "import 'audit/recovery.mjs'"
    for current in (True, False):
        entry.is_file.return_value = current
        assert audit.runner_files(source) == (audit.FILES if current else audit.LEGACY_FILES)
        assert audit.regression_scripts(source) == dict(
            previous=baseline, agent="import 'audit/evidence.mjs'" if current else baseline)
    entry.is_symlink.return_value = True
    with pytest.raises(ValueError, match="Linked evidence"):
        audit.runner_files(source)


def test_local_report_formats_percent_changes_and_percentage_points_separately():
    from evaluation.split_report import metric
    stats = dict(previous=dict(mean_ms=6664.43,unresolved_rate=62.50,unresolved=15,count=24),
                 agent=dict(mean_ms=3825.51,unresolved_rate=45.83,unresolved=11,count=24))
    assert "-42.6%" in metric("시간","mean_ms",None,stats)
    assert "-16.67%p" in metric("미판정률","unresolved_rate",("unresolved","count"),stats)
