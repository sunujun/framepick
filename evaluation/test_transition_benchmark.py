import copy
import json
import unittest

try:
    from . import verify_transition as benchmark
except ImportError:
    import verify_transition as benchmark


class TransitionComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = benchmark.bench.read(benchmark.ARCHIVE)
        cls.cases = json.loads(benchmark.DECISIONS.read_text())

    def test_balanced_accounting(self):
        results = benchmark.summarize(self.rows, self.cases)
        old, new = results["joint"], results["transition"]
        self.assertEqual(new["correct"] - old["correct"], results["paired"]["better"] - results["paired"]["worse"])
        self.assertEqual(new["paired_frames"], 50)
        self.assertEqual(new["changed_negatives"], 10)
        self.assertEqual(new["unchanged_negatives"], 20)
        self.assertEqual(new["search_reference_n"], 20)
        self.assertEqual(new["banner_reference_n"], 16)
        self.assertEqual(new["dialog_n"], 8)
        self.assertEqual(new["gate_scored"], new["gate_overrides"] + new["gate_retained"])
        self.assertEqual(new["initial_surface_correct"] + new["gate_corrected"] - new["gate_harmed"],
                         new["after_gate_correct"])
        self.assertEqual(new["change_open_tp"] + new["change_open_fp"], new["opened_by_change"])
        for arm in (old, new):
            self.assertEqual(arm["search_false_positive"], arm["passive_static_fp"] + arm["passive_changed_fp"])

    def test_reject_corrupted_evidence(self):
        for field in ("gate_override", "opened_by_change", "transition_state_changed", "transition_banner_changed"):
            with self.subTest(field=field):
                cases = copy.deepcopy(self.cases)
                trace = cases[0]["revision"]
                trace[field] = not trace[field]
                with self.assertRaises(ValueError):
                    benchmark.recompute(self.rows, cases)

    def test_reject_invalid_observations(self):
        for field, value in (("open_score", 1.1), ("change_status", "missing"),
                             ("change_ms", -1), ("change_ratio", float("nan"))):
            with self.subTest(field=field):
                cases = copy.deepcopy(self.cases)
                cases[0]["revision"][field] = value
                with self.assertRaises(ValueError):
                    benchmark.recompute(self.rows, cases)
