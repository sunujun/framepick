"""Replay selective inputs on synthetic and anonymous pairs, without model or screenshot access."""

import csv
import io
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import verify_benchmarks as v
    from .test_detector_benchmark import banner, record as detector
else:
    import verify_benchmarks as v
    from test_detector_benchmark import banner, record as detector


def record(model="spatial", *, opened=True, index=2, **changes):
    raw = detector(opened=opened, index=index)
    raw.update(dict.fromkeys(v.SPATIAL_FIELDS, ""))
    if model == "spatial":
        raw.update(field_score="0.8" if opened else "0", relation_score="0",
                   field_box="[0.2, 0.05, 0.6, 0.04]" if opened else "",
                   focus_reason="detail" if opened else "skip")
    return {**raw, "model": model, **changes}


def result(**changes):
    return {**record(), "result_box": "[0.15, 0.1, 0.65, 0.11]", "relation_score": "0.9",
            "task_signal": "items", "search_task": "results", "foreground": "목록",
            "predicted": "목록", "correct": "0", **changes}


def paired_fixture():
    rows = []
    for model in ("detector", "spatial"):
        rows.extend(record(model, opened=False, index=i) for i in range(1, 50))
        rows.append(record(model) if model == "detector" else result(region_score="0.3"))
    return rows


class SpatialPolicy(unittest.TestCase):
    def test_paired_header_and_independent_totals(self):
        raw = paired_fixture()
        header = v.BASE + v.EXTRA["detector"] + [
            "field_box", "result_box", "field_score", "relation_score", "focus_reason"]
        file = io.StringIO()
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        writer.writerows(raw)
        file.seek(0)
        with patch.object(v.Path, "open", return_value=file):
            groups = v.paired("spatial", v.read("spatial"))
        self.assertEqual(tuple(groups), ("detector", "spatial"))
        baseline, candidate = map(v.summarize, groups.values())
        self.assertNotIn("detail_count", baseline)
        for key in ("field_count", "result_count", "detail_count", "region_used_count"):
            self.assertEqual(candidate[key], 1, key)
        self.assertEqual(candidate["context_count"], 0)
        self.assertEqual(candidate["joint_combined_correct"], 0)
        for invalid in (raw[:-1], raw[50:] + raw[:50],
                        [dict(raw[0], field_score="0"), *raw[1:]],
                        [*raw[:-1], dict(raw[-1], search_reference="inline")]):
            with self.assertRaises(ValueError):
                v.paired("spatial", invalid)

    def test_context_and_detail_do_not_depend_on_candidate_adoption(self):
        for adoption in ("True", "False"):
            raw = record(region_used=adoption, banner_signal="none")
            zoom = v.parse(raw, "spatial")
            context = v.parse(dict(raw, focus_reason="context", review_view="compact",
                                   review_edge="512"), "spatial")
            stats = v.summarize([zoom, context], pooled=True)
            self.assertEqual((stats["detail_count"], stats["context_count"]), (1, 1))
            self.assertEqual(stats["region_used_count"], 2 if adoption == "True" else 0)
        for edit in ({"review_edge": "576"}, {"focus_reason": "skip"}, {"focus_reason": "unknown"},
                     {"review_view": "compact"}, {"focus_reason": "context"},
                     {"focus_reason": "context", "review_view": "compact", "review_edge": "577"}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.parse(record(**edit), "spatial")

    def test_banner_keeps_context_and_skips_without_review(self):
        direct = {**record(opened=False), **banner(), "model": "spatial", "region_score": "0.2"}
        v.parse(direct, "spatial")
        with self.assertRaises(ValueError):
            v.parse(dict(direct, focus_reason="context"), "spatial")
        reviewed = dict(direct, confidence="0.8", reviewed="True", reviewer="상세",
                        layer8="page", overlay8="none", page8="one_item", review_view="compact",
                        review_edge="576", focus_reason="context", review_batch_end="2",
                        review_ms="2000", ms="3200")
        v.parse(reviewed, "spatial")
        with self.assertRaises(ValueError):
            v.parse(dict(reviewed, review_view="trim"), "spatial")

    def test_thresholds_stay_strict_in_baseline_and_geometry_requires_evidence(self):
        v.parse(record(region_score="0.01"), "spatial")
        with self.assertRaises(ValueError):
            v.parse(record("detector", region_score="0.01"), "spatial")
        for changes in ({"field_score": "1.1"}, {"relation_score": "-1"},
                        {"field_box": "[0,0,0,0]"}, {"field_box": ""},
                        {"result_box": "[0.8,0,0.4,1]"}, {"region_score": "0"},
                        {"task_signal": "terms"}, {"search_task": "query"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(result(**changes), "spatial")
        with self.assertRaises(ValueError):
            v.parse(record(opened=False, field_box="[0,0,1,1]"), "spatial")


class SpatialArchiveTests(unittest.TestCase):
    def setUp(self):
        self.groups = v.paired("spatial", v.read("spatial"))

    def test_measured_totals_and_independent_location_checks(self):
        a, b = map(v.summarize, self.groups.values())
        for key, pair in {
            "correct": (31, 31), "search_true_positive": (14, 15),
            "banner_true_positive": (12, 12), "reviewed": (31, 31),
            "focus_views": (23, 8),
        }.items():
            self.assertEqual((a[key], b[key]), pair, key)
        self.assertEqual((round(a["macro_f1"], 2), round(b["macro_f1"], 2)), (56.77, 47.49))
        control = v.spatial_control(self.groups)
        for key, expected in {
            "search_reference": 20, "result_reference": 8,
            "detector_panel_iou50": 12, "spatial_panel_iou50": 13,
            "detector_banner_iou50": 7, "spatial_banner_iou50": 10,
            "field_center": 13, "result_center": 2, "result_iou50": 0,
            "same_detector_tp": 14, "same_spatial_tp": 15,
            "off_detector_tp": 12, "off_spatial_tp": 13,
        }.items():
            self.assertEqual(control[key], expected, key)

    def test_reject_invalid_result_reference(self):
        records = json.loads((v.ROOT / "spatial_control.json").read_text())
        item = next(r for r in records if r["result"])
        for invalid in (None, [0.9, 0.2, 0.3, 0.3], [0, 0, 0, 0]):
            item["result"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                v.spatial_control(self.groups, records)
