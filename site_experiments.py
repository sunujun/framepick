"""Local-only tracking. Store aggregate metrics, never user images or feature vectors."""

import os
import time
from pathlib import Path

import site_training as model

EXPERIMENT = "Framepick - Web classifier"
POLICY = "auto-and-standalone-nonregression-v1"


def tracking_uri(data):
    return "sqlite:///" + str((Path(data) / "mlflow" / "experiments.db").resolve())


def client_for(data):
    # Explicit per-library backend. Do not inherit a remote tracking server.
    os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
    os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
    os.environ["MLFLOW_ENABLE_ASYNC_LOGGING"] = "false"
    from mlflow import MlflowClient

    folder = (Path(data) / "mlflow").resolve()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return MlflowClient(tracking_uri=tracking_uri(data))


def create(data, name, purpose):
    client = client_for(data)
    experiment = client.get_experiment_by_name(EXPERIMENT)
    if experiment is None:
        path = (Path(data) / "mlflow" / "artifacts").resolve()
        path.mkdir(mode=0o700, exist_ok=True)
        experiment_id = client.create_experiment(
            EXPERIMENT, artifact_location=path.as_uri()
        )
    else:
        experiment_id = experiment.experiment_id
    run = client.create_run(
        experiment_id,
        run_name=name,
        tags={
            "purpose": purpose,
            "mlflow.user": "framepick-local",
            "mlflow.source.name": "Framepick",
        },
    )
    return client, run.info.run_id


def log(client, run_id, parameters, metrics, tags):
    from mlflow.entities import Metric, Param, RunTag

    now = int(time.time() * 1000)
    client.log_batch(
        run_id,
        metrics=[Metric(k, float(v), now, 0) for k, v in metrics.items()],
        params=[Param(k, str(v)) for k, v in parameters.items()],
        tags=[RunTag(k, str(v)) for k, v in tags.items()],
        synchronous=True,
    )


def record(client, run_id, trial, idx):
    n = trial["size"]
    search = trial["tuning"]
    log(
        client,
        run_id,
        {
            "policy": POLICY,
            "base_index": model.signature(idx),
            "current_model": trial["baseline"],
            "candidate_model": trial["candidate"],
            "revision": trial["revision"],
            "validation_id": trial["validationId"],
            "validation_size": n,
            "training_screens": len(idx.items),
            "corrections": trial["count"],
            **search["params"],
            "optimizer": "Optuna TPE " + search["version"],
            "objective": "0.4*auto_macro_recall+0.3*auto_acc+0.2*local_macro_recall+0.1*local_acc",
            "search_id": search["searchId"],
            "search_size": search["size"],
            "seed": search["seed"],
            "trials": search["trials"],
            "best_trial": search["bestTrial"],
            "confidence_margin": float(idx.state["threshold"]),
            "base_qwen_boost": float(idx.state["boost"]),
            "fusion": "smoothed-gap-v1",
            "prior_support": model.PRIOR_SUPPORT,
            "cross_validation": "grouped-domain-v1",
            "folds": len(search["folds"]),
            "fitted_screens": sum(
                c["base"] + c["corrections"] for c in search["classes"]
            ),
        },
        {
            "current_accuracy": trial["before"] / n,
            "candidate_accuracy": trial["after"] / n,
            "accuracy_delta_pp": 100 * (trial["after"] - trial["before"]) / n,
            "current_local_accuracy": trial["localBefore"] / n,
            "candidate_local_accuracy": trial["localAfter"] / n,
            "current_qwen_calls": trial["callsBefore"],
            "candidate_qwen_calls": trial["callsAfter"],
            "search_ms": search["ms"],
            "best_score": search["score"],
            "best_search_accuracy": search["accuracy"],
            "best_search_balanced_accuracy": search["balancedAccuracy"],
            "fit_ms": trial["fitMs"],
            "validation_ms": trial["validationMs"],
        },
        {"validation": trial["decision"], "publication": "pending"},
    )


def fail(client, run_id):
    try:
        client.set_tag(run_id, "publication", "aborted")
        client.set_terminated(run_id, status="FAILED")
    except Exception:  # noqa: BLE001 - reporting must not replace the original error
        # The tracking store itself may be unavailable. Do not mask the original failure.
        return False


def log_search(client, run_id, history):
    """One MLflow step per trial. Excludes URLs, images and individual labels."""
    from mlflow.entities import Metric

    now = int(time.time() * 1000)
    metrics = []
    for row in history:
        for key, value in {**row, **row["params"]}.items():
            if key not in {"number", "params", "folds"}:
                metrics.append(
                    Metric(f"search_{key}", float(value), now, row["number"])
                )
        for f in row["folds"]:
            metrics.append(
                Metric(
                    f"cv_{f['number']}_accuracy",
                    f["hits"] / f["size"],
                    now,
                    row["number"],
                )
            )
    client.log_batch(run_id, metrics=metrics, synchronous=True)
