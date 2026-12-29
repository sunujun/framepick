"""Matched inputs can have different primary answers and different review schedules."""
import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class FusedRun(unittest.TestCase):
    def test_covered_strata(self):
        groups = v.paired("fused", v.read("fused"))
        for key, rows in groups.items():
            stats = v.summarize(rows)
            self.assertEqual((stats["modal_reference"], stats["banner_reference"],
                              stats["ordinary_reference"]), (13, 10, 27))
            self.assertEqual(stats["correct"], stats["modal_reference_correct"]
                             + stats["banner_reference_correct"] + stats["ordinary_correct"])
            if key == "fused":
                self.assertEqual(stats["evidence4_total_ms"], 0)
                self.assertEqual(stats["reviewed"], stats["trimmed_views"]
                                 + stats["compact_views"] + stats["focus_views"])

    def test_measured_totals_include_the_two_long_requests(self):
        # The follow-up decision replay has no new timings and must not replace this run.
        groups = v.paired("fused", v.read("fused"))
        fields = ("correct", "first_correct", "reviewed", "mean_ms", "wait_mean_ms",
                  "batch_wall_ms", "peak_rss_mib", "peak_mib", "modal_true_positive", "banner_as_modal")
        expected = {
            "evidence": (36, 33, 25, 5505.3944, 15131.9432, 278402.55, 6949.03, 2195.26, 9, 4),
            "fused": (38, 35, 25, 5518.9032, 18629.8784, 278954.86, 6726.2, 1951.91, 10, 3),
        }
        for key, rows in groups.items():
            stats = v.summarize(rows)
            self.assertEqual(tuple(round(stats[k], 4) for k in fields), expected[key])
        self.assertEqual(sum(a["reviewed"] and b["reviewed"]
                             for a, b in zip(*groups.values())), 17)

    def test_every_observation_charged_exactly_once(self):
        for field, bad in (("evidence4_ms", "1"), ("review_edge", "1024"),
                           ("review_view", "invalid"), ("layer4", ""), ("page4","")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                raw = v.read("fused")
                row = next(r for r in raw if r["model"]=="fused" and r["reviewed"]=="True")
                row[field] = bad
                v.paired("fused", raw)

    def test_reference_group_mismatch(self):
        raw = v.read("fused")
        row = next(r for r in raw if r["model"]=="fused" and r["banner_reference"]=="True")
        row["banner_reference"]="False"
        with self.assertRaisesRegex(ValueError,"배너 기준"):
            v.paired("fused",raw)
