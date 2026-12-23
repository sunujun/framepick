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


class LaterModelTests(unittest.TestCase):
    def test_recheck_is_the_same_cohort_and_uses_its_own_primary(self):
        rows = r.read_rows("relations", 50)
        expected = {
            # Primary, full candidate, full auto, Qwen, mean, median, P90, FP.
            "v62": (39, 25, 26, 17, 2104.76, 776.5, 4959, 8),
            "v8": (39, 26, 26, 9, 1438.28, 683.5, 4785, 7),
            "v81": (40, 27, 26, 12, 1631.52, 694.5, 4718, 7),
        }
        for key, values in expected.items():
            with self.subTest(key=key):
                result = r.predictions(rows, key)
                primary = sum(int(x["primary_hit"]) for x in result)
                self.assertEqual(
                    (primary, r.exact(result, "pred"), r.exact(result, "auto")),
                    values[:3],
                )
                self.assertEqual(r.timing(rows, key), values[3:7])
                self.assertEqual(
                    r.score(result, "pred", True), r.Counts(2, values[7], 5)
                )
                self.assertEqual(r.score(result, "auto", True), r.Counts(0, 1, 7))
                self.assertEqual(r.score(result, "pred"), r.Counts(2, values[7] + 3, 6))

        retained = [x for x in rows if x["retained"] == "1"]
        changed = [x for x in rows if x["v8"] != x["v81"]]
        self.assertEqual(len(retained), 3)
        self.assertEqual(len(changed), 1)
        self.assertIn(changed[0], retained)
        self.assertEqual(r.paired_tasks(rows, expected), (45, [21, 23, 23]))
        self.assertEqual(sum(x["a_setting"] != x["b_setting"] for x in rows), 5)

    def test_qwen_savings_use_paired_screens_including_slowdowns(self):
        rows = r.read_rows("relations", 50)
        count, saved, total = r.qwen_savings(rows)
        self.assertEqual((count, saved, total), (8, 33139, 33324))
        self.assertEqual(r.pct(saved / total), "99.4%")

    def test_unanswered_tasks_and_distinct_cohorts(self):
        versions = ("v62", "v8")
        for name, n, common, correct, fp, fn in [
            ("relations_holdout", 34, (32, [17, 16]), 1, (6, 5), 0),
            ("relations_probe", 41, (39, [16, 18]), 10, (7, 7), 2),
        ]:
            rows = r.read_rows(name, n)
            self.assertEqual(r.paired_tasks(rows, versions), common)
            for key, expected, errors in zip(versions, (23, 24), fp):
                result = r.predictions(rows, key)
                self.assertEqual(sum(int(x["primary_hit"]) for x in result), expected)
                self.assertEqual(
                    r.score(result, "pred", True), r.Counts(correct, errors, fn)
                )
                self.assertNotIn("v81", rows[0])

    def test_choice_probe_is_separate_from_main_comparison(self):
        rows = r.read_rows("choices", 50)
        self.assertTrue(all(x["groups"] == "0" for x in rows))
        for key, fp, mean in [("v62", 7, 2234.56), ("v7", 6, 2214.4)]:
            result = r.predictions(rows, key)
            self.assertEqual(r.score(result, "pred", True), r.Counts(6, fp, 7))
            self.assertEqual(r.timing(rows, key)[:2], (18, mean))

        probe = r.read_rows("choice_probe", 65)
        self.assertEqual(r.binary_settings(probe, "v62"), r.Counts(3, 18, 2))
        self.assertEqual(r.binary_settings(probe, "v7"), r.Counts(2, 16, 3))
        grouped = [x for x in probe if x["groups"] == "1"]
        self.assertEqual(len(grouped), 8)
        self.assertEqual(r.binary_settings(grouped, "stripped"), r.Counts(0, 7, 0))
        self.assertEqual(r.binary_settings(grouped, "v7"), r.Counts(0, 6, 0))
        self.assertIsNone(r.binary_settings(grouped, "v7").recall)

    def test_invalid_or_empty_primary_is_not_counted(self):
        for value in ("", "|설정", "설정|설정", "도구|목록|편집|상세"):
            with self.assertRaises(ValueError):
                r.split_labels(value)


if __name__ == "__main__":
    unittest.main()
