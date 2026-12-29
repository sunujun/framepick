import copy
import json
import unittest

try:
    from . import verify_structure as audit
except ImportError:
    import verify_structure as audit


class StructureAuditTests(unittest.TestCase):
    def setUp(self):
        self.rows = audit.bench.read(audit.ARCHIVE)
        self.details = json.loads(audit.DECISIONS.read_text(encoding="utf8"))

    def test_denominators_and_replay(self):
        totals = audit.summarize(self.rows, self.details)
        for name in audit.MODES:
            arm = totals[name]
            for k, v in dict(search_reference_n=18, dialog_reference=12, dialog_settings=10,
                             dialog_other=2, banner_reference_n=15, plain_lists=6).items():
                self.assertEqual(arm[k], v, k)
            self.assertLessEqual(arm["dialog_localized"], arm["dialog_detected"])
            self.assertEqual(arm["raw_dialog_hits"], arm["dialog_localized"] + arm["discarded_dialog_hits"])
            self.assertLessEqual(arm["localized_n"], arm["banner_true_positive"])
        new = totals["structure"]
        self.assertEqual(new["structure_promotions"], sum(t["structure_pass"]["promoted"] for t in self.details))
        self.assertEqual(new["verdict_changes"], sum(t["verdict"]["applied"] for t in self.details))
        self.assertLessEqual(new["verdict_fixes"]+new["verdict_losses"], new["verdict_changes"])
        self.assertEqual(totals["paired"]["delta_correct"], totals["paired"]["better"]-totals["paired"]["worse"])

    def test_timed_results_kept_separate_from_candidates(self):
        report = audit.summarize(self.rows, self.details)
        for arm, expected in (("purpose", (40, 37, 5)), ("structure", (41, 38, 8))):
            data = report[arm]
            self.assertEqual((data["correct"], data["reviewed"], data["raw_dialog_hits"]), expected)
            self.assertEqual((data["dialog_localized"], data["dialog_correct"]), (5, 9))
            self.assertEqual((data["search_true_positive"], data["search_false_positive"]), (18, 4))
            self.assertEqual((data["banner_true_positive"], data["banner_false_positive"]), (10, 4))
        self.assertEqual(report["structure"]["recovered_localized"], 3)
        self.assertEqual(report["structure"]["repeat_promotions"], 1)
        self.assertEqual(report["structure"]["verdict_evaluated"], 18)
        self.assertEqual(report["structure"]["verdict_changes"], 0)
        self.assertEqual((report["paired"]["better"], report["paired"]["worse"]), (1, 0))

    def test_tampering_is_detected(self):
        for key, change in [
            ("structure_pass", dict(repeat=float("nan"))),
            ("structure_pass", dict(quality=.5, panel=None)),
            ("structure_pass", dict(reason="invented")),
            ("structure", dict(dialog_iou=2.)),
            ("purpose", dict(raw_iou=-1.)),
            ("verdict", dict(score=.5, candidate=None)),
            ("verdict", dict(before="made up")),
        ]:
            with self.subTest(key=key, change=change):
                bad=copy.deepcopy(self.details)
                bad[0][key].update(change)
                with self.assertRaises(ValueError):
                    audit.summarize(self.rows, bad)
        bad=copy.deepcopy(self.rows)
        bad[-1]["prior_verdict"]="made up"
        with self.assertRaises(ValueError):
            audit.summarize(bad,self.details)

    def test_boxes_include_skipped_dialogs(self):
        bad=copy.deepcopy(self.details)
        next(d for d in bad if d["dialogs"])["dialogs"]=[]
        with self.assertRaises(ValueError):
            audit.recompute(self.rows, bad)
