import unittest

try:
    from . import verify_focus as audit
except ImportError:
    import verify_focus as audit


class FocusAuditTests(unittest.TestCase):
    def setUp(self):
        self.rows = audit.read()

    def test_same_sites_and_reference_populations(self):
        results = audit.summarize(self.rows)
        for mode in audit.MODES:
            self.assertEqual(results[mode]["search_reference_n"], 20)
            self.assertEqual(results[mode]["banner_reference_n"], 18)
            self.assertEqual(results[mode]["modal_reference_n"], 27)
            self.assertEqual(results[mode]["class_settings_n"], 7)
        paired = results["paired"]
        self.assertEqual(paired["delta_correct"], paired["better"] - paired["worse"])

    def test_recheck_preserves_first_votes_and_counts_changed_outcomes(self):
        rows = audit.read(audit.ARCHIVE.with_name("focus_recheck.csv"))
        results = audit.summarize(rows)
        paired = results["paired"]
        self.assertEqual(paired["first_changed"], 0)
        self.assertEqual(paired["shared_reviews"], 32)
        self.assertEqual((paired["better"], paired["worse"]), (2, 2))
        for mode, retries, search_fp, banners, modals in (
            ("utility", 6, 1, 18, 24), ("focus", 1, 0, 19, 25)
        ):
            metrics = results[mode]
            self.assertEqual(metrics["correct"], 43)
            self.assertEqual(metrics["reviewed"], paired["shared_reviews"])
            self.assertEqual(metrics["retry_count"], retries)
            self.assertEqual(metrics["search_true_positive"], 19)
            self.assertEqual(metrics["search_false_positive"], search_fp)
            self.assertEqual(metrics["banner_true_positive"], banners)
            self.assertEqual(metrics["modal_true_positive"], modals)

    def test_origin_holdout_and_optional_question_audit(self):
        import json
        rows = audit.read(audit.ARCHIVE.with_name("origin.csv"))
        results = audit.summarize(rows)
        records = json.loads(audit.ARCHIVE.with_name("origin_decisions.json").read_text())
        for arm in audit.ORIGIN_MODES:
            metrics = results[arm]
            self.assertEqual((metrics["correct"], metrics["reviewed"], metrics["regressed"]), (44, 35, 2))
            self.assertEqual((metrics["search_true_positive"], metrics["search_reference_n"]), (19, 20))
            self.assertEqual((metrics["banner_true_positive"], metrics["banner_reference_n"]), (14, 21))
            self.assertEqual(metrics["retry_count"], 0)
        self.assertEqual(results["paired"]["shared_reviews"], 35)
        self.assertEqual(len(records), 50)
        self.assertEqual(sum(x["owner"] is not None for x in records), 22)
        self.assertEqual(sum(x["protect"] is not None for x in records), 23)
        for x, y, d in zip(rows[:50], rows[50:], records):
            self.assertEqual(y["sample"], d["sample"])
            self.assertEqual(x["predicted"], y["predicted"])
            self.assertEqual(d["keep"], (d["protect"] or 0) >= .64)
            self.assertEqual(y["reviewed"], d["probe"] is not None)
            if d["probe"]:
                self.assertFalse(d["probe"]["inTrial"])
                self.assertGreater(d["probe"]["seconds"], 0)
                self.assertEqual(y["retry_ms"], 0)

    def test_unpaired_rejected(self):
        self.rows[51]["sample"] = self.rows[50]["sample"]
        with self.assertRaises(ValueError):
            audit.summarize(self.rows)

    def test_annotation_drift_rejected(self):
        self.rows[50]["banner_reference"] = not self.rows[50]["banner_reference"]
        with self.assertRaises(ValueError):
            audit.summarize(self.rows)

    def test_unpriced_retry_rejected(self):
        row = next(x for x in self.rows if x["interior_used"])
        row["marginal_seconds"] = 1.0
        with self.assertRaises(ValueError):
            audit.summarize(self.rows)

    def test_impossible_time_rejected(self):
        for changed in (dict(ms=float("nan")),dict(wait_ms=-1),dict(peak_mib=0)):
            rows = [dict(self.rows[0], **changed), *self.rows[1:]]
            with self.assertRaises(ValueError):
                audit.summarize(rows)
