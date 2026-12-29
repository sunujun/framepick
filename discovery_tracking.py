"""Log completed outcome-only UI discovery comparisons to the library-local MLflow store."""

import fcntl
import hashlib
import json
from contextlib import suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from journey_tracking import METRICS as JOURNEY_METRICS, _flag, _number, _protocol, _token
import site_experiments as tracking


EXPERIMENT = "Framepick - UI discovery"
METHODS = ("previous", "agent")
PROJECTS = ("UXID Lab", "Accessible Modal Window", "W3C ARIA Authoring Practices",
            "VTC Visualizer", "Maio OS", "55 Malin Road", "FocusDrop",
            "ANC 2B01", "Hillard Electric", "JLJ Homepage", "Okane App", "Ratna Jagadeesh Portfolio",
            "Hailey Device Repair", "bylx.dev", "Chris Son Portfolio",
            "Montucky Moonshine", "LUMEN Gallery",
            "Singh Studio", "CS Equity AI", "Marketplace Legal Practice", "Kariri Portfolio",
            "Free for Creators", "Pandion Plots",
            "Voces con Color", "Hans Cho", "Talon Construction Company", "Halo Quotes", "2DATO",
            "Sundara Investment Group", "Notch Apple", "Ascend Roofing Group",
            "Party Tales", "Alliance Train Schedule",
            "Arth Atelier", "The Thinking Specimen", "Mortgage Tool Kit",
            "K to Career", "Krishnasankar", "Prof. Volk’s Office", "Srikant FlyRank AI Capstone",
            "GS Sandhu Portfolio", "KASH Training Platform",
            "Cabrera Elite Baseball", "Odometer", "Paolo Diomede",
            "Resilience Remodeling", "Jerry Rowlins Portfolio", "LEE Portfolio",
            "Saung Hadis", "Ride Bangla Digital Card", "2240 Releases",
            "PJ Trades", "Redline Site Services", "Isaiah Boyd Portfolio",
            "Classic Dinner Resort", "Digital Resume", "ACR Engineering",
            "Elia Baisch", "UCAS Engineering", "CAPTA",
            "Aggarwal Jewellers", "Felicia Funay", "Keerthi Sreenivas",
            "NeuronCraft.ai", "Filippo Gerbino", "First Year Foundations",
            "305 Luxury Rentals", "ESPRESSO", "Patricio Salazar-Lopez Portfolio",
            "LawnQuote", "LLM-Chess", "心雲基金會",
            "Personae Workspace", "The Wonga Cup", "Luna Executive Chauffeurs",
            "Badathala Jaisurya Portfolio", "Court Procedure Algorithm Guide")
METRICS = JOURNEY_METRICS + (
    "recovery_successes", "recovery_rate", "recovery_wrong", "first_unresolved",
    "recovery_yield", "retry_coverage",
    "model_calls", "browser_only", "unresolved_rate", "retry_count", "keyboard_count", "cross_checked",
    "reproduction_rate", "review_ms", "held", "suppressed", "rejected",
    "alerts", "off_route_alerts", "generated", "verified", "replay_ms", "generation_ms",
    "end_to_end_ms", "reproduced", "timeouts", "precision", "coverage", "attempted", "off_route_fp",
)


def _regression(test):
    if test is None:
        return None
    # Never upload runnable files, source URLs, local paths or test output.
    result = dict(sha256=_token(test["sha256"], r"[a-f0-9]{64}"), verified=_flag(test["verified"]))
    for key in ("source", "before", "after"):
        replay = test[key]
        result[key] = dict(status=_token(replay["status"], "red|green|error"), ms=_number(replay["ms"]))
    return result


