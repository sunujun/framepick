"""Paired screenshot classification scores and local-only MLflow comparisons."""

import csv
import math
import statistics
from collections import Counter
from contextlib import contextmanager, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

import compare_signals as signals
import review_calibration as calibration
import review_evidence
import review_fused
import review_banner
import review_search
import review_surface
import review_pixel
import review_detector
import review_spatial
import review_refined
import review_semantic
import review_utility
import review_focus
import review_origin
import review_layers
import review_purpose
import review_structure
import review_joint
import review_transition
import review_motion
import review_locality
import review_contest
import review_veto
import review_stable
import review_results
import site_experiments as tracking
from compare_models import (
    BATCHED,
    CALIBRATED,
    EVIDENCE,
    FUSED,
    BANNER,
    SEARCH,
    SURFACE,
    PIXEL,
    DETECTOR,
    SPATIAL,
    REFINED,
    SEMANTIC,
    UTILITY,
    FOCUS, ORIGIN, LAYERS, PURPOSE, STRUCTURE, JOINT, TRANSITION, MOTION, LOCALITY, CONTEST, VETO, STABLE, RESULTS, RESULT_FIELDS,
    CONSENSUS,
    LAZY,
    LOW_MEMORY,
    NAMES,
    ROUTERS,
    SHORT_BATCH,
    SWITCH_FIELDS,
    WINDOW_MAX_REVIEWS,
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
    "calibration_limits",
    "geometry_sha256",
    "spatial_relation_min", "spatial_numeric_sha256", "spatial_focus_sha256",
    "region_field_threshold", "region_field_strict", "region_result_threshold", "region_result_strict",
    "conflict_sha256", "conflict_code_sha256", "conflict_margin",
    "spatial_policy_sha256", "spatial_proposals_sha256",
    "element_sha256", "element_code_sha256", "retry_prompt_sha256", "gap_sha256", "gap_code_sha256",
    "interior_code_sha256", "interior_prompt_sha256", "focus_code_sha256",
    "transition_sha256", "retention_gate_sha256", "search_transition_sha256",
    "motion_sha256", "motion_gate_sha256", "motion_state_sha256",
    "locality_sha256", "locality_gate_sha256", "locality_state_sha256",
    "contest_sha256", "contest_gate_sha256", "contest_state_sha256",
    "veto_sha256", "veto_gate_sha256",
    "results_sha256", "results_gate_sha256",
    "stable_sha256", "stable_gate_sha256", "stable_ocr_sha256",
    "joint_sha256", "joint_state_sha256", "joint_vote_sha256",
    "structure_sha256", "panel_sha256", "repeat_sha256", "final_evidence_sha256",
    "purpose_sha256", "state_route_sha256", "modal_action_sha256",
    "layers_sha256", "state_sha256", "banner_objects_sha256",
    "origin_sha256", "owner_sha256", "protection_sha256", "probe_value_sha256",
    "question_code_sha256", "question_cost_sha256",
    "risk_sha256", "risk_code_sha256", "utility_policy_sha256", "utility_rules_sha256",
    "min_gain_per_second", "risk_threshold", "retry_cost_seconds",
    "semantic_policy_sha256", "gap_threshold",
    "region_weights_sha256", "region_detector_sha256", "region_policy_sha256", "region_prompt_sha256",
    "region_search_threshold", "region_search_strict", "region_banner_threshold", "region_banner_strict",
    "pixel_sha256", "pixel_geometry_sha256", "surface_sha256", "search_sha256", "edge_policy_sha256", "ocr_sha256", "ocr_timeout_ms",
    "banner_sha256", "fused_sha256", "first_prompt_sha256", "review_prompt_sha256", "focus_prompt_sha256",
    "first_edge", "review_edge", "focus_width", "focus_height",
    "evidence_sha256",
    "calibration_samples",
    "trigger",
    "fallback",
    "memory_scope",
    "scheduling",
    "window_max_reviews",
    "window_target_ms",
    "load_mode",
    "read_ahead",
    "context",
    "fit",
    "ubatch",
    "loader_sha256",
    "first_image_max_tokens",
    "review_image_max_tokens",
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
    high = [r for r in rows if r.get("high_review")]
    extra = {}
    if any("high_review" in r for r in rows):
        extra = dict(
            high_reviewed=len(high),
            high_errors=sum(r["first"] != r["label"] for r in high),
            high_fixed=sum(r["first"] != r["label"] == _prediction(r) for r in high),
            high_regressed=sum(r["first"] == r["label"] != _prediction(r) for r in high),
        )
    if any("modal_active" in r for r in rows):
        modals = [r for r in rows if r["modal_active"]]
        conflicts = [r for r in rows if r["disputed"]]
        extra.update(
            modal_candidates=sum(bool(r["modal_box"]) for r in rows),
            modal_confirmed=len(modals),
            modal_extra_reviews=sum(r["modal_trigger"] for r in rows),
            modal_correct=sum(r["label"] == _prediction(r) for r in modals),
            evidence4_errors=sum(r["evidence4_failed"] for r in rows),
            evidence4_total_ms=round(sum(r["evidence4_ms"] or 0 for r in rows), 2),
            disputed=len(conflicts),
            disputed_correct=sum(r["label"] == _prediction(r) for r in conflicts),
            disputed_kept=sum(r["first"] == _prediction(r) for r in conflicts),
            disputed_8b_correct=sum(r["label"] == r["reviewer"] for r in conflicts),
        )
    if any("search_state" in r for r in rows):
        for state in ("active", "inline", "unknown"):
            extra[f"search_{state}_count"] = sum(r["search_state"] == state for r in rows)
    if any("search_task" in r for r in rows):
        for task in ("query", "results"):
            extra[f"search_{task}_count"] = sum(r["search_task"] == task for r in rows)
    if any("probe_bucket" in r or "guard_action" in r for r in rows):
        # Keep the original task evidence intact and expose the effective task
        # separately, using the same convention as web/review-evidence.js.
        def final_task(r):
            if r.get("search_state") == "active" and r.get("retry_status") == "changed":
                return {"browse": "results", "enter_query": "query"}.get(
                    r.get("retry_action"), r.get("search_task")
                )
            return r.get("search_task")

        for task in ("query", "results"):
            extra[f"final_search_{task}_count"] = sum(final_task(r) == task for r in rows)
    if any("error_risk" in r for r in rows):
        extra.update(
            promoted_count=sum(r["route_kind"] == "promote" for r in rows),
            saved_count=sum(r["route_kind"] == "save" for r in rows),
            error_brier=statistics.mean((r["error_risk"]-int(r["first"]!=r["label"]))**2 for r in rows),
            error_risk_mean=statistics.mean(r["error_risk"] for r in rows),
        )
    if any("candidate_scores" in r for r in rows):
        extra["input_count"] = sum(r["input_box"] is not None for r in rows)
        extra["close_guard_count"] = sum(r["close_guard"] for r in rows)
        extra["ranked_count"] = sum(r["candidate_scores"] is not None for r in rows)
    if any("excluded" in r for r in rows):
        extra["exclusion_count"] = sum(bool(r["excluded"]) for r in rows)
        for kind in ("search", "modal", "banner", "page"):
            extra[f"excluded_{kind}_count"] = sum(kind in r["excluded"] for r in rows)
        scores = [r["result_score"] for r in rows if r["result_score"] is not None]
        extra["result_score_mean"] = statistics.mean(scores) if scores else None
    if any("rivalry_score" in r for r in rows):
        extra.update(
            rivalry_count=sum(r["rivalry_score"] is not None for r in rows),
            rivalry_applied_count=sum(r["rivalry_applied"] for r in rows),
            task_protected_count=sum(r["task_protected"] for r in rows),
            ocr_recovered_count=sum(r["ocr_recovered"] for r in rows),
            ocr_retry_count=sum(r["ocr_attempts"] == 2 for r in rows),
            ocr_missing_count=sum(r["banner_signal"] == "unavailable" for r in rows),
        )
    if any("result_kind" in r for r in rows):
        for kind in ("results", "popular", "none", "empty", "inactive"):
            extra[f"result_{kind}_count"] = sum(r["result_kind"] == kind for r in rows)
        corrections = [r for r in rows if r["list_changed"]]
        extra.update(
            list_changed_count=len(corrections),
            list_fixed_count=sum(r["before_list"] != r["label"] == _prediction(r) for r in corrections),
            list_lost_count=sum(r["before_list"] == r["label"] != _prediction(r) for r in corrections),
        )
    if any("scene_kind" in r for r in rows):
        extra["vicinity_count"] = sum(r["vicinity_box"] is not None for r in rows)
        extra["scene_revisions"] = sum(r["change_status"] == "paired" and
                                       r["scene_kind"] != r["motion_kind"] for r in rows)
    if any("motion_kind" in r for r in rows):
        extra["motion_deferred"] = sum(r["gate_score"] is not None and not r["gate_override"] for r in rows)
        for kind in ("open", "stay", "close", "banner", "control", "unknown"):
            extra[f"motion_{kind}_count"] = sum(r["motion_kind"] == kind for r in rows)
    if any("before_transition" in r for r in rows):
        extra.update(
            gate_scored=sum(r["gate_score"] is not None for r in rows),
            gate_overrides=sum(r["gate_override"] for r in rows),
            paired_frames=sum(r["change_status"]=="paired" for r in rows),
            transition_ms=sum(r["change_ms"] for r in rows),
            opened_by_change=sum(r["opened_by_change"] for r in rows),
            transition_fixes=sum(r["before_transition"] != r["label"] == r["predicted"] for r in rows),
            transition_losses=sum(r["before_transition"] == r["label"] != r["predicted"] for r in rows),
        )
    if any("joint_state_changed" in r for r in rows):
        extra.update(
            joint_state_changes=sum(r["joint_state_changed"] for r in rows),
            relation_changes=sum(r["relation_changed"] for r in rows),
            vote_changes=sum(r["vote_changed"] for r in rows),
            joint_fixes=sum(r["before_joint"] != r["label"] == r.get("before_transition",r["predicted"]) for r in rows),
            joint_losses=sum(r["before_joint"] == r["label"] != r.get("before_transition",r["predicted"]) for r in rows),
        )
    if any("structure_promoted" in r for r in rows):
        extra.update(
            panel_recovered=sum(r["panel_box"] is not None for r in rows),
            structure_promotions=sum(r["structure_promoted"] for r in rows),
            repeat_promotions=sum(r["structure_reason"]=="repeat" for r in rows),
            structure_total_ms=sum(r["structure_ms"] for r in rows),
            verdict_evaluated=sum(r["final_score"] is not None for r in rows),
            verdict_changes=sum(r["final_changed"] for r in rows),
            verdict_fixes=sum(r["prior_verdict"] != r["label"] == r.get("before_joint", r["predicted"]) for r in rows),
            verdict_losses=sum(r["prior_verdict"] == r["label"] != r.get("before_joint", r["predicted"]) for r in rows),
        )
    if any("state_promoted" in r for r in rows):
        extra.update(
            state_promotions=sum(r["state_promoted"] for r in rows),
            promotion_fixes=sum(r["state_promoted"] and r["first"] != r["label"] == r["predicted"] for r in rows),
            promotion_losses=sum(r["state_promoted"] and r["first"] == r["label"] != r["predicted"] for r in rows),
            action_evaluated=sum(r["action_score"] is not None for r in rows),
            action_changes=sum(r["action_applied"] for r in rows),
            action_fixes=sum(r["before_action"] != r["label"] == r["before_owner"] for r in rows),
            action_losses=sum(r["before_action"] == r["label"] != r["before_owner"] for r in rows),
        )
    if any("state_choice" in r for r in rows):
        extra.update(
            state_changes=sum(r["state_changed"] for r in rows),
            state_restored=sum(r["state_before_label"] != r["label"] == r.get("before_action", r["before_owner"]) for r in rows),
            state_lost=sum(r["state_before_label"] == r["label"] != r.get("before_action", r["before_owner"]) for r in rows),
            banner_added=sum(not r["state_before_banner"] and r["is_banner"] for r in rows),
            banner_removed=sum(r["state_before_banner"] and not r["is_banner"] for r in rows),
            banner_objects_used=sum(r["strip_selected"] for r in rows),
            banner_objects_ms=sum(r["strip_ms"] for r in rows),
        )
    if any("owner_score" in r for r in rows):
        extra.update(
            owner_scored=sum(r["owner_score"] is not None for r in rows),
            ownership_changes=sum(r["owner_action"] != "none" for r in rows),
            protected_first=sum(r["protect_veto"] for r in rows),
            protection_wins=sum(r["protect_veto"] and r["first"] == r["label"] for r in rows),
            protection_losses=sum(r["protect_veto"] and r["before_protect"] == r["label"] for r in rows),
        )
    if any("guard_action" in r for r in rows):
        extra.update(
            interior_count=sum(bool(r["interior_box"]) for r in rows),
            interior_total_ms=sum(r["interior_ms"] for r in rows),
            protected_reversals=sum(r["guard_action"] in ("retain", "inline") for r in rows),
            guard_fixed=sum(r["pre_guard"] != r["label"] == r["pre_retry"] for r in rows),
            guard_lost=sum(r["pre_guard"] == r["label"] != r["pre_retry"] for r in rows),
            expected_retry_count=sum(r["retry_probability"] for r in reviews),
            expected_retry_seconds=sum(r["marginal_seconds"] for r in reviews),
            expected_retry_gain=sum(r["marginal_gain"] for r in reviews),
            repriced_skips=sum(r["question_candidate"] != "none" and r["retry_reason"] == "none" for r in reviews),
        )
    if any("retry_reason" in r for r in rows):
        extra.update(
            retry_count=sum(r["retry_status"] != "skip" for r in rows),
            retry_changed=sum(r["retry_status"] == "changed" for r in rows),
            retry_fixed=sum(r["pre_retry"] != r["label"] == r.get("prior_verdict", r["predicted"]) for r in rows),
            retry_lost=sum(r["pre_retry"] == r["label"] != r.get("prior_verdict", r["predicted"]) for r in rows),
            retry_total_ms=round(sum(r["retry_ms"] for r in rows), 2),
            retry_failed=sum(r["retry_status"] == "failed" for r in rows),
            element_total_ms=round(sum(r["element_ms"] for r in rows), 2),
        )
    if any("conflict_choice" in r for r in rows):
        extra.update(
            adjusted_count=sum(r["box_adjusted"] for r in rows),
            conflict_count=sum(r["conflict_score"] is not None for r in rows),
            conflict_changed=sum(r["pre_conflict"] != r.get("pre_guard", r.get("pre_retry",r["predicted"])) for r in rows),
            conflict_fixed=sum(r["pre_conflict"] != r["label"] == r.get("pre_guard", r.get("pre_retry",r["predicted"])) for r in rows),
            conflict_lost=sum(r["pre_conflict"] == r["label"] != r.get("pre_guard", r.get("pre_retry",r["predicted"])) for r in rows),
        )
    if any("focus_reason" in r for r in rows):
        extra.update(
            field_count=sum(r["field_box"] is not None for r in rows),
            result_count=sum(r["result_box"] is not None for r in rows),
            detail_count=sum(r["focus_reason"] == "detail" and not (r.get("focus_revision") and r["review_view"] == "interior") for r in rows),
            context_count=sum(r["focus_reason"] == "context" and not (r.get("focus_revision") and r["review_view"] == "interior") for r in rows),
        )
    if any("region_kind" in r for r in rows):
        extra.update(
            region_search_count=sum(r["region_kind"] == "search" for r in rows),
            region_banner_count=sum(r["region_kind"] == "banner" for r in rows),
            region_used_count=sum(r["region_used"] for r in rows),
            region_focus_count=sum(r["region_used"] and r["review_view"] == "focus" for r in rows),
            region_total_ms=round(sum(r["region_ms"] for r in rows), 2),
        )
    if any("pixel_cue" in r for r in rows):
        extra.update(
            pixel_icon_count=sum(r["pixel_icon"] for r in rows),
            pixel_field_count=sum(r["pixel_field"] for r in rows),
            pixel_active_count=sum(r["pixel_cue"] != "none" for r in rows),
            pixel_total_ms=round(sum(r["pixel_ms"] for r in rows), 2),
        )
    if any("scan_ms" in r for r in rows):
        extra.update(
            scan_total_ms=round(sum(r["scan_ms"] for r in rows), 2),
            scan_overlap_ms=round(sum(r["scan_overlap_ms"] for r in rows), 2),
            scan_unavailable=sum(r["banner_signal"] == "unavailable" for r in rows),
            signal_hits=sum(r["banner_signal"] in review_banner.SIGNALS for r in rows),
            guarded_reviews=sum(r["wait_guard"] for r in rows),
        )
    if any("is_banner" in r for r in rows):
        extra.update(
            banner_count=sum(r["is_banner"] for r in rows),
            trimmed_views=sum(r["review_view"] == "trim" for r in rows),
            compact_views=sum(r["review_view"] == "compact" for r in rows),
            focus_views=sum(r["review_view"] == "focus" for r in rows),
            integrated_requests=len(rows),
            slow_requests=sum((r[k] or 0) >= review_banner.SLOW_MS for k in ("first_ms", "review_ms") for r in rows),
            first_max_ms=max(r["first_ms"] for r in rows),
            review_max_ms=max((r["review_ms"] or 0 for r in rows), default=0),
        )
    return {
        **extra,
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
    waits = sorted(r["wait_ms"] for r in reviews)
    ready = [r["ready_ms"] for r in reviews if "ready_ms" in r]
    return {
        "peak_rss_mib": max(
            (r["peak_rss_mib"] for r in rows if r.get("peak_rss_mib")), default=None
        ),
        "wait_p90_ms": waits[math.ceil(0.9 * len(waits)) - 1] if waits else None,
        "reviewed_elapsed_mean_ms": statistics.mean(
            r["ms"] + r["wait_ms"] for r in reviews
        ) if reviews else None,
        "reviewed_ready_mean_ms": statistics.mean(ready) if ready else None,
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


def _handover_indices(rows, key):
    """Find loader and shutdown rows in input order, not completion order."""
    groups = {}
    previous_end = 0
    for i, r in enumerate(rows):
        if not r["reviewed"]:
            continue
        if key in SHORT_BATCH:
            end = r.get("review_batch_end")
            if (
                type(end) is not int
                or not i < end <= len(rows)
                or (previous_end != end and i < previous_end)
                or len(groups.get(end, ())) >= (review_banner.MAX_REVIEWS if key in (BANNER, SEARCH, SURFACE, PIXEL, DETECTOR, SPATIAL, REFINED, SEMANTIC, UTILITY, FOCUS, ORIGIN, LAYERS, PURPOSE, STRUCTURE, JOINT, TRANSITION, MOTION, LOCALITY, CONTEST, VETO, STABLE, RESULTS) else WINDOW_MAX_REVIEWS)
            ):
                raise ValueError("모델 교체 구간이 잘못됐습니다.")
        else:
            end = i + 1 if key == LAZY else len(rows)
        groups.setdefault(end, []).append(i)
        previous_end = end
    restart = {end for end in groups if end < len(rows)}
    enter = {indices[0] for indices in groups.values()}
    leave = {indices[-1] for indices in groups.values()}
    return restart, enter, enter | leave


def validate_switches(rows, key):
    """Check the model lifetime and time accounting in frozen input order."""
    restart, enter, release = _handover_indices(rows, key)
    for i, r in enumerate(rows):
        expected4 = i in restart
        expected8 = i in enter
        should_close = i in release
        if any(
            k not in r or (_measurement(r[k]) is None and k != "peak8_mib")
            for k in SWITCH_FIELDS
        ):
            raise ValueError("모델 교체 기록이 누락됐습니다.")
        if (
            (r["load4_ms"] > 0) != expected4
            or (r["load8_ms"] > 0) != expected8
            or (r["unload_ms"] > 0) != should_close
            or (r["wait_ms"] > 0 and (key == LAZY or not r["reviewed"]))
            or not r["peak4_mib"]
            or (r["peak8_mib"] is not None) != r["reviewed"]
            or (r["reviewed"] and not r["peak8_mib"])
            or max(r["peak4_mib"], r["peak8_mib"] or 0) != r.get("peak_mib")
            or abs(r["switch_ms"] - r["load4_ms"] - r["load8_ms"] - r["unload_ms"])
            > 0.02
            or r["ms"] + 0.05 < (
                r["switch_ms"] + r["first_ms"] + (r["review_ms"] or 0)
                + (r.get("evidence4_ms") or 0) + r.get("scan_ms", 0) - r.get("scan_overlap_ms", 0)
            )
        ):
            raise ValueError("모델 교체와 측정 기록이 일치하지 않습니다.")


def validate_route(rows, threshold, enhanced=False, *, calibrated=False, evidence=False, fused=False, banner=False, search=False, surface=False, pixel=False, detector=False, spatial=False, refined=False, semantic=False, utility=False, focus=False, origin=False, layers=False, purpose=False, structure=False, joint=False, transition=False, motion=False, locality=False, contest=False, veto=False, stable=False, results=False, original_search=False, original_focus=False):
    """Do not record a misrouted or partial review as a completed cascade."""
    if not 0 < threshold <= 1:
        raise ValueError("재검토 기준이 잘못됐습니다.")
    for r in rows:
        score = _measurement(r["confidence"])
        limit = threshold
        modal_added = False
        if fused or banner or search or surface or pixel or detector or spatial or refined or semantic or utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results:
            if calibrated or evidence or enhanced or sum((banner, fused, search, surface, pixel, detector, spatial, refined, semantic, utility, focus, origin, layers, purpose, structure, joint, transition, motion, locality, contest, veto, stable, results)) > 1 or threshold != review_fused.THRESHOLD:
                raise ValueError("통합 판정 기준 오류")
            if results:
                modal_added = review_results.validate(r, CATEGORIES)
            elif stable:
                modal_added = review_stable.validate(r, CATEGORIES)
            elif veto:
                modal_added = review_veto.validate(r, CATEGORIES)
            elif contest:
                modal_added = review_contest.validate(r, CATEGORIES)
            elif locality:
                modal_added = review_locality.validate(r, CATEGORIES)
            elif motion:
                modal_added = review_motion.validate(r, CATEGORIES)
            elif transition:
                modal_added = review_transition.validate(r, CATEGORIES)
            elif joint:
                modal_added = review_joint.validate(r, CATEGORIES)
            elif structure:
                modal_added = review_structure.validate(r, CATEGORIES)
            elif purpose:
                modal_added = review_purpose.validate(r, CATEGORIES)
            elif layers:
                modal_added = review_layers.validate(r, CATEGORIES)
            elif origin:
                modal_added = review_origin.validate(r, CATEGORIES)
            elif focus:
                modal_added = review_focus.validate(r, CATEGORIES, original=original_focus)
            elif utility:
                modal_added = review_utility.validate(r, CATEGORIES)
            elif semantic:
                modal_added = review_semantic.validate(r, CATEGORIES)
            elif refined:
                modal_added = review_refined.validate(r, CATEGORIES)
            elif spatial:
                modal_added = review_spatial.validate(r, CATEGORIES)
            elif detector:
                modal_added = review_detector.validate(r, CATEGORIES)
            elif pixel:
                modal_added = review_pixel.validate(r, CATEGORIES)
            elif surface:
                modal_added = review_surface.validate(r, CATEGORIES)
            elif search:
                modal_added = review_search.validate(r, CATEGORIES, original=original_search)
            else:
                modal_added = (review_banner if banner else review_fused).validate(r, CATEGORIES)
        if calibrated or evidence:
            limit = calibration.threshold(r["first"], threshold)
            if evidence:
                modal_added = review_evidence.validate(r, CATEGORIES, score is None or score < limit)
                _measurement(r["evidence4_ms"])
            added = modal_added or score is not None and threshold <= score < limit
            if (enhanced or threshold != signals.BASE or r.get("effective_threshold") != limit
                    or r.get("high_review") is not added):
                raise ValueError("유형별 기준과 추가 재검토 기록이 일치하지 않습니다.")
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
        should_review = modal_added if utility or focus or origin or layers or purpose or structure or joint or transition or motion or locality or contest or veto or stable or results else modal_added or score is None or score < limit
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
                # A validated before-image vote may correct a first pass without 8B.
                and r["first"] != (r["before_transition"] if transition or motion or locality or contest or veto or stable or results else _prediction(r))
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
            params = calibration.settings()
            if key == EVIDENCE:
                params.update(review_evidence.settings())
            if key == FUSED:
                params = review_fused.settings()
            if key == BANNER:
                params = review_banner.settings()
            original_search = key == SEARCH and model["params"].get("policy") == review_search.FIRST_POLICY
            if key == SEARCH:
                params = review_search.settings(original=original_search)
            if key == SURFACE:
                original = model["params"].get("policy") == "qwen-search-task-v1"
                params = review_surface.settings(original=original)
            original_focus = False
            if key == RESULTS:
                params = review_results.settings()
            elif key == STABLE:
                params = review_stable.settings()
            if key == VETO:
                params = review_veto.settings()
            if key == CONTEST:
                params = review_contest.settings()
            if key == LOCALITY:
                params = review_locality.settings()
            if key == MOTION:
                params = review_motion.settings()
            if key == TRANSITION:
                params = review_transition.settings()
            if key == JOINT:
                params = review_joint.settings()
                # The first joint experiment predates the stricter input checks
                # and the path-safe wording for the MLflow trigger. Replay its
                # exact configuration against the same weights and predictions.
                previous = "cacc069d2261a1da1f23d73c011a412634dd998da5e69afce2501263aa730cec"
                if model["params"].get("joint_sha256") == previous:
                    params.update(joint_sha256=previous,
                        trigger="Reassess active surfaces with search/strip relations, then rank visible task evidence")
            if key == STRUCTURE:
                params = review_structure.settings()
            if key == PURPOSE:
                params = review_purpose.settings()
            if key == LAYERS:
                params = review_layers.settings()
            if key == ORIGIN:
                params = review_origin.settings()
            if key == FOCUS:
                params = review_focus.settings()
                original_focus = model["params"].get("policy") == "qwen-focus-v1"
                if model["params"].get("focus_code_sha256") == review_focus.V2_SHA:
                    params["focus_code_sha256"] = review_focus.V2_SHA
                if original_focus:
                    params.update(policy="qwen-focus-v1", focus_code_sha256=review_focus.V1_SHA)
            if key == UTILITY:
                params = review_utility.settings()
            if key == SEMANTIC:
                params = review_semantic.settings()
            if key == REFINED:
                params = review_refined.settings()
            if key == SPATIAL:
                params = review_spatial.settings()
                # Before thresholds could be injected, the default spatial policy
                # had identical routing and a different source file checksum.
                original = "aaf90bb621eb26e3528831b1c009f87bc36619d1c69731b031c149cce2875a46"
                if model["params"].get("region_policy_sha256") == original:
                    params["region_policy_sha256"] = original
            if key == DETECTOR:
                params = review_detector.settings()
            if key == PIXEL:
                params = review_pixel.settings(original=model["params"].get("policy") == review_pixel.FIRST_POLICY)
            # Stable introduced an optional OCR reader. All earlier policies
            # still use the default path, including the archived veto run.
            prior_reader = "a8ed38a21d1d76d949e85edd6fc12be57956c2a4a9e9105893f60176fef99617"
            if (key not in (STABLE, RESULTS) and "semantic_policy_sha256" in params
                    and model["params"].get("semantic_policy_sha256") == prior_reader):
                params = dict(params, semantic_policy_sha256=prior_reader)
            if key in (CALIBRATED, EVIDENCE, FUSED, BANNER, SEARCH, SURFACE, PIXEL, DETECTOR, SPATIAL, REFINED, SEMANTIC, UTILITY, FOCUS, ORIGIN, LAYERS, PURPOSE, STRUCTURE, JOINT, TRANSITION, MOTION, LOCALITY, CONTEST, VETO, STABLE, RESULTS) and any(
                model["params"].get(k) != v for k, v in params.items()
            ):
                raise ValueError("기록한 재검토 기준이 보정 자료와 다릅니다.")
            validate_route(ordered, model["params"]["threshold"], key == CONSENSUS,
                           calibrated=key == CALIBRATED, evidence=key == EVIDENCE, fused=key == FUSED, banner=key == BANNER, search=key == SEARCH,
                           surface=key == SURFACE, pixel=key == PIXEL, detector=key == DETECTOR, spatial=key == SPATIAL, refined=key == REFINED, semantic=key == SEMANTIC, utility=key == UTILITY, focus=key == FOCUS, origin=key == ORIGIN, layers=key == LAYERS, purpose=key == PURPOSE, structure=key == STRUCTURE, joint=key == JOINT, transition=key == TRANSITION, motion=key == MOTION, locality=key == LOCALITY, contest=key == CONTEST, veto=key == VETO, stable=key == STABLE, results=key == RESULTS, original_search=original_search, original_focus=original_focus)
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
            "ready_ms": row.get("ready_ms"),
            "review_batch_end": row.get("review_batch_end"),
            "peak_rss_mib": row.get("peak_rss_mib"),
            **(
                {
                    **{
                        k: row[k] for k in (*signals.FIELDS, *SWITCH_FIELDS, "high_review", *review_evidence.FIELDS, *review_fused.FIELDS, *review_banner.FIELDS, *review_search.FIELDS, *review_surface.FIELDS, *review_pixel.FIELDS, *review_detector.FIELDS, *review_spatial.FIELDS, *review_refined.FIELDS, *review_semantic.FIELDS, *review_utility.FIELDS, *review_focus.FIELDS, *review_origin.FIELDS, *review_layers.FIELDS, *review_purpose.FIELDS, *review_structure.FIELDS, *review_joint.FIELDS, *review_stable.FIELDS, *RESULT_FIELDS) if k in row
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
                        f" 재검토 대기 평균 {row['wait_mean_ms'] / 1000:.2f}초, "
                        f"P90 {row['wait_p90_ms'] / 1000:.2f}초, "
                        f"최대 {row['wait_max_ms'] / 1000:.2f}초입니다."
                        if row["model"] in BATCHED and row["reviewed"]
                        else ""
                    )
                    if row["model"] in LOW_MEMORY
                    else "두 서버와 보조 모델, Vision의 물리 메모리를 매 시점 합산했습니다."
                    if row["model"] == CONSENSUS
                    else "두 서버의 물리 메모리를 매 시점 합산했습니다."
                )
            )
        if "high_reviewed" in row:
            lines.append(
                f"- 기본 기준을 통과한 화면 중 추가로 {row['high_reviewed']}장 재검토. "
                f"첫 오답 {row['high_errors']}장, 수정 {row['high_fixed']}장, "
                f"새 오답 {row['high_regressed']}장."
            )
    if any(row.get("peak_rss_mib") for row in rows):
        lines.extend(["", "물리 점유량에는 파일로 매핑된 가중치가 빠질 수 있습니다. 같은 시점에 측정한 RSS도 함께 비교하세요. 두 값은 합산하지 않습니다."])
        for row in rows:
            if row.get("peak_rss_mib"):
                lines.append(
                    f"- {NAMES[row['model']]} 최대 RSS {row['peak_rss_mib']:.2f} MiB, "
                    f"모델 교체 {row['switch_total_ms'] / 1000:.2f}초"
                    + (f", 전체 {row['batch_wall_ms'] / 1000:.2f}초" if row.get("batch_wall_ms") else "")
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
