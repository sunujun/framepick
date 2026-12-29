import copy
import json
import unittest
try:
    from . import verify_joint as joint
except ImportError:
    import verify_joint as joint


class JointComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = joint.bench.read(joint.ARCHIVE)
        cls.cases = json.loads(joint.DECISIONS.read_text())

    def test_paired_arithmetic(self):
        results = joint.summarize(self.rows, self.cases)
        old, new = results["structure"], results["joint"]
        self.assertEqual(new["correct"] - old["correct"], results["paired"]["better"] - results["paired"]["worse"])
        self.assertEqual(new["initial_correct"] + new["joint_fixes"] - new["joint_losses"], new["correct"])
        self.assertEqual(new["coexist_n"],11)
        self.assertEqual(new["search_reference_n"],20)
        self.assertEqual(new["banner_reference_n"],16)
        self.assertEqual(new["dialog_n"],6)
        self.assertLessEqual(new["dialog_localized"],new["raw_dialog_hits"])

    def test_bad_transition_or_unpaired_truth(self):
        for key in ("vote_changed", "joint_state_changed", "relation_changed"):
            damaged = copy.deepcopy(self.cases)
            trace = damaged[0]["transition"]
            trace[key] = not trace[key]
            with self.assertRaises(ValueError):
                joint.recompute(self.rows,damaged)
        damaged = copy.deepcopy(self.rows)
        damaged[51]["label"] = "wrong"
        with self.assertRaises(ValueError):
            joint.recompute(damaged,self.cases)

    def test_reject_invalid_crop_or_score(self):
        damaged = copy.deepcopy(self.cases)
        damaged[0]["transition"]["joint_search"] = 1.1
        with self.assertRaises(ValueError):
            joint.recompute(self.rows,damaged)
        damaged = copy.deepcopy(self.cases)
        damaged[0]["joint"]["dialog_iou"] = .95
        with self.assertRaises(ValueError):
            joint.recompute(self.rows,damaged)
