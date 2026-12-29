import json
import unittest

try:
    from . import verify_layers as audit
except ImportError:
    import verify_layers as audit


class LayerAuditTests(unittest.TestCase):
    def setUp(self):
        self.rows = audit.bench.read(audit.ARCHIVE)
        self.details = json.loads(audit.DECISIONS.read_text(encoding="utf-8"))

    def test_paired_archive_and_visibility_precedence(self):
        totals = audit.bench.summarize(self.rows)
        detail = audit.recompute(self.rows, self.details)
        self.assertEqual(sum(len(d["targets"]) for d in self.details), 30)
        self.assertEqual([detail[m]["layer_correct"] for m in audit.bench.LAYER_MODES], [43, 46])
        self.assertEqual(detail["origin"]["reported_boxes"], 0)
        self.assertEqual(detail["layers"]["localized_n"], 10)
        self.assertEqual([totals[m]["search_false_positive"] for m in audit.bench.LAYER_MODES], [3, 1])
        self.assertEqual([totals[m]["banner_true_positive"] for m in audit.bench.LAYER_MODES], [17, 19])
        self.assertEqual([totals[m]["banner_false_positive"] for m in audit.bench.LAYER_MODES], [2, 3])
        self.assertEqual(audit.state("inline", True), "modal")
        self.assertEqual(audit.state("active", True), "search")
        self.assertEqual(totals["paired"]["better"] - totals["paired"]["worse"],
                         totals["paired"]["delta_correct"])
        for mode in audit.bench.LAYER_MODES:
            metrics = totals[mode]
            self.assertEqual(metrics["search_reference_n"], 20)
            self.assertEqual(metrics["modal_reference_n"], 27)
            self.assertEqual(metrics["banner_reference_n"], 20)
            self.assertLessEqual(detail[mode]["localized_n"], detail[mode]["positive_boxes"])
            self.assertLessEqual(detail[mode]["positive_boxes"], metrics["banner_true_positive"])

    def test_missing_or_bad_localization(self):
        targets = [[0, 0, 1, .125], [0, .75, 1, .25]]
        self.assertEqual(audit.overlap([0,.75,1,.125], targets), .5)
        self.assertEqual(audit.overlap(None, targets), 0.)
        self.assertEqual(audit.overlap(targets[0], []), 0.)
        self.details[0]["layers"]["iou"] += .1
        with self.assertRaisesRegex(ValueError, "겹침"):
            audit.recompute(self.rows, self.details)

    def test_corrupt_or_misaligned_records(self):
        for key, value in [("sample", "009"), ("proposal", [0,.95,1,.2]),
                           ("score", float("nan")), ("probabilities", {})]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.recompute(self.rows, [dict(self.details[0], **{key:value}), *self.details[1:]])
