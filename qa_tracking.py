"""Anonymized, retry-safe recording of finished Fold benchmarks in local MLflow."""

import fcntl
import hashlib
import json
import math
import re
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import site_experiments as tracking

EXPERIMENT = "Framepick - UI QA"
METHODS = ("playwright", "hybrid", "ai", "generic", "assisted")
V2_METHODS = METHODS + ("explored", "verified")
SCORES = ("tp", "tn", "fp", "fn", "recall", "fpr", "abstained", "total_ms", "mean_ms")
TIMES = ("load_ms", "elapsed_ms", "browser_ms")
HASHES = ("weights", "model", "code", "prompt", "scenario", "runner", "judge", "board", "probe", "planner", "discover", "plan_prompt", "generator")


def _text(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("QA 실험의 식별자 또는 해시 형식이 잘못됐습니다.")
    return value


def _number(value):
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError("QA 실험 측정값을 확인하세요.")
    return value


def _protocol(source):
    # Free-form metadata can contain selectors, task instructions, or local paths.
    result = {}
    for name in HASHES:
        key = name + "_sha256"
        if key in source:
            result[key] = _text(source[key], r"[0-9a-f]{64}")
    for key in ("temperature", "seed"):
        if key in source:
            result[key] = _number(source[key])
    if "revisions" in source:
        result["revisions"] = [_text(v, r"[0-9a-f]{40}") for v in source["revisions"]]
    if "engines" in source:
        result["engines"] = {
            k: _text(v, r"[0-9]+(?:\.[0-9]+)*")
            for k, v in source["engines"].items() if k in ("chromium", "webkit", "firefox")
        }
    if "node" in source:
        result["node"] = _text(source["node"], r"v?[0-9]+(?:\.[0-9]+)*")
    if "fusion" in source:
        result["fusion"] = _text(source["fusion"], r"[a-z0-9_-]{1,40}")
    return result


def _case(row,methods):
    safe = dict(id=_text(row["id"], r"[0-9]{3,}"),
                scenario=_text(row["scenario"], r"[a-zA-Z0-9_-]{1,96}"),
                version=_text(row["version"], r"c9a4620|4142daa"),
                images={k: _text(row["images"][k], r"[0-9a-f]{64}") for k in ("before", "after")})
    for key in ("control", "truth"):
        if type(row[key]) is not bool:
            raise ValueError("Fold의 대조군 여부와 정답이 필요합니다.")
        safe[key] = row[key]
    for key in ("browser_ms", "assert_ms"):
        if key in row:
            safe[key] = _number(row[key])
    if "explored" in methods:
        probe=row["probe"]
        flag=probe["defect"]
        if flag is not None and type(flag) is not bool:
            raise ValueError("DOM 검사 결과 오류")
        safe["probe"]=dict(kind=_text(probe["kind"],r"[a-z-]{1,32}"),defect=flag,
                           ms=_number(probe["ms"]),plan_ms=_number(probe["plan_ms"]))
    for key in methods:
        verdict = row[key]["defect"]
        if type(verdict) is not bool and not (key == "ai" and verdict is None):
            raise ValueError("Fold 검사 결과를 확인하세요.")
        safe[key] = {"defect": verdict, "ms": _number(row[key]["ms"])}
    return safe


def _payload(report):
    if report.get("mode") != "fold" or report.get("status") != "complete" or not report.get("cases"):
        raise ValueError("완료된 Fold 검사만 기록할 수 있습니다.")
    methods=V2_METHODS if "explored" in report["summary"] else METHODS
    cases = [_case(row,methods) for row in report["cases"]]
    source = report["summary"]
    summary = {k: _number(source[k]) for k in TIMES}
    for name in methods:
        summary[name] = {
            k: None if k in ("fpr", "recall") and source[name][k] is None
            else _number(source[name][k]) for k in SCORES
        }
    payload=dict(id=_text(report["id"], r"[a-zA-Z0-9_-]{1,96}"),
                model=_text(report["model"], r"[a-zA-Z0-9 ·_.()+-]{1,96}"),
                protocol=_protocol(report["protocol"]), summary=summary, cases=cases)


    if "explored" in methods:
        r=report["regression"]
        results=[dict(scenario=_text(m["scenario"],r"[a-zA-Z0-9_-]{1,96}"),
                      kind=_text(m["kind"],r"[a-z-]{1,32}"),
                      before=_text(m["before"],r"pass|fail|error"),
                      after=_text(m["after"],r"pass|fail|error"),
                      before_ms=_number(m["before_ms"]),after_ms=_number(m["after_ms"]))
                 for m in r["results"]]
        if len(results)!=r["generated"]:
            raise ValueError("회귀 테스트 결과가 누락되었습니다.")
        payload["regression"]=dict(generated=len(results),ms=_number(r["ms"]),results=results,
              sha256=_text(r["sha256"],r"[0-9a-f]{64}") if results else None)
    return payload


def _existing(client, experiment, report_id, fingerprint, methods):
    previous = client.search_runs(
        [experiment],
        filter_string=f"tags.qa_report_id = '{report_id}' AND attributes.status = 'FINISHED'",
        max_results=1,
    )
    if not previous:
        return None
    parent = previous[0]
    if parent.data.tags.get("qa_digest") != fingerprint:
        raise ValueError("같은 ID로 다른 QA 결과가 기록되어 있습니다.")
    children = {m: parent.data.tags["qa_child_" + m] for m in methods}
    for child in children.values():
        run = client.get_run(child)
        if (run.info.status != "FINISHED" or run.info.lifecycle_stage != "active"
                or run.data.tags.get("mlflow.parentRunId") != parent.info.run_id):
            raise ValueError("기존 QA 결과에 연결된 하위 실험을 확인하세요.")
    return dict(experiment_id=experiment, parent_id=parent.info.run_id, children=children)


def _store(client, experiment, safe, fingerprint):
    tags = {"mlflow.user": "framepick-local", "mlflow.source.name": "Framepick"}
    params = dict(model=safe["model"], cases=len(safe["cases"]), score_unit="percent",
                  time_unit="milliseconds", ai_abstention="no_added_alert")
    params.update({k: v for k, v in safe["protocol"].items() if not isinstance(v, (list, dict))})
    parent = client.create_run(
        experiment, run_name=f"Fold · {len(safe['cases'])} screens",
        tags={**tags, "qa_report_id": safe["id"], "qa_digest": fingerprint},
    ).info.run_id
    children = {}
    try:
        summary = safe["summary"]
        combined = {k: summary[k] for k in TIMES}
        methods=METHODS
        if "regression" in safe:
            methods=V2_METHODS
            replay=safe["regression"]
            combined.update({
                "regression.generated":replay["generated"],
                "regression.confirmed":sum(r["before"]=="fail" and r["after"]=="pass" for r in replay["results"]),
                "regression.errors":sum("error" in (r["before"],r["after"]) for r in replay["results"]),
                "regression.ms":replay["ms"],
                "explored.with_regression_ms":round(summary["explored"]["total_ms"]+replay["ms"],2),
                "dom.inconclusive":sum(c["probe"]["defect"] is None for c in safe["cases"]),
                "dom.ms":round(sum(c["probe"]["ms"] for c in safe["cases"]),2),
                "planning.ms":round(sum(c["probe"]["plan_ms"] for c in safe["cases"]),2),
            })
        for method in methods:
            child = client.create_run(experiment, run_name=method,
                                      tags={**tags, "mlflow.parentRunId": parent}).info.run_id
            children[method] = child
            metrics = {k: v for k, v in summary[method].items() if v is not None}
            tracking.log(client, child, {**params, "method": method}, metrics, {})
            combined.update({f"{method}.{k}": v for k, v in metrics.items()})
        tracking.log(client, parent, params, combined, {"qa_child_"+k: v for k, v in children.items()})
        with TemporaryDirectory() as folder:
            for key in ("cases", "protocol", "summary", "regression"):
                if key not in safe:
                    continue
                path = Path(folder) / (key + ".json")
                path.write_text(json.dumps(safe[key], indent=2, allow_nan=False), encoding="utf-8")
                client.log_artifact(parent, str(path))
        for run_id in (*children.values(), parent):
            client.set_terminated(run_id)
    except BaseException:
        for run_id in (*children.values(), parent):
            with suppress(Exception):
                client.set_terminated(run_id, status="FAILED")
        raise
    return dict(experiment_id=experiment, parent_id=parent, children=children)


def record(data: Path, report: dict) -> dict:
    """Use an explicit per-library SQLite store and a local artifact destination."""
    safe = _payload(report)
    fingerprint = hashlib.sha256(json.dumps(safe, sort_keys=True).encode()).hexdigest()
    store = (Path(data) / "mlflow").resolve()
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    # A web retry can overlap the original worker. Serialize lookup and creation.
    with (store / "qa.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        client = tracking.client_for(data)
        root = (store / "artifacts" / "ui-qa").resolve()
        exp = client.get_experiment_by_name(EXPERIMENT)
        if exp is None:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            experiment = client.create_experiment(EXPERIMENT, artifact_location=root.as_uri())
        elif exp.artifact_location != root.as_uri():
            raise ValueError("QA 실험 저장 위치가 현재 로컬 라이브러리와 다릅니다.")
        else:
            experiment = exp.experiment_id
        return (_existing(client, experiment, safe["id"], fingerprint,
                          V2_METHODS if "regression" in safe else METHODS)
                or _store(client, experiment, safe, fingerprint))
