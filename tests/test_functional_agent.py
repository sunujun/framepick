"""Contracts between Qwen's proposed plan and the browser executor."""
import unittest
from functional import validate, request, decode, test_bytes as render_test


def item(i,name,kind="click"):
    return dict(i=i,kind=kind,name=name,id="field"+str(i),context="",options=[])


class ContractTests(unittest.TestCase):
    controls = [item(1,"Search","edit"),item(2,"Dogs"),item(3,"Cats")]

    def plan(self,steps,checks,goal="Click Cats. Exactly two cards should be visible."):
        return validate(dict(do=steps,expect=checks),goal,self.controls)

    def test_disagreement(self):
        r=self.plan(["click|1|Cats"],["count|cards|2"])
        self.assertEqual(r["actions"][0]["i"],3)

    def test_reject_result_or_code(self):
        for checks in (["ok"],["eval|1+2"],["count|results|44"],["focus|Cats"],["text|Cats"]):
            with self.assertRaises(ValueError):self.plan(["click|3|Cats"],checks)

    def test_untrusted_input(self):
        with self.assertRaises(ValueError):
            self.plan(["fill|1|Search|not requested"],["count|cards|2"])

    def test_allowed_input(self):
        plan=self.plan(["fill|1|Search|lima","press|Tab"],["invalid|1"],
                       "Type lima in Search and press Tab. Search should be invalid.")
        self.assertEqual(plan["checks"][0]["target"],"Search")

    def test_only_explicit_total(self):
        plan=self.plan(["wait|2"],["count|cards|2","text|Beer","text|Milk"],
                       "Wait two seconds. Show cards for Beer and Milk.")
        self.assertEqual([x["kind"] for x in plan["checks"]],["text","text"])

    def test_no_model_source_or_raw_credentials(self):
        a=request("Click Dogs",[dict(item(4,"Dogs"),value='test secret')])
        self.assertNotIn('test secret',str(a))
        self.assertNotIn("defect",str(a["response_format"]))
        with self.assertRaises(ValueError):decode({"choices":[{"finish_reason":"length"}]})
        with self.assertRaises(ValueError):self.plan(["evaluate|0|window.myCode"],["text|Cats"])

    def test_replay_is_pure_data(self):
        raw=render_test(dict(goal="not_raw_code()",width=500,height=600),dict(plan=self.plan(["click|3|Cats"],["count|cards|2"])))
        self.assertNotIn(b"not_raw_code()",raw)
        self.assertIn(b"audit/functional.mjs",raw)
