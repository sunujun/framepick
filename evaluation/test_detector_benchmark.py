"""Independent checks for learned region proposals, using anonymous synthetic rows."""

import csv
import io
import unittest
from unittest.mock import patch

if __package__:
    from . import verify_benchmarks as v
    from .test_pixel_benchmark import record as pixel
else:
    import verify_benchmarks as v
    from test_pixel_benchmark import record as pixel


def record(model="detector", *, opened=True, index=2, **changes):
    row = pixel(opened=opened, index=index)
    row.update(dict.fromkeys(v.REGION_FIELDS, ""))
    if model == "detector":
        row.update(region_kind="search" if opened else "none",
                   region_box="[0.125, 0, 0.75, 0.3]" if opened else "",
                   region_used=str(opened), region_score="0.87" if opened else "0", region_ms="4.5")
        if opened:
            row.update(search_signal="drawer", pixel_cue="none", pixel_icon="False")
    return {**row, "model": model, **changes}


def banner(**changes):
    return record(opened=False, region_kind="banner", region_box="[0, 0.8, 1, 0.2]",
                  region_score="0.75", region_used="True",
                  visual_layer="banner", is_banner="True", **changes)


def paired_fixture():
    raw = []
    for model in ("pixel", "detector"):
        raw.extend(record(model, opened=False, index=i) for i in range(1, 50))
        if model == "detector":
            raw[-2] = banner(index=48)
            raw[-1].update(region_kind="search", region_box="[0, 0, 1, 0.1]", region_score="0.75")
        raw.append(record(model))
    return raw


