"""Validate the new archive using earlier captures, never a new benchmark."""

import json
import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class UtilityVerification(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.policy = v.archived_utility()
        cls.source = [r for r in v.read("semantic") if r["model"] == "semantic"]
        cls.past = [v.parse(r, "semantic") for r in cls.source]

    def sample(self, index, cue=None):
        original = self.source[index]
        r = self.past[index]
        route = self.policy.route(r)
        self.assertEqual(route["reviewed"], r["reviewed"])
        chosen, why, status, action, label = self.policy.decision(
            {**r, **route, "predicted": r["pre_retry"]}, cue
        )
        return dict(
            original,
            **{k: str(x) for k, x in route.items()},
            model="utility",
            retry_evidence=cue or "",
            retry_reason=why,
            retry_action=action or "",
            retry_label=label or "",
            retry_status=status,
            retry_ms="0" if status == "skip" else "10",
            predicted=chosen,
            correct=str(int(chosen == r["label"])),
        )

    def test_labels_and_timings_do_not_affect_route(self):
        self.assertEqual(v.UTILITY_FIELDS, list(self.policy.FIELDS))
        found = set()
        for r in self.past:
            route = self.policy.route(r)
            self.assertEqual(
                route,
                self.policy.route(
                    dict(
                        r,
                        label="목록",
                        reviewed=False,
                        reviewer="편집",
                        review_ms=2.0,
                        wait_ms=0,
                        predicted="편집",
                    )
                ),
            )
            found.add(route["route_kind"])
        self.assertTrue({"keep", "save", "protect", "pass"} <= found)

    def test_signed_gain_and_replay_reject_tampering(self):
        raw = self.sample(21)
        self.assertLess(v.parse(raw, "utility")["expected_gain"], 0)
        for key, bad in (
            ("expected_gain", "0"),
            ("expected_gain", "nan"),
            ("route_kind", "keep"),
            ("expected_seconds", "111.5"),
            ("error_risk", "1.0"),
            ("retry_evidence", "query"),
            ("retry_reason", "error_risk"),
            ("retry_evidence", "other"),
            ("retry_ms", "5"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.parse({**raw, key: bad}, "utility")
        base = {**self.source[0], **dict.fromkeys(v.UTILITY_FIELDS, "")}
        v.parse(base, "utility")
        with self.assertRaises(ValueError):
            v.parse(dict(base, error_risk="0"), "utility")

    def test_single_evidence_response(self):
        changed = self.sample(1, "options")
        checked = v.parse(changed, "utility")
        self.assertEqual(
            (checked["retry_status"], checked["retry_label"]), ("changed", "설정")
        )
        for key, bad in (
            ("retry_action", "enter_query"),
            ("retry_label", "목록"),
            ("retry_evidence", "query"),
            ("retry_ms", "0"),
            ("retry_status", "failed"),
            ("retry_ms", "70000"),
        ):
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.parse({**changed, key: bad}, "utility")
        self.assertEqual(v.parse(self.sample(1), "utility")["retry_status"], "failed")
        self.assertEqual(
            v.parse(self.sample(1, "uncertain"), "utility")["retry_action"], "other"
        )

    def test_control_replay_uses_same_inputs(self):
        records = json.loads((v.ROOT / "semantic_control.json").read_text())
        for item in records:
            for key, value in tuple(item.items()):
                if "semantic" in key:
                    item[key.replace("semantic", "utility")] = value
        stats = v.utility_control(
            {"semantic": self.past, "utility": self.past}, records
        )
        self.assertEqual(stats["semantic_panel_iou50"], stats["utility_panel_iou50"])
        self.assertEqual(stats["same_semantic_fp"], stats["same_utility_fp"])
