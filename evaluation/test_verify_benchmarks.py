"""Reference totals and consistency checks for the archived experiments."""

import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class BenchmarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = v.calculate()

    def test_metrics(self):
        # Correct answers, mean and nearest-rank P90 (ms), peak footprint (MiB).
        expected = {
            "models": {
                "qwen4": (42, 1975.3386, 2054.71, 4521.61),
                "gemma4": (32, 4135.9358, 4337.49, 4232.88),
                "intern2": (31, 2309.0076, 2455.55, 1988.52),
                "qwen8": (45, 3888.2652, 4007.67, 7117.76),
            },
            "cascade": {
                "qwen4": (46, 1954.8914, 2048.47, 4523.71),
                "qwen8": (48, 3849.7906, 4061.11, 7118.32),
                "cascade": (47, 2749.696, 5803.67, 11631.60),
            },
            "signals": {
                "cascade": (50, 2787.1352, 5846.06, 11637.70),
                "consensus": (50, 2935.3550, 6054.29, 12487.36),
            },
            "lazy": {
                "cascade": (44, 3169.9582, 5954.25, 11640.65),
                "lazy": (44, 4464.1906, 9028.73, 7015.07),
                "queued": (44, 3245.3762, 5961.67, 7035.51),
            },
            "windowed": {
                "queued": (46, 3132.527, 5728.71, 7034.08),
                "windowed": (46, 3507.2464, 5842.34, 7030.26),
            },
            "mapped": {
                "windowed": (41, 3072.0028, 5734.35, 7025.05),
                "mapped": (41, 3018.0832, 5687.08, 1949.05),
            },
            "mapped_reverse": {
                "mapped": (41, 3163.5564, 7856.05, 1948.99),
                "windowed": (41, 3225.3614, 8394.31, 7023.60),
            },
        }
        for name, models in expected.items():
            for model, values in models.items():
                with self.subTest(name=name, model=model):
                    r = self.results[name][model]
                    self.assertEqual(r["accuracy"], values[0] * 2)
                    fields = ("correct", "mean_ms", "p90_ms", "peak_mib")
                    self.assertEqual(tuple(round(r[k], 4) for k in fields), values)

    def test_review_transitions(self):
        for name, expected in [
            ("cascade", (46, 10, 2, 1, 0)),
            ("signals", (43, 10, 7, 7, 0)),
            ("lazy", (42, 15, 6, 4, 2)),
        ]:
            r = self.results[name]["cascade"]
            keys = ("first_correct", "reviewed", "routed_errors", "fixed", "regressed")
            self.assertEqual(tuple(r[k] for k in keys), expected)
        votes = self.results["signals"]["consensus"]
        self.assertEqual((votes["signal_count"], votes["threshold_changes"]), (8, 5))

    def test_wait_is_separate_from_service(self):
        group = self.results["lazy"]
        for model, ms in [("cascade", 170983.53), ("lazy", 227223.08), ("queued", 166302.88)]:
            self.assertEqual(group[model]["batch_wall_ms"], ms)
        for model, counts in [("lazy", (14, 15, 65369.62)), ("queued", (0, 1, 3033.91))]:
            r = group[model]
            self.assertEqual((r["reload4_count"], r["load8_count"], round(r["switch_total_ms"], 2)), counts)
        q = group["queued"]
        self.assertAlmostEqual(q["wait_mean_ms"], 76444.75533333, places=4)
        self.assertEqual(q["wait_max_ms"], 88640.56)
        self.assertEqual(round(100 * (1 - q["peak_mib"] / group["cascade"]["peak_mib"]), 1), 39.6)

    def test_invalid_rows_fail_closed(self):
        for field, value in [("sample", "2"), ("label", "invalid"), ("ms", "nan"),
                             ("peak_mib", "-1"), ("reviewed", "True"), ("wait_ms", "123")]:
            rows = v.read("lazy")
            rows[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.paired("lazy", rows)

    def test_short_batch_triggers(self):
        # The age check happens between 4B calls. A slow call can overshoot.
        pending = {"reviewed": True, "review_batch_end": 2, "wait_ms": 13000}
        direct = {"reviewed": False}
        tail = {"reviewed": True, "review_batch_end": 3, "wait_ms": 1}
        rows = [pending, direct, tail]
        self.assertEqual(v.review_batches(rows, "windowed"), {2: [0], 3: [2]})
        with self.assertRaises(ValueError):
            v.review_batches([{**pending, "wait_ms": 11000}, direct, tail], "windowed")
        full = [{"reviewed": True, "review_batch_end": 4, "wait_ms": 10}] * 4
        self.assertEqual(v.review_batches(full + [direct], "windowed"), {4: [0, 1, 2, 3]})
        with self.assertRaises(ValueError):
            v.review_batches([{**r, "review_batch_end": 5} for r in full] + [direct], "windowed")

    def test_windowed_reference_times(self):
        fields = ("prepare_ms", "batch_wall_ms", "switch_total_ms", "load8_count", "reload4_count",
                  "wait_mean_ms", "wait_p90_ms", "wait_max_ms", "reviewed_elapsed_mean_ms",
                  "first_review_ready_ms", "reviewed_ready_mean_ms", "direct_ready_mean_ms",
                  "all_ready_mean_ms")
        expected = {
            "queued": (6752.23, 163533.37, 3759.86, 1, 0, 70574.142, 88470.71, 88778.71,
                       76510.8627, 110810.14, 137186.5687, 53507.1717, 78610.9908),
            "windowed": (3932.24, 179477.34, 23102.09, 5, 4, 12588.894, 16238.75, 16478.05,
                         19341.4273, 32280.9, 107251.108, 77944.4209, 86736.427),
        }
        for model, values in expected.items():
            stats = self.results["windowed"][model]
            for key, value in zip(fields, values):
                with self.subTest(model=model, key=key):
                    self.assertEqual(round(stats[key], 4), value)
            transitions = ("first_correct", "reviewed", "routed_errors", "fixed", "regressed")
            self.assertEqual(tuple(stats[k] for k in transitions), (42, 15, 5, 4, 0))
        data = v.paired("windowed", v.read("windowed"))
        batches = v.review_batches(data["windowed"], "windowed")
        self.assertEqual({end: len(group) for end, group in batches.items()},
                         {11: 3, 26: 4, 36: 3, 46: 4, 50: 1})
        earlier = sum(a["reviewed"] and b["ready_ms"] < a["ready_ms"]
                      for a, b in zip(data["queued"], data["windowed"]))
        self.assertEqual(earlier, 10)

    def test_bad_timing_and_extra_fields_rejected(self):
        for field, value in [("ready_ms", "0"), ("ready_ms", "9999999"),
                             ("review_batch_end", "1"), ("host", "private.invalid"),
                             ("first_ms", "=1+2")]:
            rows = v.read("windowed")
            rows[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.paired("windowed", rows)
        for field, value in [("review_batch_end", ""), ("review_batch_end", "51"),
                             ("review_batch_end", "2.5"), ("wait_ms", "9999999")]:
            rows = v.read("windowed")
            item = next(r for r in rows if r["model"] == "windowed" and r["reviewed"] == "True")
            item[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                v.paired("windowed", rows)

    def test_loader_differences_compare_only_shared_reviews(self):
        review = dict(first="도구", predicted="목록", reviewed=True, confidence=0.98,
                      review_batch_end=3)
        direct = dict(first="도구", predicted="도구", reviewed=False, confidence=1.0)
        diff = v.loader_differences({
            "windowed": [review, direct, review, direct],
            "mapped": [direct, review, {**review, "review_batch_end": 4}, direct],
        })
        self.assertEqual(diff, dict(first=0, confidence=2, reviewed=2, predicted=2,
                                    shared_reviews=1, different_batches=1))

    def test_loader_csv_rejects_missing_rss_and_unapproved_fields(self):
        for field, value in [("peak_rss_mib", ""), ("peak_rss_mib", "nan"),
                             ("peak_rss_mib", "0"), ("peak_rss_mib", "=1+2"),
                             ("source", "private.invalid"), ("label", "unknown")]:
            rows = v.read("mapped")
            rows[0][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                v.paired("mapped", rows)

    def test_loader_reference_measurements(self):
        fields = ("peak_rss_mib", "load4_total_ms", "load8_total_ms", "unload_total_ms",
                  "switch_total_ms", "batch_wall_ms", "wait_mean_ms", "reviewed_elapsed_mean_ms",
                  "all_ready_mean_ms")
        expected = {
            "mapped": {
                "windowed": (6663.33, 6263.32, 14396.27, 1051.68, 21711.27, 158220.67,
                             11582.333, 18736.813, 81852.8144),
                "mapped": (6451.98, 4645.86, 12756.05, 988.93, 18390.84, 154349.26,
                           11147.558, 18115.754, 78391.6666),
            },
            "mapped_reverse": {
                "mapped": (6578.75, 6559.73, 13680.30, 1254.82, 21494.85, 162053.05,
                           10886.914, 18226.810, 83176.682),
                "windowed": (6658.09, 10061.56, 16859.67, 1236.50, 28157.73, 165502.01,
                             11426.707, 19211.813, 86308.169),
            },
        }
        for name, methods in expected.items():
            for model, values in methods.items():
                stats = self.results[name][model]
                for key, value in zip(fields, values):
                    with self.subTest(name=name, model=model, key=key):
                        self.assertEqual(round(stats[key], 4), value)
                keys = ("first_correct", "reviewed", "routed_errors", "fixed", "regressed")
                self.assertEqual(tuple(stats[k] for k in keys), (37, 10, 6, 4, 0))

    def test_loader_repeat_timing_and_memory(self):
        averages = v.loader_average(self.results)
        for model, expected in [
            ("windowed", (3148.6821, 7064.33, 24934.5, 161861.34, 7025.05, 6663.33)),
            ("mapped", (3090.8198, 6771.565, 19942.845, 158201.155, 1949.05, 6578.75)),
        ]:
            peaks = v.loader_peaks(self.results, model)
            self.assertTrue(averages[model].keys().isdisjoint(peaks))
            values = {**averages[model], **peaks}
            keys = ("mean_ms", "p90_ms", "switch_total_ms", "batch_wall_ms",
                    "peak_mib", "peak_rss_mib")
            self.assertEqual(tuple(round(values[k], 4) for k in keys), expected)

    def test_loader_repeat_pairs_inputs_without_forcing_identical_batches(self):
        first, second = (v.paired(name, v.read(name)) for name in v.LOAD_RUNS)
        for run, count in [(first, 0), (second, 3)]:
            delta = v.loader_differences(run)
            self.assertEqual(delta, dict(first=0, confidence=0, reviewed=0, predicted=0,
                                        shared_reviews=10, different_batches=count))
        for model in v.SHORT_BATCH:
            for key in ("reviewed", "predicted"):
                self.assertEqual([r[key] for r in first[model]], [r[key] for r in second[model]])
        with self.assertRaises(ValueError):
            v.paired("mapped_reverse", v.read("mapped"))
        second["windowed"][0]["label"] = "invalid"
        with self.assertRaises(ValueError):
            v.check_repeat(first, second)

    def test_compact_differences_use_mapped_baseline_in_both_orders(self):
        right = dict(label="도구", predicted="도구", first="도구", reviewed=False)
        wrong = dict(label="도구", predicted="목록", first="목록", reviewed=False)
        other = dict(wrong, predicted="상세", reviewed=True)
        fixed = dict(right, first="목록", reviewed=True)
        before = [wrong, right, wrong, wrong, fixed]
        after = [fixed, wrong, right, other, right]
        for models in (dict(mapped=before, compact=after), dict(compact=after, mapped=before)):
            # A different wrong label is a change, not an improvement or regression.
            self.assertEqual(v.compact_differences(models), dict(
                improved=2, regressed=1, changed=4, first_changed=3, added=2, skipped=1))

    def test_compact_csv_checks_order_schedule_and_source_labels(self):
        for name, order in [("compact", ("mapped", "compact")),
                            ("compact_second", ("compact", "mapped"))]:
            raw = v.read(name)
            self.assertEqual([r["model"] for r in raw], [m for m in order for _ in range(50)])
            with self.subTest(name=name, error="method order"), self.assertRaises(ValueError):
                v.paired(name, raw[50:] + raw[:50])
            with self.subTest(name=name, error="sample order"), self.assertRaises(ValueError):
                v.paired(name, raw[:1] + [raw[2], raw[1]] + raw[3:])
            for count in (1, 2):
                mismatched = [r.copy() for r in raw]
                for row in mismatched[::50][:count]:
                    row["label"] = "상세" if row["label"] == "도구" else "도구"
                    row["correct"] = str(int(row["label"] == row["predicted"]))
                # Changing both methods together still disagrees with the source CSV.
                message = "방식별" if count == 1 else "원본 실험"
                with self.subTest(name=name, changed=count), self.assertRaisesRegex(ValueError, message):
                    v.paired(name, mismatched)
            for field, value in [("peak_rss_mib", "0"), ("ready_ms", "0"),
                                 ("load8_ms", "999999"), ("source", "private.invalid")]:
                broken = [r.copy() for r in raw]
                next(r for r in broken if r["model"] == "compact")[field] = value
                with self.subTest(name=name, field=field), self.assertRaises(ValueError):
                    v.paired(name, broken)
            broken = [r.copy() for r in raw]
            next(r for r in broken if r["model"] == "compact" and
                 r["reviewed"] == "True")["review_batch_end"] = ""
            with self.subTest(name=name, error="cut point"), self.assertRaises(ValueError):
                v.paired(name, broken)

    def test_compact_totals_pool_screens_and_review_waits(self):
        datasets = {name: v.paired(name, v.read(name)) for name in v.COMPACT_SOURCES}
        totals = v.compact_totals(datasets)
        for name, group in datasets.items():
            before, after = (self.results[name][m] for m in ("mapped", "compact"))
            delta = v.compact_differences(group)
            self.assertEqual(after["correct"] - before["correct"],
                             delta["improved"] - delta["regressed"])
            self.assertEqual(after["reviewed"] - before["reviewed"],
                             delta["added"] - delta["skipped"])
        for model, stats in totals.items():
            runs = [self.results[name][model] for name in datasets]
            for key in ("correct", "reviewed", "batch_wall_ms", "prepare_ms", "load8_count"):
                self.assertEqual(stats[key], sum(r[key] for r in runs))
            for key in ("peak_mib", "peak_rss_mib"):
                self.assertEqual(stats[key], max(r[key] for r in runs))
            waits = [r["wait_ms"] for group in datasets.values()
                     for r in group[model] if r["reviewed"]]
            self.assertAlmostEqual(stats["wait_mean_ms"], sum(waits) / len(waits))
            self.assertNotIn("first_review_ready_ms", stats)
