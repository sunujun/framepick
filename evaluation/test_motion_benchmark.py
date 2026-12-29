"""Offline arithmetic checks and negative controls for the paired motion archive."""
import copy
import json
import unittest

try:
    from . import verify_motion as benchmark
except ImportError:
    import verify_motion as benchmark


class MotionComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = benchmark.bench.read(benchmark.ARCHIVE)
        cls.cases = json.loads(benchmark.DECISIONS.read_text(encoding="utf-8"))

    def test_count_conservation(self):
        report = benchmark.summarize(self.rows, self.cases)
        old, new = report["transition"], report["motion"]
        self.assertEqual(new["correct"] - old["correct"], report["paired"]["better"] - report["paired"]["worse"])
        for index, arm in enumerate((old, new)):
            rows = self.rows[50*index:50*(index+1)]
            self.assertEqual(arm["paired_frames"], 50)
            self.assertEqual(arm["fixed"] + arm["direct_fixed"], arm["all_fixed"])
            self.assertEqual(arm["regressed"] + arm["direct_regressed"], arm["all_regressed"])
            self.assertEqual(arm["direct_fixed"],sum(not r["reviewed"] and r["first"] != r["label"] == r["predicted"] for r in rows))
            self.assertEqual(50 - arm["first_errors"] + arm["all_fixed"] - arm["all_regressed"], arm["correct"])
            self.assertEqual(arm["search_reference_n"], 20)
            self.assertEqual(arm["banner_reference_n"], 20)
            self.assertEqual(arm["gate_scored"], arm["gate_overrides"] + arm["gate_retained"])
            self.assertEqual(arm["initial_surface_correct"] + arm["gate_corrected"] - arm["gate_harmed"],
                             arm["after_gate_correct"])
            self.assertEqual(arm["change_open_tp"] + arm["change_open_fp"], arm["opened_by_change"])
            self.assertEqual(arm["search_false_positive"], arm["passive_static_fp"] + arm["passive_changed_fp"])
            self.assertAlmostEqual(arm["change_ms_mean"] * 50, arm["transition_ms"])
            self.assertEqual(sum(r["before_transition"] == r["label"] for r in rows)
                             + arm["transition_fixes"] - arm["transition_losses"], arm["correct"])
            self.assertEqual(arm["banner_state_correct"],
                             30 - arm["banner_false_positive"] + arm["banner_true_positive"])
            self.assertEqual(arm["condition_banner_correct"], arm["banner_correct"])
            for kind in benchmark.EVENTS:
                subset = [r for r, case in zip(rows, self.cases, strict=True) if case["condition"] == kind]
                self.assertEqual(arm[kind + "_n"], 10)
                self.assertEqual(arm[kind + "_correct"], sum(benchmark.bench.ok(r) for r in subset))
                self.assertEqual(arm[kind + "_search"], sum(r["search_state"] == "active" for r in subset))
                self.assertEqual(arm[kind + "_banner"], sum(r["is_banner"] for r in subset))
            self.assertEqual(arm["open_search"] + arm["stay_search"], arm["search_true_positive"])
            self.assertEqual(sum(arm[k + "_correct"] for k in benchmark.EVENTS), arm["correct"])
        self.assertEqual(new["motion_event_correct"],
                         sum(c["condition"] == c["revision"]["motion_kind"] for c in self.cases))
        self.assertEqual(sum(new["motion_" + k + "_count"] for k in benchmark.EVENTS), 50)
        self.assertEqual(new["motion_deferred"], new["gate_retained"])
        self.assertEqual(new["foreground_correct"], new["after_gate_correct"])

    def test_both_traces_are_required_and_checked(self):
        for arm in ("baseline_revision", "revision"):
            for key in ("gate_override", "opened_by_change", "transition_state_changed", "transition_banner_changed"):
                with self.subTest(arm=arm, field=key):
                    cases = copy.deepcopy(self.cases)
                    trace = cases[0][arm]
                    trace[key] = not trace[key]
                    with self.assertRaises(ValueError):
                        benchmark.recompute(self.rows, cases)
            for key, value in (("change_status", "missing"), ("change_ratio", float("nan")),
                               ("change_ms", -1.), ("gate_score", True), ("open_score", 1.2),
                               ("proposal_scores", {}), ("prior_state", "invalid"),
                               ("before_transition", "invalid"), ("surface_after_gate", "unknown")):
                with self.subTest(arm=arm, field=key):
                    cases = copy.deepcopy(self.cases)
                    cases[0][arm][key] = value
                    with self.assertRaises(ValueError):
                        benchmark.recompute(self.rows, cases)

    def test_event_probabilities_and_image_observations(self):
        for field, value in (("motion_kind", "unknown"), ("motion_stay", None), ("motion_control", False),
                             ("motion_close", float("inf")), ("motion_banner", -1.), ("motion_open", 1.1)):
            with self.subTest(field=field):
                cases = copy.deepcopy(self.cases)
                cases[0]["revision"][field] = value
                with self.assertRaises(ValueError):
                    benchmark.recompute(self.rows, cases)
        cases = copy.deepcopy(self.cases)
        trace = cases[0]["revision"]
        trace["open_score"] = .1 if trace["open_score"] != .1 else .2
        with self.assertRaises(ValueError):
            benchmark.recompute(self.rows, cases)
        cases = copy.deepcopy(self.cases)
        trace = cases[0]["revision"]
        for k in benchmark.EVENTS:
            trace["motion_" + k] = .1
        with self.assertRaises(ValueError):
            benchmark.recompute(self.rows, cases)

    def test_invalid_conditions_and_order(self):
        for kind, changed in (("stay", "open"), ("open", "control"), ("banner", "unknown")):
            with self.subTest(condition=kind):
                cases = copy.deepcopy(self.cases)
                next(c for c in cases if c["condition"] == kind)["condition"] = changed
                with self.assertRaises(ValueError):
                    benchmark.recompute(self.rows, cases)
        with self.assertRaises(ValueError):
            benchmark.recompute(self.rows, self.cases[::-1])


