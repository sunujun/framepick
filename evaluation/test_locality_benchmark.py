"""Negative controls for anonymous screen-change replay, without inference."""
import copy
import json
import unittest

try:
    from . import verify_locality as benchmark
except ImportError:
    import verify_locality as benchmark


class EvidenceChecks(unittest.TestCase):
    def test_stay_nominates_only_in_new_policy_and_needs_support(self):
        row = dict(first="랜딩", retry_status="skip")
        trace = dict(proposal_scores=dict(page=.7, banner=.1, search=.1, modal=.1),
                     prior_state="inline", prior_banner=False, search_corroborated=True,
                     gate_candidate="page", gate_score=None, gate_override=False,
                     opened_by_change=False, surface_after_gate="page")
        self.assertEqual(benchmark._decision(row, trace, "motion", "stay"),
                         ("page", "page", "page", False))
        with self.assertRaises(ValueError):
            benchmark._decision(row, trace, "locality", "stay")
        promoted = dict(trace, gate_candidate="search", gate_score=.666667, gate_override=True,
                        opened_by_change=True, surface_after_gate="search")
        self.assertEqual(benchmark._decision(row, promoted, "locality", "stay"),
                         ("page", "search", "search", True))
        for override in (dict(gate_score=.666666), dict(search_corroborated=False)):
            blocked = dict(promoted, **override)
            with self.assertRaises(ValueError):
                benchmark._decision(row, blocked, "locality", "stay")
            blocked.update(gate_override=False, surface_after_gate="page", opened_by_change=False)
            self.assertEqual(benchmark._decision(row, blocked, "locality", "stay"),
                             ("page", "search", "page", False))
        self.assertEqual(benchmark._decision(dict(row, retry_status="changed"), trace, "locality", "stay"),
                         ("page", "page", "page", False))

    def test_region_mask_and_blend(self):
        trace = dict(change_status="paired", scene_kind="control", scene_stay=.4,
                     motion_kind="stay", motion_stay=round(.4 + .5 * benchmark.LOCAL_WEIGHT, 7),
                     local_stay=.9, vicinity_box=[0, .1, .5, .5], vicinity_change=.1,
                     outside_change=.3, change_ratio=.25)
        benchmark._region(trace)
        for key, value in (("vicinity_box", [0, .1, .4, .5]), ("vicinity_box", [.1, 0, 1, 1]),
                           ("vicinity_box", [0, 0, .5, .5001]), ("vicinity_change", True),
                           ("outside_change", .301), ("change_ratio", .2), ("scene_kind", "unknown"),
                           ("scene_stay", float("nan")), ("local_stay", None), ("motion_stay", .4)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                benchmark._region(dict(trace, **{key: value}))

    def test_no_region_reuses_scene_and_unpaired_has_no_scores(self):
        trace = dict(change_status="paired", scene_kind="control", scene_stay=.2,
                     motion_kind="control", motion_stay=.2, local_stay=None,
                     vicinity_box=None, vicinity_change=None, outside_change=.1, change_ratio=.1)
        benchmark._region(trace)
        for override in (dict(motion_kind="open"), dict(local_stay=0.), dict(vicinity_change=.01),
                         dict(outside_change=.2), dict(motion_stay=.3)):
            with self.subTest(override=override), self.assertRaises(ValueError):
                benchmark._region(dict(trace, **override))
        for status in ("missing", "mismatch"):
            blank = dict(trace, change_status=status, scene_kind="unknown", scene_stay=None,
                         motion_kind="unknown", motion_stay=None, outside_change=None, change_ratio=None)
            benchmark._region(blank)
            with self.assertRaises(ValueError):
                benchmark._region(dict(blank, scene_stay=0.))


class LocalityComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = benchmark.bench.read(benchmark.ARCHIVE)
        cls.cases = json.loads(benchmark.DECISIONS.read_text(encoding="utf-8"))

    def test_counts_and_gate_conservation(self):
        report = benchmark.summarize(self.rows, self.cases)
        old, new = (report[m] for m in benchmark.MODES)
        self.assertEqual(new["correct"] - old["correct"], report["paired"]["better"] - report["paired"]["worse"])
        for i, (name, key) in enumerate(zip(benchmark.MODES, ("baseline_revision", "revision"), strict=True)):
            arm = report[name]
            rows = self.rows[50*i:50*(i+1)]
            self.assertEqual(arm["paired_frames"], 50)
            self.assertEqual(arm["search_reference_n"], 20)
            self.assertEqual(arm["banner_reference_n"], sum(r["banner_reference"] for r in rows))
            self.assertEqual(arm["banner_state_correct"], sum(r["is_banner"] == r["banner_reference"] for r in rows))
            self.assertEqual(arm["open_search"] + arm["stay_search"], arm["search_true_positive"])
            self.assertEqual(arm["motion_event_correct"], sum(c["condition"] == c[key]["motion_kind"] for c in self.cases))
            self.assertEqual(sum(arm["motion_" + k + "_count"] for k in benchmark.EVENTS), 50)
            self.assertEqual(arm["gate_scored"], arm["gate_overrides"] + arm["motion_deferred"])
            self.assertEqual(arm["initial_surface_correct"] + arm["gate_corrected"] - arm["gate_harmed"],
                             arm["foreground_correct"])
            self.assertEqual(arm["after_gate_correct"], arm["foreground_correct"])
            self.assertEqual(arm["change_open_tp"] + arm["change_open_fp"], arm["opened_by_change"])
            self.assertAlmostEqual(arm["change_ms_mean"] * 50, arm["transition_ms"])
            self.assertEqual(sum(r["before_transition"] == r["label"] for r in rows)
                             + arm["transition_fixes"] - arm["transition_losses"], arm["correct"])
            self.assertEqual(50 - arm["first_errors"] + arm["all_fixed"] - arm["all_regressed"], arm["correct"])
            for kind in benchmark.EVENTS:
                subset = [r for r, c in zip(rows, self.cases, strict=True) if c["condition"] == kind]
                self.assertEqual(arm[kind + "_n"], 10)
                self.assertEqual(arm[kind + "_correct"], sum(benchmark.bench.ok(r) for r in subset))
                self.assertEqual(arm[kind + "_search"], sum(r["search_state"] == "active" for r in subset))
                self.assertEqual(arm[kind + "_banner"], sum(r["is_banner"] for r in subset))
        self.assertEqual(new["scene_event_correct"] + new["scene_fixes"] - new["scene_losses"],
                         new["motion_event_correct"])
        self.assertEqual(new["vicinity_count"], sum(c["revision"]["vicinity_box"] is not None for c in self.cases))
        self.assertLessEqual(new["scene_revisions"], new["vicinity_count"])
        self.assertEqual(new["scene_revisions"], sum(c["revision"]["scene_kind"] != c["revision"]["motion_kind"]
                                                     for c in self.cases))

    def test_reject_corruption_in_either_policy(self):
        for arm in ("baseline_revision", "revision"):
            for key, value in (("gate_override", None), ("motion_kind", "unknown"), ("motion_open", True),
                               ("motion_stay", float("nan")), ("change_ms", -1), ("before_transition", ""),
                               ("change_status", "missing"), ("surface_after_gate", "invalid")):
                with self.subTest(arm=arm, key=key):
                    cases = copy.deepcopy(self.cases)
                    cases[0][arm][key] = value
                    with self.assertRaises(ValueError):
                        benchmark.recompute(self.rows, cases)
        for field in ("open_score", "change_ratio"):
            cases = copy.deepcopy(self.cases)
            trace = cases[0]["baseline_revision"]
            trace[field] = 1 if trace[field] != 1 else 0
            with self.assertRaises(ValueError):
                benchmark.recompute(self.rows, cases)
        with self.assertRaises(ValueError):
            benchmark.recompute(self.rows, self.cases[::-1])
