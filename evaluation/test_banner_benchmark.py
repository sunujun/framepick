"""Check the published pair, OCR accounting and the bounded review queue offline."""

import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


class BannerArchive(unittest.TestCase):
    def test_matched_inputs_and_measured_totals(self):
        groups = v.paired("banner", v.read("banner"))
        self.assertEqual(tuple(groups), ("fused", "banner"))
        for name, rows in groups.items():
            totals = v.summarize(rows)
            self.assertEqual(len(rows), totals["modal_reference"] + totals["banner_reference"]
                             + totals["ordinary_reference"])
            self.assertEqual(totals["correct"], totals["modal_reference_correct"]
                             + totals["banner_reference_correct"] + totals["ordinary_correct"])
            self.assertEqual(totals["reviewed"], totals["trimmed_views"]
                             + totals["focus_views"] + totals["compact_views"])
            if name == "fused":
                self.assertNotIn("scan_total_ms", totals)
                continue
            self.assertEqual(totals["scan_total_ms"], round(sum(r["scan_ms"] for r in rows), 2))
            self.assertEqual(totals["scan_overlap_ms"], round(sum(r["scan_overlap_ms"] for r in rows), 2))
            self.assertEqual(totals["signal_hits"], sum(bool(r["banner_position"]) for r in rows))
            self.assertEqual(totals["guarded_reviews"], sum(r["wait_guard"] for r in rows))
            self.assertLessEqual(totals["guarded_reviews"], totals["reviewed"])

    def test_order_reference_and_baseline_schema(self):
        raw = v.read("banner")
        with self.assertRaises(ValueError):
            v.paired("banner", raw[::-1])
        with self.assertRaises(ValueError):
            v.paired("banner", [{**raw[0], "scan_ms": "0"}, *raw[1:]])
        last = raw[-1]
        other = "" if last["background_reference"] else "상세"
        with self.assertRaisesRegex(ValueError, "배너 기준"):
            v.paired("banner", [*raw[:-1], {**last, "background_reference": other}])


def corner_record(**changes):
    # OCR runs for 300 ms. Of that, 200 ms runs alongside the first request.
    row = dict.fromkeys(v.BASE + v.EXTRA["banner"], "")
    row.update(
        sample="2", model="banner", label="상세", predicted="상세", correct="1",
        first="설정", confidence="0.999", effective_threshold="0.998",
        reviewed="True", high_review="True", reviewer="상세", disputed="True",
        modal_trigger="False", modal_active="False", modal_candidate="False",
        modal_reference="False", banner_reference="True", is_banner="True",
        layer4="modal", page4="one_item", overlay4="preferences",
        layer8="page", page8="one_item", overlay8="none", visual_layer="banner",
        first_edge="672", review_view="compact", review_edge="576",
        banner_signal="consent", banner_position="corner", scan_ms="300", scan_overlap_ms="200",
        ms="3150", first_ms="1000", review_ms="2000", load4_ms="0", load8_ms="30",
        unload_ms="20", switch_ms="50", wait_ms="6200", ready_ms="14000",
        review_batch_end="4", wait_guard="True", peak4_mib="1400", peak8_mib="2000",
        peak_mib="2000", peak_rss_mib="6500",
    )
    return {**row, **changes}


class BannerPolicy(unittest.TestCase):
    def test_corner_keeps_context_and_full_edge_is_trimmed(self):
        self.assertEqual(v.parse(corner_record(), "banner")["review_view"], "compact")
        for position in ("top", "bottom"):
            edge = corner_record(banner_position=position, review_view="trim")
            self.assertEqual(v.parse(edge, "banner")["review_view"], "trim")
        # A text hit is not itself proof of a banner. A central blocking panel wins.
        panel = corner_record(visual_layer="panel", modal_candidate="True", is_banner="False",
                              modal_trigger="True", modal_active="True", review_view="focus",
                              review_edge="768", foreground="설정", background="상세",
                              predicted="설정", correct="0")
        self.assertTrue(v.parse(panel, "banner")["modal_active"])

    def test_ocr_signals_overlap_and_decisions_reject_inconsistent_rows(self):
        for changes in (
            {"banner_signal": "arbitrary text"}, {"banner_position": ""},
            {"banner_signal": "none"}, {"banner_position": "center"},
            {"scan_ms": "199"}, {"scan_ms": "1300", "scan_overlap_ms": "1100"},
            {"scan_overlap_ms": ""}, {"scan_ms": "nan"}, {"wait_guard": "1"},
            {"ms": "3149"}, {"review_view": "trim"}, {"review_edge": "575.5"},
            {"is_banner": "False"}, {"predicted": "설정", "correct": "0"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(corner_record(**changes), "banner")
        for signal in ("unavailable", "none"):
            row = corner_record(banner_signal=signal, banner_position="", review_view="trim",
                                scan_ms="0", scan_overlap_ms="0")
            self.assertEqual(v.parse(row, "banner")["banner_signal"], signal)

    def test_guard_cannot_be_assigned_to_an_unreviewed_input(self):
        row = corner_record(reviewed="False", high_review="False", first="상세",
                            layer4="page", overlay4="none", disputed="False", review_ms="",
                            reviewer="", layer8="", page8="", overlay8="", review_edge="",
                            review_view="", review_batch_end="", wait_ms="0", peak8_mib="")
        with self.assertRaisesRegex(ValueError, "재검토 없이"):
            v.parse(row, "banner")


def pending(end, wait, *, guard=False, duration=2000, review=3000):
    return dict(reviewed=True, review_batch_end=end, wait_ms=wait, wait_guard=guard,
                ms=duration + review, review_ms=review, load8_ms=0, unload_ms=0)


def direct(duration):
    return dict(reviewed=False, wait_guard=False, ms=duration, review_ms=None, load8_ms=0, unload_ms=0)


class BannerQueue(unittest.TestCase):
    def test_capacity_age_and_previous_slow_reviewer(self):
        full = [pending(3, 4100, review=8100), pending(3, 2040), pending(3, 10)]
        rows = [*full, pending(4, 10, guard=True), direct(1700)]
        self.assertEqual(v.review_batches(rows, "banner"), {3: [0, 1, 2], 4: [3]})
        aged = [pending(2, 8050), direct(8010), direct(2000)]
        self.assertEqual(v.review_batches(aged, "banner"), {2: [0]})
        for bad in (
            [pending(4, 10)] * 4, [pending(1, 20, guard=True)],
            [pending(2, 8050, guard=True), pending(2, 1), direct(2000)],
            [pending(1, 10, guard=True), direct(2000)],
            [*full, pending(5, 2010), direct(2000)],
        ):
            with self.subTest(rows=bad), self.assertRaises(ValueError):
                v.review_batches(bad, "banner")

    def test_predicted_cutoff_uses_last_three_first_passes(self):
        early = [pending(3, 5500, guard=True), direct(2800), direct(2600), direct(2000)]
        self.assertEqual(v.review_batches(early, "banner"), {3: [0]})
        with self.assertRaises(ValueError):
            v.review_batches([{**early[0], "wait_guard": False}, *early[1:]], "banner")
        # The old 6s request lies outside the three-request prediction window.
        with self.assertRaisesRegex(ValueError, "조기 재검토"):
            v.review_batches([direct(6000), pending(4, 4200, guard=True),
                              direct(2100), direct(2000), direct(1600)], "banner")