class DecisionRules(unittest.TestCase):
    def test_opening_requires_learned_approval_and_search_support(self):
        # A temporal candidate may differ from the static argmax. The binary
        # transition policy still promotes a strong corroborated open separately.
        scores = dict(search=.1, modal=.1, banner=.1, page=.7)
        row = dict(first="랜딩", retry_status="skip")
        trace = dict(proposal_scores=scores, prior_state="inline", prior_banner=False,
                     gate_candidate="search", search_corroborated=True,
                     gate_override=True, gate_score=.666667, opened_by_change=True,
                     surface_after_gate="search", change_ratio=.2, open_score=.9)
        self.assertEqual(benchmark._decision(row, trace, "motion", "open"), ("page", "search", "search", True))
        for changes in (dict(gate_score=.666666), dict(search_corroborated=False)):
            with self.assertRaises(ValueError):
                benchmark._decision(row, dict(trace, **changes), "motion", "open")
            held = dict(trace, **changes, gate_override=False, surface_after_gate="page", opened_by_change=False)
            self.assertEqual(benchmark._decision(row, held, "motion", "open"), ("page", "search", "page", False))
        old = dict(trace, gate_candidate="page", gate_score=None, gate_override=False, surface_after_gate="page")
        self.assertEqual(benchmark._decision(row, old, "transition", None), ("page", "page", "page", True))

    def test_close_banner_and_changed_retry_candidates(self):
        p = dict(search=.55, modal=.1, banner=.2, page=.15)
        self.assertEqual(benchmark._candidate(p, "search", "close", False), "banner")
        self.assertEqual(benchmark._candidate(p, "page", "banner", False), "banner")
        self.assertEqual(benchmark._candidate(p, "search", "close", True), "search")
        self.assertEqual(benchmark._candidate(p, "page", "banner", True), "search")
