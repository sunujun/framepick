"""Replay the masked evidence/previous-calibration comparison without local models."""
import unittest
if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class EvidenceRun(unittest.TestCase):
    def test_modal_annotations_and_paired_scores(self):
        groups = v.paired("evidence", v.read("evidence"))
        baseline, candidate = [v.summarize(rows) for rows in groups.values()]
        self.assertEqual(11, candidate["modal_reference"])
        self.assertEqual(baseline["first_correct"], candidate["first_correct"])
        self.assertEqual(candidate["reviewed"], baseline["reviewed"] + candidate["modal_extra_reviews"])
        for result in (baseline, candidate):
            self.assertEqual(result["correct"], result["modal_reference_correct"] + result["non_modal_correct"])

    def test_published_totals_and_timing_scopes(self):
        groups = v.paired("evidence", v.read("evidence"))
        earlier, latest = [v.summarize(rows) for rows in groups.values()]
        for key, before, after in (
            ("correct", 41, 45), ("reviewed", 20, 20), ("first_correct", 39, 39),
            ("modal_reference_correct", 3, 10), ("non_modal_correct", 38, 35),
            ("mean_ms", 3815.536, 4917.6042), ("wait_mean_ms", 11638.014, 13077.4925),
            ("batch_wall_ms", 195276.24, 249120.47), ("peak_rss_mib", 6772.64, 6836.47),
            ("peak_mib", 1963.99, 2176.83),
        ):
            self.assertAlmostEqual(earlier[key], before, places=4)
            self.assertAlmostEqual(latest[key], after, places=4)
        self.assertEqual((latest["modal_confirmed"], latest["modal_true_positive"]), (14, 11))
        self.assertEqual((latest["disputed"], latest["disputed_correct"]), (13, 10))
        self.assertEqual(sum(r["modal_candidate"] and r["modal_reference"]
                             for r in groups["evidence"]), 5)

    def test_reject_corruption(self):
        for field in ("modal_trigger", "modal_reference", "modal_active", "disputed"):
            raw = v.read("evidence")
            row = next(r for r in raw if r["model"] == "evidence" and r["reviewed"] == "True")
            row[field] = str(row[field] != "True")
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.paired("evidence", raw)

    def test_reject_label_changes_auto_filled_as_cues(self):
        raw = v.read("evidence")
        row = next(r for r in raw if r["model"] == "evidence" and r["reviewed"] == "True")
        row["page8"] = row["label"]
        with self.assertRaisesRegex(ValueError, "단서"):
            v.paired("evidence", raw)
