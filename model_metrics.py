"""Paired screenshot classification scores and local-only MLflow comparisons."""

import csv
import math
import statistics
from collections import Counter
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import compare_signals as signals
import site_experiments as tracking
from compare_models import (
    CONSENSUS,
    LAZY,
    LOW_MEMORY,
    NAMES,
    QUEUED,
    ROUTERS,
    SWITCH_FIELDS,
)
from vision import CATEGORIES

EXPERIMENT = "Framepick - Vision model comparison"
# The report also contains page addresses, local file paths and free-form notes.
# Export only reproducibility settings chosen by the runner.
_SETTINGS = {
    "dataset_sha256",
    "prompt_sha256",
    "protocol",
    "machine",
    "os",
    "ram_gib",
    "runtime",
    "temperature",
    "seed",
    "context",
    "max_edge",
    "sample_interval_ms",
    "warmup",
    "metric",
    "input",
    "repeats",
    "timing_check",
    "timing_valid",
}
_WEIGHTS = {
    "revision",
    "weights_sha256",
    "projector_sha256",
    "quantization",
    "projector",
    "order",
    "review_revision",
    "review_weights_sha256",
    "review_projector_sha256",
    "policy",
    "threshold",
    "top_logprobs",
    "calibration_sha256",
    "trigger",
    "fallback",
    "memory_scope",
    "scheduling",
    "latency_scope",
    "warmup",
    "runner_sha256",
    "index_sha256",
    "classifier_sha256",
    "prompts_sha256",
    "encoder_sha256",
    "encoder_signature",
    "signal_code_sha256",
    "agree_threshold",
    "support_threshold",
    "dispute_threshold",
    "classifier_margin",
    "siglip_margin",
}


def _prediction(row):
    pred = row.get("predicted")
    return pred if not row.get("error") and pred in CATEGORIES else None


def _measurement(value):
    if value is None:
        return None
    if not math.isfinite(value) or value < 0:
        raise ValueError("측정값은 음수가 아닌 유한한 수여야 합니다.")
    return value


def summarize(rows):
    """Use all attempts for accuracy and peak memory, valid responses for latency.

    Unanswered items are false negatives. Macro F1 averages only labels
    represented in this dataset. All scores are percentages, including F1.
    """
    actual, predicted, hits = Counter(), Counter(), Counter()
    times, all_times, peaks = [], [], []
    for row in rows:
        label = row["label"]
        if label not in CATEGORIES:
            raise ValueError("알 수 없는 정답 유형입니다.")
        actual[label] += 1
        ms = _measurement(row.get("ms"))
        if ms is not None:
            all_times.append(ms)
        peak = _measurement(row.get("peak_mib"))
        if peak is not None:
            peaks.append(peak)
        guess = _prediction(row)
        if guess is None:
            continue
        predicted[guess] += 1
        if guess == label:
            hits[label] += 1
        if ms is not None:
            times.append(ms)

    classes = []
    for label in CATEGORIES:
        n, p, tp = actual[label], predicted[label], hits[label]
        classes.append(
            {
                "label": label,
                "support": n,
                "predicted": p,
                "correct": tp,
                "precision": 100 * tp / p if p else (0 if n else None),
                "recall": 100 * tp / n if n else None,
                "f1": 200 * tp / (n + p) if n else None,
            }
        )
    total = actual.total()
    correct = hits.total()
    times.sort()
    return {
        "done": total,
        "correct": correct,
        "failed": total - predicted.total(),
        "accuracy": 100 * correct / total if total else None,
        "macro_f1": statistics.mean(c["f1"] for c in classes if c["support"])
        if total
        else None,
        "median_ms": statistics.median(times) if times else None,
        "mean_ms": statistics.mean(times) if times else None,
        "p90_ms": times[math.ceil(len(times) * 0.9) - 1] if times else None,
        "mean_all_ms": statistics.mean(all_times)
        if total and len(all_times) == total
        else None,
        "peak_mib": max(peaks, default=None),
        "classes": classes,
    }