class DetectorPolicy(unittest.TestCase):
    def test_search_can_be_recovered_without_ocr_or_pixel_cue(self):
        for cue in ("drawer", "dismiss", "suggestions"):
            row = v.parse(record(search_signal=cue), "detector")
            self.assertEqual(row["region_box"], [0.125, 0, 0.75, 0.3])
            self.assertEqual(row["search_task"], "query")
        for edit in ({"region_used": "False"}, {"region_kind": "banner"},
                     {"search_state": "inline", "search_signal": "field"},
                     {"search_task": "results"}, {"review_view": "compact"}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.parse(record(**edit), "detector")
        # An ignored prediction cannot explain an opening. The original
        # pixel and OCR pathways can still establish one independently.
        v.parse(record(region_used="False", pixel_cue="close", pixel_icon="True"), "detector")
        v.parse(record(region_used="False", banner_signal="none"), "detector")
        with self.assertRaises(ValueError):
            v.parse(record("pixel", pixel_cue="none"), "detector")

    def test_adopted_banner_changes_view_only_when_reviewed(self):
        direct = v.parse(banner(), "detector")
        self.assertFalse(direct["reviewed"])
        self.assertIsNone(direct["review_view"])
        with self.assertRaises(ValueError):
            v.parse(banner(review_view="focus", review_edge="768"), "detector")
        raw = banner(banner_signal="unavailable", search_signal="unavailable",
                     confidence="0.8", reviewed="True", reviewer="상세", layer8="page",
                     overlay8="none", page8="one_item", review_view="focus", review_edge="768",
                     review_batch_end="2", review_ms="2000", ms="3200")
        v.parse(raw, "detector")
        for row in (raw, record()):
            for view, edge in (("trim", "576"), ("compact", "576"), ("focus", "576")):
                with self.subTest(view=view, edge=edge), self.assertRaises(ValueError):
                    v.parse(dict(row, review_view=view, review_edge=edge), "detector")
        ignored = dict(raw, region_used="False")
        with self.assertRaises(ValueError):
            v.parse(ignored, "detector")
        v.parse(dict(ignored, review_view="trim", review_edge="576"), "detector")
        v.parse(dict(ignored, review_view="compact", review_edge="576", banner_signal="notice",
                     banner_position="corner", search_signal="none"), "detector")
        with self.assertRaises(ValueError):
            v.parse(dict(banner(), visual_layer="unknown"), "detector")

    def test_invalid_box_score_and_timing(self):
        for box in ("", "null", "invalid", "{}", "[0,0,1]", "[0,0,0,1]",
                    "[0.75,0,0.4,0.1]", "[0,0.5,0.1,0.6]", "[true,0,0.1,1]",
                    "[-0.2,0,1,1]", "[0,0,NaN,1]", "[0,0,1,1e1000]"):
            with self.subTest(box=box), self.assertRaises(ValueError):
                v.parse(record(region_box=box), "detector")
        for edit in ({"region_kind": "drawer"}, {"region_score": "1.001"},
                     {"region_score": "-1"}, {"region_score": "0.719"}, {"region_ms": "NaN"}, {"region_ms": "297.53"},
                     {"region_used": "1"}, {"region_ms": "-1"}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                v.parse(record(**edit), "detector")
        for edit in ({"region_used": "True"}, {"region_score": "0.01"},
                     {"region_box": "[0,0,1,1]"}):
            with self.assertRaises(ValueError):
                v.parse(record(opened=False, **edit), "detector")
        valid = v.parse(record(region_ms="297.52", region_score="1"), "detector")
        self.assertEqual(v.scan_outside_first(valid), 100)

    def test_paired_csv_order_and_separate_totals(self):
        raw = paired_fixture()
        header = v.BASE + v.EXTRA["pixel"] + [
            "region_kind", "region_box", "region_score", "region_ms", "region_used"]
        file = io.StringIO()
        writer = csv.DictWriter(file, fieldnames=header)
        writer.writeheader()
        writer.writerows(raw)
        file.seek(0)
        with patch.object(v.Path, "open", return_value=file):
            rows = v.read("detector")
        paired = v.paired("detector", rows)
        self.assertEqual(tuple(paired), ("pixel", "detector"))
        base, candidate = map(v.summarize, paired.values())
        self.assertNotIn("region_total_ms", base)
        self.assertEqual(base["pixel_active_count"], 1)
        self.assertEqual(candidate["pixel_active_count"], 0)
        self.assertEqual(candidate["region_search_count"], 2)
        self.assertEqual(candidate["region_banner_count"], 1)
        self.assertEqual(candidate["region_used_count"], 2)
        self.assertEqual(candidate["region_focus_count"], 1)
        self.assertEqual(candidate["region_total_ms"], 225)
        self.assertEqual(candidate["pixel_total_ms"], 125)
        self.assertEqual(candidate["joint_combined_correct"], 1)
        for invalid in (rows[:-1], rows[50:] + rows[:50],
                        [dict(rows[0], region_score="0"), *rows[1:]],
                        [*rows[:-1], dict(rows[-1], search_reference="absent")]):
            with self.assertRaises(ValueError):
                v.paired("detector", invalid)


class RecordedComparison(unittest.TestCase):
    def test_frozen_scores_and_location_evidence(self):
        groups = v.paired("detector", v.read("detector"))
        before, after = (v.summarize(r) for r in groups.values())
        for metric, expected in {
            "correct": (28, 29), "reviewed": (40, 40),
            "search_true_positive": (11, 14), "search_false_positive": (1, 2),
            "joint_combined_correct": (7, 10), "banner_true_positive": (12, 11),
            "banner_count": (15, 15), "focus_views": (14, 26),
        }.items():
            self.assertEqual((before[metric], after[metric]), expected)
        self.assertEqual(after["region_used_count"], 23)
        self.assertEqual(after["region_focus_count"], 19)
        control = v.detector_control(groups)
        self.assertEqual((control["pixel_center"], control["detector_center"]), (11, 14))
        self.assertEqual((control["pixel_iou50"], control["detector_iou50"]), (7, 7))
        self.assertEqual((control["search_iou50_count"], control["banner_iou50_count"]), (8, 4))
        self.assertEqual((control["same_pixel_tp"], control["same_detector_tp"]), (11, 14))
        self.assertEqual((control["off_pixel_tp"], control["off_detector_tp"]), (9, 13))
        self.assertEqual(control["excluded_count"], 1)

    def test_tampered_crop_does_not_pass(self):
        import json

        groups = v.paired("detector", v.read("detector"))
        rows = json.loads((v.ROOT / "detector_control.json").read_text())
        item = next(r for r in rows if r.get("detector_crop"))
        for change in ({"detector_crop": None}, {"center": [-1, 2]}, {"target": None}):
            with self.assertRaises(ValueError):
                v.detector_control(groups, [{**r, **change} if r is item else r for r in rows])
