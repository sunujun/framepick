"""Exercise offline semantic adjudication using older, already archived observations."""

import json
import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class SemanticArchiveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = [r for r in v.read("refined") if r["model"] == "refined"]

    def pair(self):
        # Both branches replay the same old observations. Only the retry responses
        # are synthetic. These rows never enter the published measurements.
        base = [{**r, **dict.fromkeys(v.SEMANTIC_FIELDS, "")} for r in self.old]
        trial = []
        for raw in self.old:
            r = v.parse(raw, "refined")
            gap = v.archived_gap()
            reason = gap.reason(r, "query", 0.89)
            risk = gap.risk(r)
            due = reason != "none"
            trial.append(dict(raw, model="semantic", element_role="query", element_score="0.89",
                              element_ms="0.1", gap_score="" if risk is None else str(risk),
                              pre_retry=r["predicted"], retry_reason=reason, retry_action="",
                              retry_label="", retry_status="failed" if due else "skip",
                              retry_ms="1.25" if due else "0"))
        # One correction, one regression after a conflict correction, and
        # disagreeing action/category votes that must keep the previous result.
        trial[18].update(retry_action="browse", retry_label="목록", retry_status="changed",
                         predicted="목록", correct="1")
        trial[25].update(retry_action="enter_query", retry_label="기타", retry_status="changed",
                         predicted="기타", correct="0")
        trial[10].update(retry_action="read_one", retry_label="목록", retry_status="kept")
        return base, trial

    def test_separate_conflicts_retries_and_nested_cost(self):
        base, trial = self.pair()
        groups = v.paired("semantic", base + trial)
        a, b = (v.summarize(rows) for rows in groups.values())
        for k in ("conflict_count", "conflict_changed", "conflict_fixed", "conflict_lost",
                  "mean_ms", "wait_mean_ms", "batch_wall_ms"):
            self.assertEqual(a[k], b[k], k)
        self.assertNotIn("retry_count", a)
        self.assertEqual((b["retry_changed"], b["retry_fixed"], b["retry_lost"]), (2, 1, 1))
        self.assertEqual(b["retry_count"], b["retry_failed"] + 3)
        self.assertEqual(b["retry_total_ms"], b["retry_count"] * 1.25)
        self.assertEqual(b["element_total_ms"], 5.0)

    def test_reject_bad_trigger_response_elapsed_or_intermediate_label(self):
        base, trial = self.pair()
        for original, edits in [
            (base[0], {"retry_status": "skip"}),
            (trial[0], {"element_role": "wrong"}),
            (trial[0], {"element_score": "1.01"}),
            (trial[0], {"element_ms": trial[0]["scan_ms"]}),
            (trial[0], {"gap_score": ""}),
            (trial[0], {"retry_ms": "1"}),
            (trial[3], {"gap_score": "0.01"}),
            (trial[1], {"retry_ms": "0"}),
            (trial[1], {"retry_ms": "1000000"}),
            (trial[1], {"retry_reason": "none", "retry_status": "skip", "retry_ms": "0"}),
            (trial[10], {"retry_action": ""}),
            (trial[10], {"retry_action": "unknown"}),
            (trial[10], {"retry_action": "browse"}),
            (trial[18], {"retry_action": "read_one", "retry_label": "상세",
                         "predicted": "상세", "correct": "0"}),
            (trial[25], {"pre_retry": "기타"}),
            (trial[25], {"retry_status": "kept"}),
            (trial[25], {"retry_action": "other"}),
            (trial[25], {"retry_reason": "low_support"}),
        ]:
            with self.subTest(edits=edits), self.assertRaises(ValueError):
                v.parse({**original, **edits}, "semantic")

    def test_control_uses_semantic_anchor_and_both_panel_sets(self):
        base, trial = self.pair()
        groups = v.paired("semantic", base + trial)
        records = json.loads((v.ROOT / "refined_control.json").read_text())
        for item in records:
            for k, x in list(item.items()):
                if "spatial" in k:
                    del item[k]
                elif "refined" in k:
                    item[k.replace("refined", "semantic")] = x
        stats = v.semantic_control(groups, records)
        self.assertEqual(stats["refined_panel_iou50"], stats["semantic_panel_iou50"])
        self.assertEqual(stats["off_refined_tp"], stats["off_semantic_tp"])
        hit = next(i for i in records if i["semantic_panel"])
        hit["semantic_panel"] = None
        with self.assertRaises(ValueError):
            v.semantic_control(groups, records)
