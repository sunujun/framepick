"""Estimate the marginal value of asking one more question of a resident 8B."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import error_predictor
import focus_cost
import utility_policy

WEIGHTS = Path(__file__).with_name('models') / 'probe_value.json'


@lru_cache(maxsize=1)
def load():
    raw = WEIGHTS.read_bytes()
    w = json.loads(raw)
    if (w["version"] != 1 or not 0 < w["seconds"] < 90
            or not all(math.isfinite(g) and -1 <= g <= 1 for g in w["gain"].values())
            or not all(0 <= p <= 1 and 0 <= g <= p for p,g in w["forecast"].values())):
        raise ValueError("추가 질문 학습 자료를 확인하세요.")
    return w, hashlib.sha256(Path(__file__).read_bytes() + raw).hexdigest()


def kind(row):
    """Only pre-question observations. Similar conflicts share a small pool."""
    if not row.get("reviewer") or not row.get("first") or row.get("interior_box"):
        return "isolated"
    if row["search_state"] == "active":
        if row["predicted"] != "목록" and (
            row["element_role"] == "results" or row["task_signal"] == "items"
            or row.get("result_box") or row["overlay8"] == "peers"
        ):
            return "missing_results"
        if row["predicted"] == "목록" and row["overlay8"] != "peers":
            return "ambiguous_results"
        return "search"
    if row["modal_active"]:
        return "modal"
    if row["predicted"] != row["first"]:
        return "changed_page"
    if row["error_risk"] >= error_predictor.load()[0]["threshold"]:
        return "risky_page"
    return "page"


def quote(row):
    """Keep probabilities, seconds and signed net accuracy in separate units."""
    bucket = kind(row)
    if bucket == "isolated" or row.get("protect_veto"):
        return bucket, "none", "none", 0., 0.
    model = load()[0]
    delta = model["gain"].get(bucket, 0.)
    seconds = model["seconds"]
    why = utility_policy.reason(row)
    if bucket in ("missing_results", "ambiguous_results"):
        why = "role_conflict"
    elif why == "none" and bucket == "risky_page":
        why = "error_risk"
    ask = delta >= seconds * error_predictor.load()[0]["min_gain_per_second"]
    return bucket, why, why if ask else "none", delta, seconds


def forecast(row):
    """Expected price conditional on review, before any second model evidence."""
    model = load()[0]
    probability, delta = (0., 0.) if row.get("interior_box") else model["forecast"][focus_cost.group(row)]
    seconds = round(probability * model["seconds"], 6)
    gain, base_seconds = error_predictor.benefit(row)
    return dict(retry_probability=probability, marginal_gain=delta, marginal_seconds=seconds,
                expected_gain=round(gain + delta, 6), expected_seconds=round(base_seconds + seconds, 6))
