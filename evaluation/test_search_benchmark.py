"""Verify search detection separately from the representative screen category."""

import unittest

if __package__:
    from . import verify_benchmarks as v
else:
    import verify_benchmarks as v


def direct(model="search", index=2, **changes):
    row = dict.fromkeys(v.BASE + v.EXTRA["search"], "")
    row.update(
        sample=str(index), model=model, label="상세", predicted="상세", correct="1",
        first="상세", confidence="0.999", effective_threshold="0.998",
        reviewed="False", high_review="False", disputed="False",
        modal_trigger="False", modal_active="False", modal_candidate="False",
        modal_reference="False", banner_reference="False", is_banner="False",
        layer4="page", page4="one_item", overlay4="none", visual_layer="unknown",
        first_edge="672", banner_signal="none", scan_ms="300", scan_overlap_ms="200",
        ms="1200", first_ms="1000", load4_ms="0", load8_ms="0", unload_ms="0",
        switch_ms="0", wait_ms="0", ready_ms=str((index - 1)*1400 + 1300), wait_guard="False",
        peak4_mib="1400", peak_mib="1400", peak_rss_mib="6500", search_reference="absent",
    )
    if index == 1:
        row.update(prepare_ms="100", batch_wall_ms="72000")
    if model == "search":
        row.update(search_signal="none", search_state="unknown")
    return {**row, **changes}


def confirmed(**changes):
    # Neither model reported a modal. The search panel still warrants a
    # focused review, and the active search takes priority over the page.
    row = direct(
        index=50, label="기타", predicted="기타", search_reference="active",
        modal_reference="True", background_reference="상세",
        search_state="active", search_signal="drawer",
        visual_layer="panel", modal_candidate="True", modal_trigger="True",
        modal_active="True", foreground="기타", background="상세",
        reviewed="True", high_review="True", reviewer="상세", layer8="page",
        overlay8="none", page8="one_item", review_view="focus", review_edge="768",
        review_batch_end="50", ready_ms="71870", wait_ms="20", load8_ms="30",
        unload_ms="20", switch_ms="50", review_ms="2000", ms="3150",
        peak8_mib="2000", peak_mib="2000",
    )
    return {**row, **changes}


def paired_fixture():
    raw = []
    for model in ("banner", "search"):
        raw.extend(direct(model, i) for i in range(1, 50))
        raw[-1]["search_reference"] = "inline"
        if model == "search":
            raw[-1].update(search_state="inline", search_signal="field")
            raw.append(confirmed())
        else:
            raw.append(direct(model, 50, label="기타", correct="0", search_reference="active",
                              modal_reference="True", background_reference="상세"))
    return raw