def routing_stats(rows):
    """Effects vs the independent first pass *within* this cascade run."""
    reviews = [r for r in rows if r["reviewed"]]
    changed = [r for r in reviews if r["first"] != _prediction(r)]
    errors = sum(r["first"] != r["label"] for r in rows)
    routed = sum(r["first"] != r["label"] for r in reviews)
    consults = [r for r in rows if r.get("signal_ms") is not None]
    return {
        "first_errors": errors,
        "routed_errors": routed,
        "error_precision": 100 * routed / len(reviews) if reviews else None,
        "error_recall": 100 * routed / errors if errors else None,
        "signal_count": len(consults),
        "signal_mean_ms": statistics.mean(r["signal_ms"] for r in consults)
        if consults
        else None,
        "signal_added": sum(
            r["reviewed"] and r["confidence"] >= signals.BASE for r in consults
        ),
        "signal_saved": sum(
            not r["reviewed"] and r["confidence"] < signals.BASE for r in consults
        ),
        "reviewed": len(reviews),
        "review_rate": 100 * len(reviews) / len(rows) if rows else None,
        "review_failed": sum(bool(r["review_error"]) for r in reviews),
        "missing_score": sum(r["confidence"] is None for r in rows),
        "changed": len(changed),
        "fixed": sum(_prediction(r) == r["label"] for r in changed),
        "regressed": sum(r["first"] == r["label"] for r in changed),
        "first_correct": sum(r["first"] == r["label"] for r in rows),
        "missed": sum(not r["reviewed"] and r["first"] != r["label"] for r in rows),
        "reviewed_mean_ms": statistics.mean(r["ms"] for r in reviews)
        if reviews
        else None,
        "direct_mean_ms": statistics.mean(r["ms"] for r in rows if not r["reviewed"])
        if len(reviews) < len(rows)
        else None,
    }


def switch_stats(rows):
    reviews = [r for r in rows if r["reviewed"]]
    return {
        "reload4_count": sum(r["load4_ms"] > 0 for r in rows),
        "load8_count": sum(r["load8_ms"] > 0 for r in rows),
        "switch_total_ms": round(sum(r["switch_ms"] for r in rows), 2),
        "load4_total_ms": round(sum(r["load4_ms"] for r in rows), 2),
        "load8_total_ms": round(sum(r["load8_ms"] for r in rows), 2),
        "unload_total_ms": round(sum(r["unload_ms"] for r in rows), 2),
        "wait_mean_ms": statistics.mean(r["wait_ms"] for r in reviews)
        if reviews
        else None,
        "wait_max_ms": max((r["wait_ms"] for r in reviews), default=None),
        "peak4_mib": max((r["peak4_mib"] for r in rows), default=None),
        "peak8_mib": max((r["peak8_mib"] for r in reviews), default=None),
    }


def validate_switches(rows, key):
    """Check the model lifetime and time accounting in frozen input order."""
    reviews = [i for i, r in enumerate(rows) if r["reviewed"]]
    for i, r in enumerate(rows):
        expected4 = key == LAZY and i > 0 and rows[i - 1]["reviewed"]
        expected8 = r["reviewed"] and (key == LAZY or i == reviews[0])
        should_close = r["reviewed"] and (key == LAZY or i in (reviews[0], reviews[-1]))
        if any(
            k not in r or (_measurement(r[k]) is None and k != "peak8_mib")
            for k in SWITCH_FIELDS
        ):
            raise ValueError("모델 교체 기록이 누락됐습니다.")
        if (
            (r["load4_ms"] > 0) != expected4
            or (r["load8_ms"] > 0) != expected8
            or (r["unload_ms"] > 0) != should_close
            or (r["wait_ms"] > 0 and (key != QUEUED or not r["reviewed"]))
            or not r["peak4_mib"]
            or (r["peak8_mib"] is not None) != r["reviewed"]
            or (r["reviewed"] and not r["peak8_mib"])
            or max(r["peak4_mib"], r["peak8_mib"] or 0) != r.get("peak_mib")
            or abs(r["switch_ms"] - r["load4_ms"] - r["load8_ms"] - r["unload_ms"])
            > 0.02
            or r["ms"] + 0.05 < r["switch_ms"] + r["first_ms"] + (r["review_ms"] or 0)
        ):
            raise ValueError("모델 교체와 측정 기록이 일치하지 않습니다.")


def validate_route(rows, threshold, enhanced=False):
    """Do not record a misrouted or partial review as a completed cascade."""
    if not 0 < threshold <= 1:
        raise ValueError("재검토 기준이 잘못됐습니다.")
    for r in rows:
        score = _measurement(r["confidence"])
        limit = threshold
        if enhanced:
            if not all(k in r for k in signals.FIELDS) or threshold != signals.BASE:
                raise ValueError("재검토 보조 기록이 누락됐습니다.")
            limit = signals.threshold(r["first"], score, r)
            if (
                limit != r["effective_threshold"]
                or signals.required(score) != (_measurement(r["signal_ms"]) is not None)
                or (
                    not signals.required(score)
                    and any(r[k] is not None for k in signals.VOTES)
                )
            ):
                raise ValueError(
                    "재검토 기록과 보조 모델의 선택 기준이 일치하지 않습니다."
                )
        should_review = score is None or score < limit
        if (
            (score is not None and score > 1)
            or r["reviewed"] is not should_review
            or (r["first"] is not None and r["first"] not in CATEGORIES)
            or (r["first"] is None and score is not None)
            or _measurement(r["first_ms"]) is None
            or should_review != (_measurement(r["review_ms"]) is not None)
            or (not should_review and r["review_error"])
            or (
                (not should_review or r["review_error"])
                and r["first"] != _prediction(r)
            )
        ):
            raise ValueError("재검토 기록과 선택 기준이 일치하지 않습니다.")


