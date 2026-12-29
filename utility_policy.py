"""Replayable, image-only decision rules shared by the live and offline paths."""

import candidate_gap
import error_predictor

FIELDS = (
    "error_risk",
    "expected_gain",
    "expected_seconds",
    "route_kind",
    "retry_evidence",
)
RETRY_SECONDS = 2.85
CUES = {
    "article": ("read_one", "상세"),
    "product": ("read_one", "상세"),
    "peers": ("browse", "목록"),
    "results": ("browse", "목록"),
    "options": ("set_preferences", "설정"),
    "query": ("enter_query", "기타"),
    "hero": ("discover", "랜딩"),
    "editor": ("edit", "편집"),
    "metrics": ("inspect_metrics", "대시보드"),
    "schedule": ("schedule", "캘린더"),
    "credentials": ("sign_in", "로그인"),
    "calculator": ("calculate", "도구"),
    "uncertain": ("other", "기타"),
}


def route(row):
    """No label, 8B score, actual duration or outcome is available here."""
    model, _ = error_predictor.load()
    risk = error_predictor.risk(row)
    gain, seconds = error_predictor.benefit(row)
    score = row.get("confidence")
    visual = row.get("visual_layer", row.get("visual"))
    layer = row.get("layer4", row.get("layer"))
    # Preserve the expensive checks for interactive foregrounds and missing data.
    required = (
        score is None
        or visual == "panel"
        or layer == "modal"
        and (
            visual == "banner"
            and row.get("first", row.get("category")) in ("기타", "설정")
            or visual == "unknown"
            and row.get("overlay4", row.get("overlay")) not in (None, "none", "unclear")
        )
    )
    worth = gain >= model["min_gain_per_second"] * seconds
    if required:
        kind = "protect"
    elif score < 0.998:
        kind = "keep" if worth else "save"
    else:
        kind = "promote" if worth and risk >= model["threshold"] else "pass"
    return dict(
        error_risk=risk,
        expected_gain=gain,
        expected_seconds=seconds,
        route_kind=kind,
        reviewed=kind in ("protect", "keep", "promote"),
    )


def reason(row):
    if not row.get("reviewer") or not row.get("first"):
        return "none"
    model = error_predictor.load()[0]
    risk = row["error_risk"]
    support = candidate_gap.risk(row)
    proposal = row["predicted"]
    role = row["element_role"]
    opened = row["search_state"] == "active"
    role_label = {"settings": "설정", "results": "목록", "query": "기타"}.get(role)
    conflict = (
        role_label
        and proposal != role_label
        and (opened or role == "settings")
        and row["element_score"] >= 0.35
    )
    # A correction already supported by distinct observations reduces the
    # value of a third opinion. Gap scores are proxies, not measured gains.
    residual = risk * (0.42 if proposal != row["first"] else 1.0)
    if (
        conflict
        and max(support, residual) * 0.5 >= model["min_gain_per_second"] * RETRY_SECONDS
    ):
        return "role_conflict"
    if support >= candidate_gap.load()[0]["threshold"] and residual >= 0.25:
        return "low_support"
    if residual >= max(0.45, model["threshold"]) and (
        support >= 0.20 or row.get("route_kind") == "promote"
    ):
        return "error_risk"
    if (
        row.get("conflict_score") is not None
        and row["conflict_score"] < 0.32
        and residual >= 0.30
        and support >= 0.25
    ):
        return "weak_consensus"
    return "none"


def decision(row, evidence):
    why = reason(row)
    previous = row["predicted"]
    if why == "none":
        return previous, why, "skip", None, None
    if evidence is None:
        return previous, why, "failed", None, None
    action, label = CUES[evidence]
    opened = row["search_state"] == "active"
    # Do not promote an item on a page behind a query overlay.
    adopt = (
        label != previous
        and evidence != "uncertain"
        and (
            (opened and evidence in ("results", "query", "options"))
            or (not opened and evidence not in ("results", "query"))
        )
    )
    if (
        evidence == "options"
        and row["element_role"] != "settings"
        and row["visual_layer"] != "panel"
    ):
        adopt = False
    if evidence == "query" and row["task_signal"] == "items" and row.get("result_box"):
        adopt = False
    return (
        label if adopt else previous,
        why,
        "changed" if adopt else "kept",
        action,
        label,
    )
