"""Verify the two search baselines and the separate panel/task decision offline."""

import unittest

if __package__:
    from . import verify_benchmarks as v
    from .test_search_benchmark import confirmed, direct
else:
    import verify_benchmarks as v
    from test_search_benchmark import confirmed, direct


def record(model="surface", *, opened=True, index=2, **changes):
    # Keep the original model observations identical unless a test changes them.
    row = confirmed() if opened else direct(index=index)
    row.update(dict.fromkeys(v.SURFACE_FIELDS, ""))
    if model == "surface":
        if opened:
            row.update(surface_kind="bar", task_signal="empty", search_task="query")
        else:
            row.update(surface_kind="none", task_signal="none", search_task="unknown")
    return {**row, "model": model, **changes}


def paired_fixture():
    raw = []
    for model in ("search", "surface"):
        raw.extend(record(model, opened=False, index=i) for i in range(1, 50))
        # The same 8B list vote used to treat suggested terms as results.
        active = record(model, reviewer="목록", disputed="True", search_signal="suggestions", page8="peers")
        if model == "search":
            active.update(predicted="목록", foreground="목록", correct="0")
        else:
            active.update(surface_kind="expanded", task_signal="terms", background="목록")
        raw.append(active)
    return raw


class SurfacePolicy(unittest.TestCase):
    def test_correct_guess_without_an_open_detection_is_not_joint_success(self):
        group = v.paired("surface", paired_fixture())["surface"]
        panel = next(row for row in group if row["search_reference"] == "active")
        missed = dict(panel, search_state="unknown")
        stats = v.search_metrics([panel, missed])
        self.assertEqual(stats["search_active_correct"], 2)
        self.assertEqual(stats["joint_combined_correct"], 1)
        self.assertEqual(stats["joint_query_reference"], 2)

    def test_search_v1_keeps_empty_search_and_v2_requires_corroboration(self):
        shared = dict(reviewer="목록", disputed="True", search_signal="suggestions", page8="peers")
        old = confirmed(**shared, background="목록")
        self.assertEqual(v.parse(old, "search")["predicted"], "기타")
        updated = record("search", **shared, predicted="목록", foreground="목록", correct="0")
        self.assertEqual(v.parse(updated, "surface")["background"], "상세")
        with self.assertRaises(ValueError):
            v.parse(record("search", **shared, background="목록"), "surface")
        with self.assertRaises(ValueError):
            v.parse(confirmed(**shared, foreground="목록", predicted="목록", correct="0"), "search")
        modal = dict(updated, search_signal="drawer", layer8="modal", overlay8="peers",
                     page8="utility", background="도구")
        self.assertEqual(v.parse(modal, "surface")["predicted"], "목록")
        for changes in ({"layer8": "page"}, {"overlay8": "none"},
                        {"reviewer": "상세", "disputed": "False"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse({**modal, **changes}, "surface")

    def test_items_win_even_without_list_vote_and_terms_are_not_results(self):
        items = record(task_signal="items", search_task="results", predicted="목록",
                       foreground="목록", correct="0", page8="utility")
        for kind in ("bar", "side", "dialog", "expanded"):
            parsed = v.parse(dict(items, surface_kind=kind), "surface")
            self.assertEqual((parsed["reviewer"], parsed["predicted"]), ("상세", "목록"))
            self.assertEqual(parsed["background"], "상세")
        # Repeated list evidence must not be used to infer a hidden page.
        repeated = dict(items, layer8="modal", overlay8="peers", page8="peers", background="")
        self.assertIsNone(v.parse(repeated, "surface")["background"])
        with self.assertRaises(ValueError):
            v.parse(dict(repeated, background="목록"), "surface")
        for signal in ("empty", "terms"):
            terms = record(task_signal=signal, reviewer="목록", disputed="True",
                           layer8="modal", overlay8="peers", page8="utility", background="도구")
            self.assertEqual(v.parse(terms, "surface")["predicted"], "기타")
            with self.assertRaises(ValueError):
                v.parse(dict(terms, search_task="results", predicted="목록",
                             foreground="목록", correct="0"), "surface")

    def test_unclear_requires_modal_peers_and_list_vote_together(self):
        row = record(task_signal="unclear", reviewer="목록", disputed="True", layer8="modal",
                     overlay8="peers", predicted="목록", foreground="목록", correct="0",
                     search_task="results")
        self.assertEqual(v.parse(row, "surface")["search_task"], "results")
        for changes in ({"layer8": "page"}, {"overlay8": "none"},
                        {"reviewer": "상세", "disputed": "False"}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    v.parse({**row, **changes}, "surface")
                query = dict(row, **changes, search_task="query", predicted="기타",
                             foreground="기타", correct="1")
                self.assertEqual(v.parse(query, "surface")["search_task"], "query")
        # A page-level peer cue can satisfy v2, but cannot promote an unclear surface.
        query = record(task_signal="unclear", search_signal="suggestions", page8="peers",
                       reviewer="목록", disputed="True", background="목록")
        self.assertEqual(v.parse(query, "surface")["search_task"], "query")

    def test_only_open_panels_get_task_evidence(self):
        direct_row = record(opened=False, search_state="inline", search_signal="field")
        self.assertEqual(v.parse(direct_row, "surface")["search_task"], "unknown")
        for changes in ({"surface_kind": "side"}, {"task_signal": "unclear"}, {"search_task": "query"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse({**direct_row, **changes}, "surface")
        for changes in ({"surface_kind": "none"}, {"surface_kind": "unrecognized"}, {"task_signal": ""},
                        {"task_signal": "none"}, {"task_signal": "a search term"},
                        {"search_task": "unknown"}, {"search_task": "results"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse(record(**changes), "surface")

    def test_failed_review_has_no_task_or_8b_vote(self):
        failed = record(reviewer="", page8="", overlay8="", layer8="", search_task="unknown",
                        predicted="상세", correct="0", modal_active="False", foreground="", background="")
        parsed = v.parse(failed, "surface")
        self.assertTrue(parsed["reviewed"])
        self.assertEqual(parsed["predicted"], parsed["first"])
        stats = v.summarize([parsed, v.parse(record(opened=False), "surface")], pooled=True)
        self.assertEqual(stats["search_unresolved_count"], 1)
        for changes in ({"layer8": "page"}, {"search_task": "query"}, {"disputed": "True"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                v.parse({**failed, **changes}, "surface")

    def test_matched_pair_and_schema(self):
        raw = paired_fixture()
        groups = v.paired("surface", raw)
        self.assertEqual(tuple(groups), ("search", "surface"))
        self.assertEqual(v.EXTRA["surface"], [*v.EXTRA["search"], "surface_kind", "task_signal", "search_task"])
        old, new = map(v.summarize, groups.values())
        self.assertNotIn("search_query_count", old)
        self.assertEqual(new["search_query_count"], 1)
        self.assertEqual(new["correct"] - old["correct"], 1)
        with self.assertRaises(ValueError):
            v.paired("surface", raw[50:] + raw[:50])
        with self.assertRaisesRegex(ValueError, "검색 기준 불일치"):
            v.paired("surface", [*raw[:-1], {**raw[-1], "search_reference": "inline"}])
        for key, value in (("surface_kind", "none"), ("task_signal", "none"), ("search_task", "unknown")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                v.paired("surface", [{**raw[0], key: value}, *raw[1:]])


class SurfaceArchive(unittest.TestCase):
    def test_aligned_measurements_and_predictions(self):
        groups = v.paired("surface", v.read("surface"))
        self.assertEqual(tuple(groups), ("search", "surface"))
        for rows in groups.values():
            stats = v.summarize(rows)
            self.assertEqual(stats["search_detected"],
                             stats["search_true_positive"] + stats["search_false_positive"])
            self.assertEqual(stats["reviewed"], stats["compact_views"] + stats["focus_views"]
                             + stats["trimmed_views"])
        stats = v.summarize(groups["surface"])
        self.assertEqual(stats["search_detected"], stats["search_query_count"]
                         + stats["search_results_count"] + stats["search_unresolved_count"])

    def test_followup_uses_same_references_with_an_independent_clock(self):
        original = v.paired("surface", v.read("surface"))
        followup = v.surface_followup()
        self.assertEqual(len(followup), 50)
        for before, after in zip(original["surface"], followup, strict=True):
            for field in ("label", "search_reference", "modal_reference",
                          "background_reference", "banner_reference"):
                self.assertEqual(before[field], after[field])
        previous, updated = map(v.summarize, (original["surface"], followup))
        self.assertNotEqual(previous["batch_wall_ms"], updated["batch_wall_ms"])
        self.assertEqual(previous["correct"], 35)
        self.assertEqual(previous["joint_combined_correct"], 8)
        self.assertEqual(previous["search_true_positive"], 10)
        self.assertEqual(previous["banner_true_positive"], 13)
        self.assertEqual(updated["correct"], 37)
        self.assertEqual(updated["joint_combined_correct"], 9)
        self.assertEqual(updated["search_true_positive"], 9)
        self.assertEqual(updated["search_false_positive"], 0)
        self.assertEqual(updated["banner_true_positive"], 13)
