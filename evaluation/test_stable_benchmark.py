"""Negative controls for anonymous screen-change replay, without inference."""
import copy
import json
import unittest

try:
    from . import verify_stable as benchmark
except ImportError:
    import verify_stable as benchmark


class StableComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = benchmark.bench.read(benchmark.ARCHIVE)
        cls.cases = json.loads(benchmark.DECISIONS.read_text(encoding="utf-8"))

    def test_counts_and_gate_conservation(self):
        report = benchmark.summarize(self.rows, self.cases)
        old, new = (report[m] for m in benchmark.MODES)
        self.assertEqual(new["correct"] - old["correct"], report["paired"]["better"] - report["paired"]["worse"])
        self.assertEqual(new["all_excluded_candidates"],sum(len(r["revision"]["excluded"]) for r in self.cases))
        self.assertEqual(new["exclusion_count"],sum(bool(r["revision"]["excluded"]) for r in self.cases))
        for arm in (old,new):
            self.assertEqual(arm["paired_frames"],50)
            self.assertEqual(arm["search_reference_n"],20)
            self.assertLessEqual(arm["results_with_task"],arm["results_search_hits"])
            self.assertLessEqual(arm["results_search_hits"]+arm["result_as_modal"],arm["result_reference_n"])
        self.assertEqual(new["rivalry_count"],sum(c["revision"]["rivalry_score"] is not None for c in self.cases))
        self.assertEqual(new["task_protected_count"],sum(c["revision"]["task_protected"] for c in self.cases))
        self.assertLessEqual(new["ocr_recovered_count"],new["ocr_retry_count"])
        for case in self.cases:
            self.assertNotIn(case["revision"]["surface_after_gate"],case["revision"]["excluded"])

    def test_invalid_pruning_fails(self):
        for key,value in (("candidate_scores",dict.fromkeys(benchmark.STATES,.4)),
                          ("task_keep_score",True),("rivalry_score",-1),("ocr_attempts",False),
                          ("ocr_recovered",not self.cases[0]["revision"]["ocr_recovered"]),
                          ("task_protected",not self.cases[0]["revision"]["task_protected"]),
                          ("original_ranking",{}),("excluded",["unknown"]),("result_score",True),("field_change",-1),
                          ("exclusion_scores",{}),("input_box",[.85,0.,.6,.8])):
            cases=copy.deepcopy(self.cases)
            cases[0]["revision"][key]=value
            with self.assertRaises(ValueError):
                benchmark.recompute(self.rows,cases)
