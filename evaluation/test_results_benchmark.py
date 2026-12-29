"""Audit the held-out paired data without loading the application or a model."""
import json
import unittest
from copy import deepcopy

try:
    from . import verify_results as audit
except ImportError:
    import verify_results as audit


class ResultsComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=audit.bench.read(audit.ARCHIVE)
        cls.details=json.loads(audit.DECISIONS.read_bytes())

    def test_totals(self):
        scores=audit.summarize(self.rows,self.details)
        result=scores["results"]
        self.assertEqual(result["intent_n"],20)
        self.assertEqual(result["intent_results_n"],6)
        self.assertEqual(result["intent_none_n"],4)
        self.assertEqual(result["intent_empty_n"],5)
        self.assertEqual(result["intent_popular_n"],5)
        items=[s["revision"] for s in self.details]
        self.assertEqual(result["list_changed_count"],result["list_fixed_count"]+result["list_lost_count"])
        self.assertEqual(result["intent_hits"],sum(
            d["intent"]!="inactive" and d["intent"]==d["revision"]["result_kind"] for d in self.details))
        self.assertFalse(any({"list_features","before_list_detail"} & set(t) for t in items))
        for k in audit.MODES:
            rows=[r for r in self.rows if r["model"]==k]
            self.assertEqual(scores[k]["transition_fixes"],sum(
                r["before_transition"]!=r["label"]==r["predicted"] for r in rows))
            self.assertEqual(scores[k]["transition_losses"],sum(
                r["before_transition"]==r["label"]!=r["predicted"] for r in rows))

    def test_reject_inconsistent_kind_and_scores(self):
        for field,invalid in (("kind_scores",{}),("list_error_score",1.2),
                              ("result_kind","inactive"),("before_list","unknown")):
            details=deepcopy(self.details)
            t=next(d["revision"] for d in details if d["revision"]["kind_scores"])
            t[field]=invalid
            with self.subTest(field=field),self.assertRaises(ValueError):
                audit.recompute(self.rows,details)

    def test_reject_corrupt_label_and_decision(self):
        for flip in ("intent","correction"):
            details=deepcopy(self.details)
            if flip=="intent":
                next(d for d in details if d["intent"]=="none")["intent"]="results"
            else:
                t=details[0]["revision"]
                t["list_changed"]=not t["list_changed"]
            with self.subTest(flip=flip),self.assertRaises(ValueError):
                audit.recompute(self.rows,details)
