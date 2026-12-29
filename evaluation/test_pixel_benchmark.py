"""Validate independent visual evidence without accessing source screenshots."""

import csv
import io
import json
import unittest
from unittest.mock import patch

if __package__:
    from . import verify_benchmarks as v
    from .test_surface_benchmark import record as surface_record
else:
    import verify_benchmarks as v
    from test_surface_benchmark import record as surface_record


def record(model="pixel", *, opened=True, index=2, **changes):
    row = surface_record(opened=opened, index=index)
    row.update(dict.fromkeys(v.PIXEL_FIELDS, ""))
    if model == "pixel":
        row.update(pixel_icon=str(opened), pixel_field="False",
                   pixel_cue="close" if opened else "none", pixel_ms="2.5")
        if opened:
            row.update(search_signal="dismiss", banner_signal="unavailable")
    return {**row, "model": model, **changes}


def paired_fixture():
    rows = []
    for model in ("surface", "pixel"):
        rows.extend(record(model, opened=False, index=i) for i in range(1, 50))
        rows[-1].update(search_reference="inline", search_state="inline", search_signal="field")
        if model == "pixel":
            rows[-1].update(pixel_icon="True", pixel_field="True")
        rows.append(record(model))
    return rows


class PixelPolicy(unittest.TestCase):
    def test_ocr_failure_only_permits_a_supported_visual_opening(self):
        for cue in ("close", "shade", "dialog", "drawer"):
            for icon, field in ((True, False), (False, True), (True, True)):
                for signal in ("dismiss", "suggestions", "drawer"):
                    raw = record(pixel_cue=cue, pixel_icon=str(icon), pixel_field=str(field),
                                 search_signal=signal)
                    row = v.parse(raw, "pixel")
                    self.assertEqual(row["search_state"], "active")
                    self.assertEqual(row["banner_signal"], "unavailable")
        for changes in ({"pixel_cue": "none"}, {"pixel_icon": "False"},
                        {"search_state": "unknown", "search_signal": "unavailable"},
                        {"search_state": "inline", "search_signal": "field"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(record(**changes), "pixel")
        with self.assertRaises(ValueError):
            v.parse(record("surface", banner_signal="unavailable"), "pixel")

    def test_field_and_icon_are_not_automatically_open_panels(self):
        inline = record(opened=False, search_state="inline", search_signal="field",
                        pixel_icon="True", pixel_field="True")
        unavailable = dict(inline, banner_signal="unavailable", search_signal="unavailable",
                           search_state="unknown")
        # OCR may also detect a panel that the independent visual pass did not confirm.
        observed = record(pixel_cue="none", pixel_icon="False", banner_signal="none")
        rows = [v.parse(r, "pixel") for r in (inline, unavailable, observed)]
        stats = v.summarize(rows, pooled=True)
        self.assertEqual(stats["pixel_active_count"], 0)
        self.assertEqual(stats["search_detected"], 1)
        self.assertEqual(stats["pixel_icon_count"], 2)
        self.assertEqual(stats["pixel_field_count"], 2)
        with self.assertRaises(ValueError):
            v.parse(dict(inline, pixel_cue="shade"), "pixel")

    def test_pixel_time_is_a_subset_of_the_scan(self):
        # The fixture has no padding in its service time. Accounting for either
        # the scan overlap or the visual work twice would reject this valid row.
        for duration in ("0", "0.1", "300"):
            row = v.parse(record(pixel_ms=duration), "pixel")
            self.assertEqual(v.scan_outside_first(row), 100)
        for duration in ("", "-1", "NaN", "inf", "301", "1e309"):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                v.parse(record(pixel_ms=duration), "pixel")
        for changes in ({"pixel_cue": "arbitrary text"}, {"pixel_icon": "1"},
                        {"pixel_field": ""}, {"pixel_icon": "true"}, {"ms": "3149"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(record(**changes), "pixel")

    def test_same_task_policy_and_joint_metric_after_a_failed_review(self):
        for signal in ("items", "unclear", "terms", "empty"):
            for model in ("surface", "pixel"):
                results = signal in ("items", "unclear")
                expected = "목록" if results else "기타"
                row = record(model, task_signal=signal, reviewer="목록", layer8="modal",
                             overlay8="peers", disputed="True", foreground=expected,
                             predicted=expected, correct=str(int(not results)),
                             search_task="results" if results else "query")
                self.assertEqual(v.parse(row, "pixel")["predicted"], expected)
                with self.assertRaises(ValueError):
                    v.parse(dict(row, search_task="query" if results else "results"), "pixel")
        failed = record(first="기타", reviewer="", page8="", layer8="", overlay8="",
                        search_task="unknown", modal_active="False", foreground="", background="")
        stats = v.summarize([v.parse(failed, "pixel")], pooled=True)
        self.assertEqual(stats["correct"], 1)
        self.assertEqual(stats["search_unresolved_count"], 1)
        self.assertEqual(stats["joint_combined_correct"], 0)

    def test_schema_order_and_alignment(self):
        raw = paired_fixture()
        header = v.BASE + v.EXTRA["surface"] + ["pixel_icon", "pixel_field", "pixel_cue", "pixel_ms"]
        self.assertEqual(header, v.BASE + v.EXTRA["pixel"])
        stream = io.StringIO()
        writer = csv.DictWriter(stream, fieldnames=header)
        writer.writeheader()
        writer.writerows(raw)
        stream.seek(0)
        with patch.object(v.Path, "open", return_value=stream):
            rows = v.read("pixel")
        baseline, candidate = map(v.summarize, v.paired("pixel", rows).values())
        self.assertNotIn("pixel_total_ms", baseline)
        self.assertEqual(candidate["pixel_total_ms"], 125)
        self.assertEqual(candidate["pixel_active_count"], 1)
        self.assertEqual(candidate["pixel_icon_count"], 2)
        self.assertEqual(candidate["pixel_field_count"], 1)
        for invalid in (
            rows[50:] + rows[:50], rows[:-1], rows + rows[-1:],
            [{**rows[0], "pixel_ms": "0"}, *rows[1:]],
            [*rows[:-1], {**rows[-1], "search_reference": "absent"}],
        ):
            with self.assertRaises(ValueError):
                v.paired("pixel", invalid)


class PixelArchive(unittest.TestCase):
    def test_fresh_short_panel_comparison(self):
        groups = v.paired("pixel_check", v.read("pixel_check"))
        controls = v.pixel_control("pixel_check", groups)
        self.assertEqual(tuple(groups), ("surface", "pixel"))
        counts = ("correct", "reviewed", "search_true_positive", "search_false_positive",
                  "joint_combined_correct", "banner_true_positive")
        expected = {"surface": (23, 31, 7, 1, 6, 9), "pixel": (28, 35, 12, 1, 11, 10)}
        timing = ("mean_ms", "wait_mean_ms", "batch_wall_ms", "peak_mib", "peak_rss_mib")
        costs = {"surface": (5037.09, 7183.81, 255616.75, 1949.43, 6705.67),
                 "pixel": (5356.00, 7297.27, 271379.75, 1950.47, 6758.03)}
        for name, rows in groups.items():
            stats = v.summarize(rows)
            self.assertEqual(tuple(stats[k] for k in counts), expected[name])
            self.assertEqual(tuple(round(stats[k], 2) for k in timing), costs[name])
            self.assertEqual(controls[name]["correct_switch"], expected[name][2])
            self.assertEqual(controls[name]["closed_positive"], 0)
        self.assertEqual(controls["pixel_only"], dict(controls=19, true_positive=10,
                         false_negative=9, false_positive=0, closed_positive=0, correct_switch=10))


    def test_shared_ocr_and_visual_only_controls(self):
        groups = v.paired("pixel", v.read("pixel"))
        stats = v.pixel_control("pixel", groups)
        common = dict(controls=21, true_positive=12, false_negative=9, false_positive=1,
                      closed_positive=0, correct_switch=12, changed_vs_timed=2)
        self.assertEqual(stats["surface"], common)
        self.assertEqual(stats["pixel"], common)
        self.assertEqual(stats["pixel_only"], dict(controls=21, true_positive=9,
                         false_negative=12, false_positive=0, closed_positive=0, correct_switch=9))

    def test_measurements_by_mode(self):
        groups = v.paired("pixel", v.read("pixel"))
        self.assertEqual(tuple(groups), ("surface", "pixel"))
        totals = {
            "surface": (5435.8104, 8185.78, 7484.0471, 9707.44, 275776.79, 1955.91, 6734.8),
            "pixel": (5451.3392, 8265.86, 7552.0162, 10119.2, 276428.14, 1955.87, 6722.75),
        }
        timings = ("mean_ms", "p90_ms", "wait_mean_ms", "wait_p90_ms", "batch_wall_ms",
                   "peak_mib", "peak_rss_mib")
        for model, rows in groups.items():
            self.assertEqual(len(rows), 50)
            stats = v.summarize(rows)
            self.assertEqual(tuple(round(stats[key], 4) for key in timings), totals[model])
            self.assertEqual(tuple(stats[key] for key in ("correct", "first_correct", "reviewed",
                             "routed_errors", "fixed", "regressed")), (24, 24, 34, 18, 6, 6))
            self.assertEqual(tuple(stats[key] for key in ("search_active_reference",
                             "search_inline_reference", "search_absent_reference")), (21, 17, 12))
            self.assertEqual(tuple(stats[key] for key in ("search_true_positive", "search_false_negative",
                             "search_false_positive", "joint_query_correct", "joint_results_correct",
                             "joint_combined_correct")), (12, 9, 1, 7, 1, 8))
            self.assertEqual(stats["search_detected"], stats["search_results_count"]
                             + stats["search_query_count"] + stats["search_unresolved_count"])
        pixels = groups["pixel"]
        stats = v.summarize(pixels)
        self.assertEqual(tuple(stats[key] for key in ("pixel_icon_count", "pixel_field_count",
                         "pixel_active_count", "pixel_total_ms")), (28, 23, 9, 525.67))
        self.assertEqual(stats["pixel_icon_count"], sum(r["pixel_icon"] for r in pixels))
        self.assertEqual(stats["pixel_field_count"], sum(r["pixel_field"] for r in pixels))
        self.assertEqual(stats["pixel_active_count"], sum(r["pixel_cue"] != "none" for r in pixels))
        self.assertLessEqual(stats["pixel_active_count"], stats["search_detected"])
        self.assertEqual(stats["pixel_total_ms"], round(sum(r["pixel_ms"] for r in pixels), 2))


class PixelSecondSet(unittest.TestCase):
    """The second run has its own references, unrelated to the first 21 open panels."""

    def setUp(self):
        self.groups = v.paired("pixel_check", paired_fixture())
        self.samples = [
            {"sample": i, "before": None, "final": ["none", "none", "unavailable"]}
            for i in range(1, 51)
        ]
        self.samples[-2]["final"] = ["field", "field", "unavailable"]
        self.samples[-1].update(before=["none", "none", "unavailable"],
                                final=["field", "dismiss", "dismiss"])
        self.payload = {"methods": ["surface", "pixel", "pixel_only"], "samples": self.samples}

    def control(self, payload):
        with patch.object(v.Path, "read_text", return_value=json.dumps(payload)):
            return v.pixel_control("pixel_check", self.groups)

    def test_strict_schema_is_reused_on_fresh_samples(self):
        self.assertEqual(v.EXTRA["pixel_check"], v.EXTRA["pixel"])
        self.assertEqual(tuple(self.groups), ("surface", "pixel"))
        rows = paired_fixture()
        for invalid in (rows[:-1], rows[50:] + rows[:50],
                        [*rows[:-1], dict(rows[-1], search_reference="inline")],
                        [*rows[:-1], dict(rows[-1], pixel_cue="none")]):
            with self.assertRaises(ValueError):
                v.paired("pixel_check", invalid)

    def test_control_outcomes_are_independent_of_timed_measurements(self):
        stats = self.control(self.payload)
        self.assertEqual(stats["surface"]["controls"], 1)
        self.assertEqual(stats["surface"]["false_negative"], 1)
        self.assertEqual(stats["pixel"]["correct_switch"], 1)
        self.assertEqual(stats["pixel_only"]["correct_switch"], 1)
        self.assertNotIn("changed_vs_timed", stats["pixel_only"])
        self.samples[-1].update(before=["none", "drawer", "drawer"],
                                final=["unavailable", "drawer", "drawer"])
        self.samples[-2]["final"] = ["field", "drawer", "drawer"]
        stats = self.control(self.payload)["pixel"]
        self.assertEqual(stats["true_positive"], 1)
        self.assertEqual(stats["closed_positive"], 1)
        self.assertEqual(stats["correct_switch"], 0)
        self.assertEqual(stats["false_positive"], 1)
        # The first change below is a newly open vote. The other is a
        # different signal for the same active state.
        self.assertEqual(stats["changed_vs_timed"], 2)

    def test_invalid_controls_do_not_enter_the_summary(self):
        bad = [
            dict(self.payload, methods=["pixel", "surface", "pixel_only"]),
            dict(self.payload, samples=self.samples[:-1]),
            dict(self.payload, samples=self.samples[::-1]),
            dict(self.payload, url="unexpected"),
        ]
        for edit in (
            {"sample": True}, {"sample": 2}, {"extra": "unexpected"},
            {"before": ["none", "none", "unavailable"]}, {"final": None},
            {"final": [True, False, False]}, {"final": ["none", "none"]},
            {"final": ["unknown", "none", "unavailable"]},
            {"final": ["none", "drawer", "unavailable"]},
            {"final": ["field", "field", "field"]},
            {"final": ["dismiss", "none", "unavailable"]},
            {"final": ["unavailable", "field", "unavailable"]},
        ):
            bad.append(dict(self.payload, samples=[{**self.samples[0], **edit}, *self.samples[1:]]))
        missing = dict(self.samples[-1], before=None)
        bad.append(dict(self.payload, samples=[*self.samples[:-1], missing]))
        for index, payload in enumerate(bad):
            with self.subTest(index=index), self.assertRaises(ValueError):
                self.control(payload)
