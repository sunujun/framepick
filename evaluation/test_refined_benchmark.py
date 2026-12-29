"""Check spatial and refined votes, tracking correction separately from routing."""

import json
import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class RefinedArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.groups = v.paired("refined", v.read("refined"))
        cls.rows = cls.groups["refined"]
        cls.controls = json.loads((v.ROOT / "refined_control.json").read_text())

    def test_coordinates_consistent_with_locked_reference(self):
        stats = v.refined_control(self.groups)
        self.assertEqual((stats["search_reference"], stats["banner_reference"],
                          stats["field_reference"], stats["result_reference"]), (20, 16, 20, 8))
        records = [dict(item) for item in self.controls]
        item = next(r for r in records if r["pre_field"] is not None)
        for bad in (None, [0.5, 0.5, 1, 1], [0, 0, 0, 0]):
            item["pre_field"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                v.refined_control(self.groups, records)

    def test_raw_evidence_replays_without_reference_labels(self):
        selector = v.archived_ranker()
        for r in self.rows:
            before = dict(r, predicted=r["pre_conflict"])
            no_truth = {k: x for k, x in before.items() if not k.endswith("_reference") and k != "label"}
            self.assertEqual(selector.choose(no_truth),
                             (r["predicted"], r["conflict_choice"], r["conflict_score"]))

    def test_reject_changed_score_or_anchor(self):
        scored = next(r for r in self.rows if r["conflict_score"] is not None)
        for edit in ({"conflict_score": None}, {"conflict_choice": "skip"},
                     {"box_adjusted": not scored["box_adjusted"]}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.check_refined({**scored, **edit}, dict(scored, predicted=scored["pre_conflict"]))

    def test_pre_to_post_accounting(self):
        original, refined = (v.summarize(rows) for rows in self.groups.values())
        self.assertEqual((original["correct"], original["reviewed"]), (38, 38))
        before = sum(r["pre_conflict"] == r["label"] for r in self.rows)
        self.assertEqual(refined["correct"] - before, refined["conflict_fixed"] - refined["conflict_lost"])
        self.assertLessEqual(refined["conflict_fixed"] + refined["conflict_lost"],
                             refined["conflict_changed"])
        self.assertLessEqual(refined["conflict_changed"], refined["conflict_count"])
        self.assertLessEqual(refined["conflict_count"], refined["reviewed"])
