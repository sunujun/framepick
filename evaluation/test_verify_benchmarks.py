"""Reference totals and consistency checks for the four archived experiments."""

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
