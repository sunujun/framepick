"""Record completed multi-step UI comparisons in a library-local MLflow store."""

import fcntl
import hashlib
import json
import math
import re
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import site_experiments as tracking


EXPERIMENT = "Framepick - UI journeys"
METHODS = ("single", "guided", "agent")
PROJECTS = ("Tempo", "a11y-dialog", "GLightbox", "Engineering Portfolio", "focus-trap", "QR Snapper")
METRICS = (
    "recall", "fpr", "evaluated_fpr", "evaluated_recall", "tp", "fp", "tn", "fn", "reached", "count",
    "unresolved", "positives", "negatives", "total_ms", "mean_ms", "load_ms",
)


def _token(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value):
        raise ValueError("화면 탐색 실험의 식별자 또는 해시를 확인하세요.")
    return value


def _number(value):
    if type(value) not in (int, float) or value < 0 or not math.isfinite(value):
        raise ValueError("화면 탐색 실험의 수치를 확인하세요.")
    return value


def _flag(value):
    if type(value) is not bool:
        raise ValueError("화면 탐색 실험의 판정값을 확인하세요.")
    return value


def _protocol(source):
    # Never forward arbitrary metadata or paths to models, snapshots or scripts.
    result = {}
    for name, value in source.items():
        if re.fullmatch(r"[a-z][a-z0-9_]{0,63}_sha256", name):
            result[name] = _token(value, r"[0-9a-f]{64}")
        elif name in ("seed", "max_steps", "temperature"):
            result[name] = _number(value)
        elif name == "model":
            result[name] = _token(value, r"[A-Za-z0-9][A-Za-z0-9._+-]{0,95}(?: · Q[0-9A-Z_]{1,16})?")
    return result


def _case(row):
    result = dict(
        id=_token(row["id"], r"[0-9]{3,}"),
        scenario=_token(row["scenario"], r"[a-z0-9][a-z0-9-]{0,95}"),
        version=_token(row["version"], r"[a-f0-9]{40}"),
        build=_token(row["build"], r"before|after"),
        truth=_flag(row["truth"]),
    )
    if row["project"] in PROJECTS:
        result["project"] = row["project"]
    for method in METHODS:
        test = row[method]
        steps = test.get("steps", [])
        result[method] = dict(
            reached=_flag(test["reached"]),
            defect=None if test["defect"] is None else _flag(test["defect"]),
            ms=_number(test["ms"]),
            # The first frame may precede all actions. Do not count it as a click.
            frame_count=len(steps),
            step_sha256=[_token(s["sha256"], r"[0-9a-f]{64}") for s in steps if s.get("sha256")],
        )
    return result


def _payload(report):
    if report.get("status") != "complete" or report.get("mode") != "benchmark" or not report.get("cases"):
        raise ValueError("완료된 화면 탐색 벤치마크만 기록할 수 있습니다.")
    summary = {}
    for method in METHODS:
        source = report["summary"][method]
        if source["count"] != len(report["cases"]):
            raise ValueError("실험 요약의 화면 수와 실제 검사 건수가 다릅니다.")
        summary[method] = {
            key: None if value is None else _number(value)
            for key, value in source.items() if key in METRICS
        }
    return dict(id=_token(report["id"], r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}"),
                protocol=_protocol(report["protocol"]), summary=summary,
                cases=[_case(c) for c in report["cases"]])


def _existing(client, experiment, report_id, digest):
    found = client.search_runs(
        [experiment],
        filter_string=f"tags.journey_report_id = '{report_id}' AND attributes.status = 'FINISHED'",
        max_results=1,
    )
    if not found:
        return None
    parent = found[0]
    if parent.data.tags.get("journey_digest") != digest:
        raise ValueError("같은 ID로 다른 화면 탐색 결과가 기록되어 있습니다.")
    children = {key: parent.data.tags["journey_child_" + key] for key in METHODS}
    for child in children.values():
        run = client.get_run(child)
        if (run.info.status != "FINISHED" or run.info.lifecycle_stage != "active"
                or run.data.tags.get("mlflow.parentRunId") != parent.info.run_id):
            raise ValueError("기존 화면 탐색 실험의 하위 기록을 확인하세요.")
    return dict(experiment_id=experiment, parent_id=parent.info.run_id, children=children)


def _store(client, experiment, payload, digest):
    tags = {"mlflow.user": "framepick-local", "mlflow.source.name": "Framepick"}
    params = dict(**payload["protocol"], cases=len(payload["cases"]),
                  score_unit="percent", time_unit="milliseconds")
    parent = client.create_run(
        experiment, run_name=f"UI journeys · {params['cases']} cases",
        tags={**tags, "journey_report_id": payload["id"], "journey_digest": digest},
    ).info.run_id
    children = {}
    try:
        combined = {}
        for method in METHODS:
            child = client.create_run(experiment, run_name=method,
                                      tags={**tags, "mlflow.parentRunId": parent}).info.run_id
            children[method] = child
            # An undefined rate is distinct from 0%. JSON preserves the null.
            metrics = {k: v for k, v in payload["summary"][method].items() if v is not None}
            tracking.log(client, child, {**params, "method": method}, metrics, {})
            combined.update({f"{method}.{k}": v for k, v in metrics.items()})
        tracking.log(client, parent, params, combined, {"journey_child_"+k: v for k, v in children.items()})
        with TemporaryDirectory() as folder:
            for name in ("protocol", "cases", "summary"):
                path = Path(folder) / (name + ".json")
                path.write_text(json.dumps(payload[name], indent=2, allow_nan=False), encoding="utf-8")
                client.log_artifact(parent, str(path))
        for run in (*children.values(), parent):
            client.set_terminated(run)
    except BaseException:
        for run in (*children.values(), parent):
            with suppress(Exception):
                client.set_terminated(run, status="FAILED")
        raise
    return dict(experiment_id=experiment, parent_id=parent, children=children)


def record(data: Path, report: dict) -> dict:
    """Publish one finished parent and three child runs, safe for concurrent retries."""
    payload = _payload(report)
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    store = (Path(data) / "mlflow").resolve()
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (store / "journeys.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        client = tracking.client_for(data)
        root = (store / "artifacts" / "ui-journeys").resolve()
        if not root.is_relative_to(store):
            raise ValueError("화면 탐색 실험의 저장 폴더를 확인하세요.")
        exp = client.get_experiment_by_name(EXPERIMENT)
        if exp is None:
            root.mkdir(mode=0o700, parents=True, exist_ok=True)
            experiment = client.create_experiment(EXPERIMENT, artifact_location=root.as_uri())
        elif exp.artifact_location != root.as_uri():
            raise ValueError("화면 탐색 실험의 저장 위치가 현재 로컬 라이브러리와 다릅니다.")
        else:
            experiment = exp.experiment_id
        return (_existing(client, experiment, payload["id"], digest)
                or _store(client, experiment, payload, digest))