class SearchPolicy(unittest.TestCase):
    def test_search_signal_and_panel_override(self):
        for signal in ("drawer", "suggestions", "dismiss"):
            row = v.parse(confirmed(search_signal=signal), "search")
            self.assertTrue(v.active_search(row))
        for signal, state in (("field", "inline"), ("none", "unknown"), ("unavailable", "unknown")):
            banner = "unavailable" if signal == "unavailable" else "none"
            row = v.parse(direct(search_signal=signal, search_state=state, banner_signal=banner), "search")
            self.assertFalse(v.active_search(row))
        for page8, background in (("utility", "도구"), ("unclear", "상세")):
            row = v.parse(confirmed(page8=page8, background=background), "search")
            self.assertEqual(row["background"], background)
        # A false positive must be scorable, not rejected on the basis of its reference.
        false_hit = confirmed(search_reference="inline", modal_reference="False",
                              background_reference="", label="상세", correct="0")
        row = v.parse(false_hit, "search")
        self.assertEqual(v.search_metrics([row])["search_inline_false_positive"], 1)

    def test_inline_reinterprets_only_empty_search_votes_after_the_gate(self):
        inline = confirmed(
            search_state="inline", search_signal="field", search_reference="inline",
            modal_reference="False", background_reference="", label="상세", predicted="상세",
            visual_layer="unknown", modal_candidate="False", modal_trigger="False",
            layer4="modal", layer8="modal", overlay4="empty_search", overlay8="empty_search",
            review_view="compact", review_edge="576", modal_active="False",
            foreground="", background="",
        )
        row = v.parse(inline, "search")
        self.assertTrue(row["high_review"])
        self.assertEqual((row["layer4"], row["layer8"]), ("modal", "modal"))
        only_first = dict(inline, overlay8="none", reviewer="기타", disputed="True")
        self.assertFalse(v.parse(only_first, "search")["modal_active"])
        only_second = dict(inline, layer4="page", overlay4="none", first="기타",
                           confidence="0.95", high_review="False", disputed="True")
        self.assertFalse(v.parse(only_second, "search")["modal_active"])
        for bad in (
            {"high_review": "False"},
            {"search_state": "unknown", "search_signal": "none"},
            {"visual_layer": "panel", "modal_candidate": "True", "modal_trigger": "True",
             "review_view": "focus", "review_edge": "768"},
        ):
            with self.subTest(changes=bad), self.assertRaises(ValueError):
                v.parse({**inline, **bad}, "search")
        # A real sign-in task reported by the reviewer still takes precedence.
        signin = dict(inline, overlay8="credentials", reviewer="로그인", disputed="True",
                      foreground="로그인", background="상세", predicted="로그인",
                      modal_active="True", correct="0")
        self.assertTrue(v.parse(signin, "search")["modal_active"])

    def test_invalid_or_unjustified_override(self):
        for changes in (
            {"search_signal": "query text"}, {"search_signal": ""}, {"search_state": "absent"},
            {"search_state": "inline"}, {"search_reference": "unknown"}, {"search_reference": ""},
            {"search_signal": "field", "search_state": "inline"},
            {"search_signal": "none", "search_state": "unknown"},
            {"modal_active": "False", "foreground": "", "background": ""},
            {"visual_layer": "unknown", "modal_candidate": "False"},
            {"review_view": "compact", "review_edge": "576"},
            {"predicted": "상세", "foreground": "상세", "correct": "0"},
            {"background": "목록"}, {"reviewer": ""}, {"scan_overlap_ms": "301"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(confirmed(**changes), "search")
        with self.assertRaises(ValueError):
            v.parse(direct(search_signal="dismiss", search_state="active"), "search")
        for key in ("search_signal", "banner_signal"):
            with self.assertRaisesRegex(ValueError, "OCR 판독 상태"):
                v.parse(direct(**{key: "unavailable"}), "search")

    def test_search_detection_is_separate_from_category_and_uses_matching_layers(self):
        base = dict(modal_active=True, layer4="modal", overlay4="empty_search",
                    layer8="page", overlay8="none", label="기타", predicted="기타")
        rows = [
            {**base, "search_reference": "active"},
            {**base, "search_reference": "active", "modal_active": False},
            {**base, "search_reference": "inline", "layer4": "page", "layer8": "modal"},
            {**base, "search_reference": "inline", "layer4": "page", "layer8": "modal",
             "overlay8": "empty_search"},
            {**base, "search_reference": "absent"},
        ]
        stats = v.search_metrics(rows)
        self.assertEqual(stats["search_active_correct"], 2)
        self.assertEqual(stats["search_true_positive"], 1)
        self.assertEqual(stats["search_false_negative"], 1)
        self.assertEqual(stats["search_inline_false_positive"], 1)
        self.assertEqual(stats["search_absent_false_positive"], 1)
        self.assertFalse(v.active_search({**base, "search_state": "unknown"}))

    def test_same_references_with_different_review_paths(self):
        raw = paired_fixture()
        groups = v.paired("search", raw)
        self.assertEqual(tuple(groups), ("banner", "search"))
        baseline, candidate = map(v.summarize, groups.values())
        self.assertEqual((baseline["reviewed"], candidate["reviewed"]), (0, 1))
        self.assertEqual((baseline["search_false_negative"], candidate["search_true_positive"]), (1, 1))
        self.assertEqual(candidate["scan_total_ms"], baseline["scan_total_ms"])
        self.assertEqual(candidate["wait_mean_ms"], 20)
        with self.assertRaisesRegex(ValueError, "검색 기준 불일치"):
            v.paired("search", [*raw[:-1], {**raw[-1], "search_reference": "inline"}])
        with self.assertRaises(ValueError):
            v.paired("search", raw[50:] + raw[:50])
        for key, value in (("search_signal", "none"), ("search_state", "unknown")):
            with self.assertRaises(ValueError):
                v.paired("search", [{**raw[0], key: value}, *raw[1:]])

    def test_search_uses_banner_queue_limits(self):
        review = v.parse(confirmed(), "search")
        direct_row = v.parse(direct(), "search")
        batch = [dict(review, review_batch_end=3)] * 3 + [direct_row]
        aged = [dict(review, review_batch_end=2, wait_ms=8100), direct_row, direct_row]
        self.assertEqual(v.review_batches(batch, "search"), {3: [0, 1, 2]})
        self.assertEqual(v.review_batches(aged, "search"), {2: [0]})
        with self.assertRaises(ValueError):
            v.review_batches([dict(review, review_batch_end=4)] * 4, "search")


class SearchArchive(unittest.TestCase):
    def test_aligned_detection_and_screen_totals(self):
        groups = v.paired("search", v.read("search"))
        for rows in groups.values():
            stats = v.summarize(rows)
            self.assertEqual(len(rows), sum(stats[f"search_{kind}_reference"] for kind in v.SEARCH_REFERENCES))
            self.assertEqual(stats["correct"], sum(stats[f"search_{kind}_correct"] for kind in v.SEARCH_REFERENCES))
            self.assertEqual(stats["search_active_reference"],
                             stats["search_true_positive"] + stats["search_false_negative"])
            self.assertEqual(stats["search_detected"],
                             stats["search_true_positive"] + stats["search_false_positive"])
            self.assertEqual(stats["search_false_positive"],
                             stats["search_inline_false_positive"] + stats["search_absent_false_positive"])