def _case(row):
    result = dict(
        id=_token(row["id"], r"[0-9]{3,}"),
        scenario=_token(row["scenario"], r"[a-z0-9][a-z0-9-]{0,95}"),
        version=_token(row["version"], r"[a-f0-9]{40}"),
        build=_token(row["build"], r"before|after"),
        truth=_flag(row["truth"]),
    )
    if row.get("project") in PROJECTS:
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
    result["regression"] = _regression(row.get("regression"))
    for method, key in (("previous","previous_review"),("agent","review")):
        if "review" in row[method]:
            review = row[method]["review"]
            result[key] = dict(status=_token(review["status"], "aligned|target|operation|uncertain|unavailable|incomplete"),
                               original_alert=_flag(review["original_alert"]), ms=_number(review["ms"]))
    if "review" in row["agent"]:
        result["previous_regression"] = _regression(row.get("previous_regression"))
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
    cases = [_case(c) for c in report["cases"]]
    if "memory_sha256" in report["protocol"]:
        # A public evaluation needs no new project-name allowlist or private interaction text.
        for item, raw in zip(cases,report["cases"],strict=True):
            item.pop("project",None)
            for method in METHODS:
                attempts=raw[method].get("retries",[])
                item[method]["retried"]=bool(attempts)
                if (method=="agent" or "scope_sha256" in report["protocol"]) and attempts:
                    item[method]["strategy"]=_token(attempts[0]["mode"],"settle|loading|focus|transition|dismiss|keep|rebind|branch|overlay|notice|literal|reveal")
                    item[method]["initial_sha256"]=[_token(s["sha256"],r"[a-f0-9]{64}") for s in attempts[0]["steps"]]
    if len({c["id"] for c in cases}) != len(cases):
        raise ValueError("화면 탐색 결과의 식별자가 중복됩니다.")
    return dict(id=_token(report["id"], r"[0-9]{8}-[0-9]{6}-[a-f0-9]{8}"),
                protocol=_protocol(report["protocol"]), summary=summary,
                cases=cases)


def _existing(client, experiment, report_id, digest):
    found = client.search_runs(
        [experiment],
        filter_string=f"tags.discovery_report_id = '{report_id}' AND attributes.status = 'FINISHED'",
        max_results=1,
    )
    if not found:
        return None
    parent = found[0]
    if parent.data.tags.get("discovery_digest") != digest:
        raise ValueError("같은 ID로 다른 화면 탐색 결과가 기록되어 있습니다.")
    children = {key: parent.data.tags["discovery_child_" + key] for key in METHODS}
    for method, child in children.items():
        run = client.get_run(child)
        if (run.info.status != "FINISHED" or run.info.lifecycle_stage != "active"
                or run.info.experiment_id != experiment or run.data.params.get("method") != method
                or run.data.tags.get("mlflow.parentRunId") != parent.info.run_id):
            raise ValueError("기존 화면 탐색 실험의 하위 기록을 확인하세요.")
    return dict(experiment_id=experiment, parent_id=parent.info.run_id, children=children)


def _store(client, experiment, payload, digest):
    tags = {"mlflow.user": "framepick-local", "mlflow.source.name": "Framepick"}
    params = dict(**payload["protocol"], cases=len(payload["cases"]),
                  score_unit="percent", time_unit="milliseconds")
    title = "Goal verification" if "review_ms" in payload["summary"]["agent"] else "UI discovery"
    if "unresolved_rate" in payload["summary"]["agent"]:
        title = "Route recovery"
    if "model_calls" in payload["summary"]["agent"]:
        title = "Browser evidence"
    if "resilient_sha256" in payload["protocol"]:
        title = "Keyboard and recovery"
    if "memory_sha256" in payload["protocol"]:
        title = "First attempt evidence and targeted recovery"
    if "scope_sha256" in payload["protocol"]:
        title = "Region-aware targeting and regression replay"
    if "intent_sha256" in payload["protocol"]:
        title = "Goal to executable UI assertions"
    if "baseline_sha256" in payload["protocol"]:
        title = "Development recheck - saved baseline"
    parent = client.create_run(
        experiment, run_name=f"{title} · {params['cases']} cases",
        tags={**tags, "discovery_report_id": payload["id"], "discovery_digest": digest},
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
        tracking.log(client, parent, params, combined, {"discovery_child_"+k: v for k, v in children.items()})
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
    """Publish one finished parent and two child runs, safe for concurrent retries."""
    try:
        payload = _payload(report)
    except (KeyError, TypeError, AttributeError, OverflowError) as exc:
        raise ValueError("화면 탐색 결과의 형식을 확인하세요.") from exc
    digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    store = (Path(data) / "mlflow").resolve()
    if not store.is_relative_to(Path(data).resolve()):
        raise ValueError("실험 저장소가 로컬 라이브러리 바깥을 가리킵니다.")
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (store / "discovery.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        client = tracking.client_for(data)
        root = (store / "artifacts" / "ui-discovery").resolve()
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
