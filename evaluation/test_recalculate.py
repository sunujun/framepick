"""Small invariants and independent checks against the archived experiment logs."""

import unittest

if __package__:
    from . import recalculate as r
else:
    import recalculate as r


class MetricTests(unittest.TestCase):
    def test_multiple_labels_are_compared_per_screen(self):
        rows = [
            {"gold": "설정|편집", "pred": "편집|목록"},
            {"gold": "목록", "pred": "설정"},
        ]
        counts = r.score(rows, "pred")
        self.assertEqual(counts, r.Counts(1, 2, 2))
        self.assertAlmostEqual(counts.f1, 1 / 3)
        self.assertEqual(r.score(rows, "pred", True), r.Counts(0, 1, 1))

    def test_exact_requires_primary_match_and_ignores_secondary_order(self):
        rows = [
            {"primary_hit": "0", "gold": "", "pred": ""},
            {"primary_hit": "1", "gold": "편집|목록", "pred": "목록|편집"},
        ]
        self.assertEqual(r.exact(rows, "pred"), 1)

    def test_zero_denominator_is_undefined(self):
        empty = r.score([{"gold": "", "pred": ""}], "pred")
        self.assertIsNone(empty.precision)
        self.assertIsNone(empty.recall)
        self.assertIsNone(empty.f1)

    def test_invalid_label_or_duplicate(self):
        for cell in ("설정|설정", "미확인"):
            with self.assertRaises(ValueError):
                r.labels(cell)


class ArchiveTests(unittest.TestCase):
    def test_first_evaluation(self):
        rows = r.load("initial")
        self.assertEqual(r.exact(rows, "auto"), 25)
        self.assertEqual([r.exact(rows, c) for c in ("before", "after")], [29, 30])
        self.assertEqual(r.score(rows, "before"), r.Counts(10, 9, 6))
        self.assertEqual(r.score(rows, "after"), r.Counts(10, 7, 6))
        self.assertEqual(r.score(rows, "before", True), r.Counts(10, 8, 0))
        self.assertEqual(r.score(rows, "after", True), r.Counts(10, 6, 0))
        self.assertEqual(r.mean_ms(rows, "before"), 2208.62)
        self.assertEqual(r.mean_ms(rows, "after"), 2202.82)

    def test_replay_excludes_intermediate_models_from_timings(self):
        rows = r.load("replay")
        self.assertEqual(r.exact(rows, "auto"), 17)
        self.assertEqual([r.exact(rows, c) for c in ("before", "after")], [21, 25])
        self.assertEqual(r.score(rows, "before"), r.Counts(7, 8, 7))
        self.assertEqual(r.score(rows, "after"), r.Counts(7, 4, 7))
        self.assertEqual(r.score(rows, "before", True), r.Counts(7, 8, 4))
        self.assertEqual(r.score(rows, "after", True), r.Counts(7, 4, 4))
        self.assertAlmostEqual(r.score(rows, "after").f1, 0.56)
        self.assertEqual(r.mean_ms(rows, "before"), 2046.58)
        self.assertEqual(r.mean_ms(rows, "after"), 2046.02)
        self.assertEqual(r.score(rows, "v6", True), r.Counts(7, 7, 4))
        self.assertEqual(r.score(rows, "v6_1", True), r.Counts(7, 8, 4))

    def test_focused_weighted_counts_and_remaining_errors(self):
        rows = r.load("focused")
        self.assertEqual(r.score(rows, "before", True), r.Counts(4, 7, 1))
        self.assertEqual(r.score(rows, "after", True), r.Counts(4, 3, 1))
        calc = [row for row in rows if row["group"] == "calculator"]
        self.assertEqual(len(calc), 14)
        self.assertEqual(r.score(calc, "before", True).fp, 6)
        self.assertEqual(r.score(calc, "after", True).fp, 2)


if __name__ == "__main__":
    unittest.main()
