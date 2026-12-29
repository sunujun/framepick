"""Negative controls for anonymous screen-change replay, without inference."""
import copy
import json
import unittest

try:
    from . import verify_contest as benchmark
except ImportError:
    import verify_contest as benchmark


class ContestComparison(unittest.TestCase):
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

    def test_ranking_and_closure_integrity(self):
        result=benchmark.recompute(self.rows,self.cases)["contest"]
        self.assertEqual(result["ranked_count"],50)
        self.assertEqual(result["input_count"],sum(c["revision"]["input_box"] is not None for c in self.cases))
        self.assertEqual(result["close_guard_count"],sum(c["revision"]["close_guard"] for c in self.cases))
        for case in self.cases:
            r=case["revision"]
            if r["close_guard"]:
                self.assertNotEqual(r["gate_candidate"],"search")
                self.assertNotEqual(r["surface_after_gate"],"search")
        for key,value in (("candidate_scores",dict.fromkeys(benchmark.STATES,.4)),
                          ("close_guard",not self.cases[0]["revision"]["close_guard"]),
                          ("input_box",[.85,0.,.6,.8]),("field_change",-1),("field_stay",True)):
            cases=copy.deepcopy(self.cases)
            cases[0]["revision"][key]=value
            with self.assertRaises(ValueError):
                benchmark.recompute(self.rows,cases)