def _paired(report):
    """Check identity and truth before exporting rows in the same anonymous order."""
    if report["status"] != "complete" or not report["count"] or not report["models"]:
        raise ValueError("완료한 비교만 기록할 수 있습니다.")
    truth = None
    if "samples" in report:
        truth = {s["id"]: s["label"] for s in report["samples"]}
        if len(truth) != len(report["samples"]):
            raise ValueError("평가 화면 ID가 중복되었습니다.")
    results = {}
    for model in report["models"]:
        key = model["id"]
        if key not in NAMES or key in results or model["status"] != "complete":
            raise ValueError("평가 모델과 완료 상태를 확인하세요.")
        rows = {r["id"]: r for r in model["rows"]}
        if len(rows) != len(model["rows"]) or len(rows) != report["count"]:
            raise ValueError("평가 화면이 빠졌거나 중복되었습니다.")
        labels = {k: r["label"] for k, r in rows.items()}
        if truth is None:
            truth = labels
        elif labels != truth:
            raise ValueError("모델별 화면이나 정답이 다릅니다.")
        ordered = [rows[k] for k in truth]
        stats = summarize(ordered)
        if key in ROUTERS:
            validate_route(ordered, model["params"]["threshold"], key == CONSENSUS)
            stats.update(routing_stats(ordered))
        if key in LOW_MEMORY:
            validate_switches(ordered, key)
            stats.update(switch_stats(ordered))
        for field in ("prepare_ms", "batch_wall_ms"):
            if field in model:
                stats[field] = _measurement(model[field])
        stats["service_total_ms"] = (
            round(sum(r["ms"] for r in ordered), 2)
            if all(r.get("ms") is not None for r in ordered)
            else None
        )
        results[key] = (model, ordered, stats)
    return results


def _experiment(client, data):
    root = (Path(data) / "mlflow" / "artifacts" / "vision-comparison").resolve()
    exp = client.get_experiment_by_name(EXPERIMENT)
    if exp is None:
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        return client.create_experiment(EXPERIMENT, artifact_location=root.as_uri())
    if exp.artifact_location != root.as_uri():
        raise ValueError("이 실험의 저장 위치가 현재 로컬 라이브러리와 다릅니다.")
    return exp.experiment_id


@contextmanager
def _run(client, experiment_id, name, parent=None):
    tags = {"mlflow.user": "framepick-local", "mlflow.source.name": "Framepick"}
    if parent:
        tags["mlflow.parentRunId"] = parent
    run_id = client.create_run(experiment_id, run_name=name, tags=tags).info.run_id
    try:
        yield run_id
        client.set_terminated(run_id)
    except BaseException:
        # Preserve the original I/O error or interruption if the tracker is down.
        with suppress(Exception):
            client.set_terminated(run_id, status="FAILED")
        raise


def _predictions(rows):
    # Do not include source IDs, notes, URLs, raw predictions or error messages.
    for i, row in enumerate(rows, start=1):
        pred = _prediction(row)
        yield {
            "sample": i,
            "label": row["label"],
            "predicted": pred,
            "correct": int(pred == row["label"]),
            "failed": int(pred is None),
            "ms": row.get("ms"),
            "peak_mib": row.get("peak_mib"),
            **(
                {
                    **{
                        k: row[k] for k in (*signals.FIELDS, *SWITCH_FIELDS) if k in row
                    },
                    "first": row["first"],
                    "confidence": row["confidence"],
                    "reviewed": int(row["reviewed"]),
                    "first_ms": row["first_ms"],
                    "review_ms": row["review_ms"],
                    "first_failed": int(bool(row["first_error"])),
                    "review_failed": int(bool(row["review_error"])),
                }
                if "reviewed" in row
                else {}
            ),
        }


def _csv(client, run_id, name, rows):
    with TemporaryDirectory() as folder:
        path = Path(folder) / name
        with path.open("w", newline="", encoding="utf-8-sig") as file:
            writer = csv.DictWriter(
                file, fieldnames=list(dict.fromkeys(k for row in rows for k in row))
            )
            writer.writeheader()
            writer.writerows(rows)
        client.log_artifact(run_id, str(path))


