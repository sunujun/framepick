import json
import unittest

try:
    from . import verify_purpose as audit
except ImportError:
    import verify_purpose as audit


class PurposeAuditTests(unittest.TestCase):
    def setUp(self):
        self.rows = audit.bench.read(audit.ARCHIVE)
        self.detail = json.loads(audit.DECISIONS.read_text(encoding="utf-8"))

    def test_matched_screen_populations(self):
        metrics = audit.summarize(self.rows,self.detail)
        self.assertEqual(sum(len(d["targets"]) for d in self.detail), 33)
        for key in audit.MODES:
            arm = metrics[key]
            for k,n in dict(search_reference_n=20,modal_reference_n=30,
                            banner_reference_n=17,dialog_reference=10,
                            dialog_settings=8,dialog_other=2).items():
                self.assertEqual(arm[k],n)
            self.assertLessEqual(arm["localized_n"],arm["banner_true_positive"])
            self.assertLessEqual(arm["open_errors_reviewed"],arm["open_errors"])
            self.assertEqual(arm["dialog_correct"],arm["dialog_settings_hits"]+arm["dialog_other_hits"])
        current=metrics["purpose"]
        paired=metrics["paired"]
        self.assertEqual(paired["delta_correct"],paired["better"]-paired["worse"])
        self.assertLessEqual(current["action_changes"],current["action_evaluated"])
        self.assertLessEqual(current["promotions_on_active"],current["state_promotions"])
        self.assertEqual(current["state_promotions"],sum(d["route"]["promoted"] for d in self.detail))
        self.assertLessEqual(current["promotion_fixes"]+current["promotion_losses"],current["state_promotions"])

    def test_published_results_and_review_population(self):
        result = audit.summarize(self.rows, self.detail)
        for name, n, states in (("layers", 37, 47), ("purpose", 38, 48)):
            with self.subTest(model=name):
                values = result[name]
                for key, expected in dict(
                    correct=48, reviewed=n, layer_correct=states, open_errors_reviewed=21,
                    open_errors=21, dialog_correct=9, dialog_settings_hits=7, localized_n=11,
                    search_true_positive=20, search_false_positive=1, banner_true_positive=17,
                    banner_false_positive=1,
                ).items():
                    self.assertEqual(values[key], expected, key)
        new = result["purpose"]
        self.assertEqual(new["action_evaluated"], 9)
        self.assertEqual(new["action_changes"], 0)
        self.assertEqual(new["state_promotions"], 1)
        self.assertEqual(new["promotions_on_active"], 0)
        self.assertEqual(result["paired"]["better"], 0)
        self.assertEqual(result["paired"]["worse"], 0)

    def test_invalid_route_and_phase_are_rejected(self):
        first = self.detail[0]
        for key,changes in [("route",{"modal":float("nan")}),("route",{"search":1.,"modal":.5}),
                            ("route",{"promoted":True,"before":"protect"}),
                            ("action",{"applied":True,"after":"목록","before":"설정"}),
                            ("action",{"score":2.})]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                broken = {**first,key:{**first[key],**changes}}
                audit.recompute(self.rows,[broken,*self.detail[1:]])
