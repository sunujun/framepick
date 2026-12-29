"""The evaluation cutoff must be determined solely by the older five datasets."""
import unittest

if __package__:
    from . import fit_review, verify_benchmarks as v
else:
    import fit_review
    import verify_benchmarks as v


class CalibratedRun(unittest.TestCase):
    def test_fixed_history(self):
        self.assertNotIn("calibrated", fit_review.SOURCES)
        self.assertEqual(len(fit_review.history()), 250)
        self.assertEqual(v.historical_limits(), {"도구": 0.9999, "랜딩": 0.999995})

    def test_paired_effect(self):
        pair = v.paired("calibrated", v.read("calibrated"))
        baseline, changed = (v.summarize(x) for x in pair.values())
        self.assertEqual(baseline["first_correct"], changed["first_correct"])
        self.assertEqual(baseline["reviewed"] + changed["high_reviewed"], changed["reviewed"])
        self.assertEqual(baseline["routed_errors"] + changed["high_errors"], changed["routed_errors"])
        self.assertLessEqual(changed["high_fixed"], changed["high_errors"])
        self.assertLessEqual(changed["high_regressed"], changed["high_reviewed"] - changed["high_errors"])

    def test_archived_results(self):
        groups = v.paired("calibrated", v.read("calibrated"))
        fields = ("correct", "reviewed", "routed_errors", "fixed", "regressed",
                  "mean_ms", "wait_mean_ms", "batch_wall_ms", "peak_rss_mib", "peak_mib")
        expected = {
            "mapped": (46, 12, 6, 4, 0, 3184.7232, 14559.59583, 163893.68, 6619.48, 1948.47),
            "calibrated": (45, 14, 7, 4, 1, 3311.1244, 14341.59857, 169056.10, 6712.86, 1949.71),
        }
        for key, values in expected.items():
            totals = v.summarize(groups[key])
            for name, expected_value in zip(fields, values):
                with self.subTest(model=key, metric=name):
                    self.assertAlmostEqual(totals[name], expected_value, places=4)
        additional = [r for r in groups["calibrated"] if r["high_review"]]
        self.assertEqual([(r["label"], r["first"], r["predicted"]) for r in additional],
                         [("기타", "랜딩", "랜딩"), ("랜딩", "랜딩", "상세")])

    def test_no_extra_review_claim_without_evidence(self):
        raw = v.read("calibrated")
        sample = next(r for r in raw if r["model"] == "calibrated")
        sample["high_review"] = str(sample["high_review"] != "True")
        with self.assertRaisesRegex(ValueError, "추가 재검토"):
            v.paired("calibrated", raw)

    def test_reject_edited_threshold(self):
        raw = v.read("calibrated")
        sample = next(r for r in raw if r["model"] == "calibrated")
        sample["effective_threshold"] = "1"
        with self.assertRaisesRegex(ValueError, "적용 기준"):
            v.paired("calibrated", raw)