def _settings(source, keys):
    # Never serialize a full report, a model's file paths or its free-form metadata.
    settings = {}
    for k in keys:
        value = source.get(k)
        if (
            isinstance(value, (int, float))
            or isinstance(value, str)
            and not any(c in value for c in ("/", "\\", "@", "\n"))
        ):
            settings[k] = value
    return settings


def _overview(rows):
    """An inline table also works when the local MLflow UI does not serve files."""
    lines = [
        "| 모델 | 정답 | 정확도 (%) | Macro F1 (%) | 중앙값 (ms) | P90 (ms) | 피크 (MiB) | 실패 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        values = [
            NAMES[row["model"]],
            f"{row['correct']}/{row['done']}",
            *(
                f"{row[k]:.2f}" if row[k] is not None else "—"
                for k in ("accuracy", "macro_f1", "median_ms", "p90_ms", "peak_mib")
            ),
            str(row["failed"]),
        ]
        lines.append("| " + " | ".join(values) + " |")
    lines.extend(
        [
            "",
            "정확도에는 응답 실패도 오답으로 포함했습니다. Macro F1은 실제 표본이 있는 유형의 평균입니다.",
            "시간은 정상 응답 기준입니다. 메모리는 각 추론 중 관측한 최댓값입니다.",
        ]
    )
    for row in rows:
        if row["model"] in ROUTERS:
            lines.append(
                f"{NAMES[row['model']]} 재검토 {row['reviewed']}건 중 4B 오답 {row['routed_errors']}건 "
                f"(전체 오답 {row['first_errors']}건), 정답으로 수정 {row['fixed']}건, 오답으로 변경 {row['regressed']}건. "
                + (
                    f"8B 로드 {row['load8_count']}회, 4B 다시 로드 {row['reload4_count']}회. 한 번에 한 서버만 실행하며 화면별 시간에 모델 교체를 포함했습니다."
                    + (
                        " 다른 화면 처리로 인한 대기는 wait_ms로 구분했습니다."
                        if row["model"] == QUEUED
                        else ""
                    )
                    if row["model"] in LOW_MEMORY
                    else "두 서버와 보조 모델, Vision의 물리 메모리를 매 시점 합산했습니다."
                    if row["model"] == CONSENSUS
                    else "두 서버의 물리 메모리를 매 시점 합산했습니다."
                )
            )
    return "\n".join(lines)


def track(data, report):
    """Publish one finished comparison to the library's own SQLite backend."""
    results = _paired(report)
    client = tracking.client_for(data)
    experiment_id = _experiment(client, data)
    shared = {
        **_settings(report.get("params", {}), _SETTINGS),
        "score_unit": "percent",
        "macro_scope": "ground_truth_labels",
        "latency_scope": "valid_predictions",
        "p90_method": "nearest_rank",
        "failed_predictions": "count_as_misses",
    }
    suffix = "strategies" if any(k in ROUTERS for k in results) else "models"
    name = f"{report['count']} screens · {len(results)} {suffix}"
    invalid = shared.get("timing_valid") is False
    if invalid:
        name += " · timing interrupted"
    children, summary, aggregate = {}, [], {}
    with _run(client, experiment_id, name) as parent:
        for key, (model, rows, stats) in results.items():
            with _run(client, experiment_id, NAMES[key], parent) as child:
                children[key] = child
                classes = stats.pop("classes")
                stats["load_ms"] = _measurement(model.get("load_ms"))
                summary.append({"model": key, **stats})
                metrics = {k: v for k, v in stats.items() if v is not None}
                aggregate.update({f"{key}.{k}": v for k, v in metrics.items()})
                # Keep these on the child only, so the parent stays easy to compare.
                for c in classes:
                    if c["support"]:
                        for metric in ("support", "precision", "recall", "f1"):
                            metrics[f"class.{c['label']}.{metric}"] = c[metric]
                params = {**shared, **_settings(model.get("params", {}), _WEIGHTS)}
                tracking.log(client, child, params, metrics, {"model": key})
                _csv(client, child, "predictions.csv", list(_predictions(rows)))
                _csv(client, child, "classes.csv", classes)
        tags = {"models": ", ".join(results), "mlflow.note.content": _overview(summary)}
        if invalid:
            tags["mlflow.note.content"] = (
                "⚠ 잠자기 또는 시스템 시각 변경으로 속도 비교에서 제외하세요.\n\n"
                + tags["mlflow.note.content"]
            )
        tracking.log(client, parent, shared, aggregate, tags)
        _csv(client, parent, "comparison.csv", summary)
    return {"experiment_id": experiment_id, "parent_id": parent, "children": children}
