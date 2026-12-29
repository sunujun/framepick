"""Exercise pair forwarding and cache isolation without any model inference."""
from contextlib import nullcontext
import csv
from io import StringIO
import sys

import pytest

import classify_screen
import compare_lazy
import compare_models
import compare_run
import compare_store
import model_metrics
import review_contest
import review_locality
import review_motion
import review_veto
import review_stable
import review_results
import semantic_cache
from test_review_pixel import screen, vote
from test_semantic_cache import result


@pytest.mark.parametrize("mode, policy", [
    ("locality", review_locality), ("contest", review_contest), ("veto", review_veto), ("stable", review_stable), ("results", review_results),
])
def test_locality_pair_cli_and_batch(tmp_path, monkeypatch, mode, policy):
    after, before = tmp_path / "after.jpg", tmp_path / "before.jpg"
    after.write_bytes(screen())
    before.write_bytes(screen(field=False))
    got = []
    def classify(data, read, **kw):
        got.append((read(), kw))
        return dict(error=None)
    monkeypatch.setattr(classify_screen, "classify", classify)
    args = ["classify", "--" + mode, "--before", str(before), "--refresh", str(after)]
    monkeypatch.setattr(sys, "argv", args)
    assert classify_screen.main() == 0
    raw, opts = got[0]
    assert raw == compare_store.normalize(after)
    assert opts["previous"] == compare_store.normalize(before)
    assert opts[mode] and opts["refresh"] and not opts["motion"]
    other = [name for name in ("locality", "contest", "veto", "stable", "results") if name != mode]
    assert not any(opts[k] for k in other)
    for extra in ("--motion", "--transition", *("--" + k for k in other), str(after)):
        monkeypatch.setattr(sys, "argv", args + [extra])
        with pytest.raises(SystemExit):
            classify_screen.main()
    for k in other:
        with pytest.raises(ValueError):
            compare_lazy.OneAtATime(None, mapped=True, **{mode: True, k: True})
    engine = compare_lazy.OneAtATime(None, mapped=True, **{mode: True})
    assert engine.edge_policy is policy
    frames, seen = [raw, opts["previous"]], []
    engine.previous = lambda i: frames[1 - i]
    monkeypatch.setattr(engine, "ask", lambda *a, **kw: dict(reviewed=False))
    monkeypatch.setattr(policy, "observe", lambda raw, prev: seen.append((raw, prev())) or {})
    monkeypatch.setattr(engine, "complete", lambda *a, **kw: {})
    list(engine.evaluate(frames.__getitem__, 2, True, windowed=True))
    assert seen == [tuple(frames), tuple(reversed(frames))]


def test_locality_cache_settings_and_report(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    monkeypatch.setattr(review_locality.locality_gate, "signature", lambda: "a" * 64)
    monkeypatch.setattr(review_locality.locality_state, "signature", lambda: "b" * 64, raising=False)
    fields = dict(vicinity_box=[.1,.1,.3,.2], vicinity_change=.02, outside_change=.40,
                  scene_kind="control", scene_stay=.05, local_stay=.88)
    def infer(raw, *args, **kw):
        return result(change_status="paired", motion_kind="stay", motion_stay=.64, **(fields if kw["locality"] else {}))
    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    def run(prev, **kw):
        return classify_screen.classify(tmp_path, lambda: b"current", previous=prev, **kw)
    assert not run(b"before", motion=True)["cache_hit"]
    assert not run(b"before", locality=True)["cache_hit"]
    cached = run(b"before", locality=True)
    assert cached["cache_hit"] and all(cached[k] == v for k, v in fields.items())
    assert not run(b"other", locality=True)["cache_hit"]
    assert not run(b"before", locality=True, refresh=True)["cache_hit"]
    assert semantic_cache.identity("locality") != semantic_cache.identity("motion")
    assert compare_models.dependencies(["motion", "locality"]) == list(compare_models.PAIR)
    params = compare_run.entry("locality", 1)["params"]
    for k in ("locality_sha256", "locality_gate_sha256", "locality_state_sha256", "motion_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    doc = dict(samples=[], models=[dict(id=m, rows=[]) for m in ("motion","locality")])
    header = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for key in (*fields, *review_motion.FIELDS):
        assert header.count(key) == 1


def test_contest_preserves_prior_fields_and_splits_cache_by_weights(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    monkeypatch.setattr(review_contest.contest_gate, "signature", lambda: "c" * 64)
    monkeypatch.setattr(review_contest.contest_state, "signature", lambda: "d" * 64)
    previous = dict(field_box=[.1,.1,.3,.2], vicinity_box=[.1,.1,.4,.3], change_status="paired")
    extras = dict(input_box=[.2,.2,.12,.1], field_change=.25, field_stay=.09, close_guard=True,
                  candidate_scores=dict(search=.3, modal=.02, banner=.04, page=.64))

    def infer(raw, *args, **kw):
        assert kw["locality"] != kw["contest"]
        return result(**previous, **(extras if kw["contest"] else {}))

    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    def run(prev, **kw):
        return classify_screen.classify(tmp_path, lambda: b"current", previous=prev, **kw)
    assert not run(b"before", locality=True)["cache_hit"]
    assert not run(b"before", contest=True)["cache_hit"]
    cached = run(b"before", contest=True)
    assert cached["cache_hit"] and all(cached[k] == v for k, v in (previous | extras).items())
    baseline = run(b"before", locality=True)
    assert baseline["cache_hit"] and not set(extras).intersection(baseline)
    assert not run(b"other", contest=True)["cache_hit"]
    assert not run(b"before", contest=True, refresh=True)["cache_hit"]
    monkeypatch.setattr(review_contest.contest_gate, "signature", lambda: "e" * 64)
    assert not run(b"before", contest=True)["cache_hit"]
    assert compare_models.dependencies(["locality", "contest"]) == list(compare_models.PAIR)
    params = compare_run.entry("contest", 1)["params"]
    for k in ("contest_sha256", "contest_gate_sha256", "contest_state_sha256", "locality_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    doc = dict(samples=[], models=[dict(id=m, rows=[]) for m in ("locality", "contest")])
    header = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for key in (*extras, *review_locality.FIELDS, "field_box"):
        assert header.count(key) == 1


def test_contest_counts_comparison_input_separately_from_prior_detector():
    row = dict(first="기타", label="기타", reviewed=False, confidence=.8, ms=45.,
               field_box=[.1,.2,.3,.1], result_box=None, focus_reason="skip",
               candidate_scores=dict(search=.3, modal=.02, banner=.04, page=.64),
               close_guard=True, input_box=[.2,.2,.1,.1])
    absent = dict(row, close_guard=False, input_box=None)
    unpaired = dict(absent, candidate_scores=None)
    stats = model_metrics.routing_stats([row, absent, unpaired])
    assert stats["field_count"] == 3 and stats["input_count"] == 1
    assert stats["ranked_count"] == 2 and stats["close_guard_count"] == 1


def test_veto_cache_and_exports_are_separate_from_contest(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    previous = dict(candidate_scores=dict(search=.5, modal=.1, banner=.2, page=.2),
                    input_box=[.2,.3,.1,.1], change_status="paired")
    extras = dict(exclusion_scores=dict(search=.1, modal=.9, banner=.81, page=.12),
                  excluded=["modal","banner"], result_score=.79)

    def infer(raw, *args, **kw):
        assert kw["veto"] != kw["contest"]
        return result(**previous, **(extras if kw["veto"] else {}))

    def run(prev, **kw):
        return classify_screen.classify(tmp_path, lambda: b"after", previous=prev, **kw)

    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    assert not run(b"before", contest=True)["cache_hit"]
    assert not run(b"before", veto=True)["cache_hit"]
    cached = run(b"before", veto=True)
    assert cached["cache_hit"] and all(cached[k] == v for k, v in (previous | extras).items())
    assert not set(extras).intersection(run(b"before", contest=True))
    assert not run(b"other", veto=True)["cache_hit"]
    assert not run(b"before", veto=True, refresh=True)["cache_hit"]
    assert compare_models.dependencies(["contest", "veto"]) == list(compare_models.PAIR)
    params = compare_run.entry("veto", 1)["params"]
    for k in ("veto_sha256", "veto_gate_sha256", "contest_gate_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    monkeypatch.setattr(review_veto.veto_gate, "signature", lambda: "e" * 64)
    assert not run(b"before", veto=True)["cache_hit"]
    doc = dict(samples=[], models=[dict(id=m, rows=[]) for m in ("contest", "veto")])
    header = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for key in (*extras, *review_contest.FIELDS):
        assert header.count(key) == 1


def test_veto_counts_actual_exclusions_once_per_screen_and_ignores_missing_scores():
    row = dict(first="기타", label="기타", reviewed=False, confidence=.8, ms=45.,
               excluded=["search", "banner"], result_score=.2)
    rows = [row, dict(row, excluded=["banner"], result_score=.8), dict(row, excluded=[], result_score=None)]
    stats = model_metrics.routing_stats(rows)
    assert stats["excluded_search_count"] == 1 and stats["excluded_banner_count"] == 2
    assert stats["excluded_page_count"] == stats["excluded_modal_count"] == 0
    assert stats["exclusion_count"] == 2 and stats["result_score_mean"] == .5
    assert model_metrics.routing_stats(rows[-1:])["result_score_mean"] is None


def test_veto_replay_routes_to_the_new_policy():
    raw = screen()
    first = review_veto.primary(raw, vote, ocr=False)
    first.update(review_veto.observe(raw, lambda: screen(field=False)))
    row = review_veto.finish(first, lambda: dict(vote(second=True), edge=576))
    model_metrics.validate_route([row], .998, veto=True)
    with pytest.raises(ValueError):
        model_metrics.validate_route([dict(row, result_score=float("nan"))], .998, veto=True)


@pytest.mark.parametrize("mode, policy, ready", [
    ("veto", review_veto, False), ("stable", review_stable, True), ("results", review_results, True),
])
def test_ocr_warmup_failure_isolated_to_legacy_policies(mode, policy, ready, monkeypatch):
    from types import SimpleNamespace

    def load(engine, key, **kw):
        engine.active = key
        engine.probe = SimpleNamespace(_sample=lambda **kw: None, observe_helper=lambda _: None)

    monkeypatch.setattr(compare_lazy.review_banner, "warmup", lambda: (133., False))
    monkeypatch.setattr(compare_lazy.OneAtATime, "load", load)
    monkeypatch.setattr(compare_lazy.OneAtATime, "_account", lambda *a: None)
    monkeypatch.setattr(policy, "primary", lambda raw, query, observe, *, ocr: (raw, ocr))
    with compare_lazy.session(mapped=True, **{mode:True}) as engine:
        assert engine.ocr_ready is ready and engine.ocr_prepare_ms == 133.
        for raw in (b"one", b"two"):
            assert engine.ask(compare_lazy.FOUR, None, {}, raw=raw) == (raw, ready)


def test_stable_cache_includes_new_evidence_and_ocr_policy(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    fields = dict(rivalry_score=.3, rivalry_applied=False, task_before_guard="기타", task_keep_score=.87,
                  task_protected=True, ocr_attempts=2, ocr_recovered=True)

    def infer(raw, *args, **kw):
        assert kw["veto"] != kw["stable"]
        return result(change_status="paired", result_score=.34, **(fields if kw["stable"] else {}))

    def run(**kw):
        return classify_screen.classify(tmp_path, lambda: b"after", previous=b"before", **kw)

    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    assert not run(veto=True)["cache_hit"]
    assert not run(stable=True)["cache_hit"]
    cached = run(stable=True)
    assert cached["cache_hit"] and cached["result_score"] == .34
    assert all(cached[k] == v for k, v in fields.items())
    assert not set(fields).intersection(run(veto=True))
    params = compare_run.entry("stable", 1)["params"]
    assert params["ocr_timeout_ms"] == 4250
    for k in ("stable_sha256", "stable_gate_sha256", "stable_ocr_sha256", "veto_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    assert compare_models.dependencies(["veto", "stable"]) == list(compare_models.PAIR)
    doc = dict(samples=[], models=[dict(id=m, rows=[]) for m in ("veto", "stable")])
    header = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for key in (*fields, *review_veto.FIELDS):
        assert header.count(key) == 1
    current = review_stable.settings()
    monkeypatch.setattr(review_stable, "settings", lambda: dict(current, stable_ocr_sha256="e"*64))
    assert not run(stable=True)["cache_hit"]


def test_stable_stats_separate_completed_retries_from_missing_ocr():
    row = dict(first="기타", label="기타", reviewed=False, confidence=.8, ms=45.,
               rivalry_score=0., rivalry_applied=True, task_protected=False,
               ocr_attempts=2, ocr_recovered=True, banner_signal="none")
    other = dict(row, rivalry_applied=False, ocr_recovered=False, banner_signal="unavailable")
    stats = model_metrics.routing_stats([row, dict(other, task_protected=True),
                                         dict(other, ocr_attempts=0, rivalry_score=None)])
    assert stats["rivalry_count"] == 2 and stats["rivalry_applied_count"] == 1
    assert stats["task_protected_count"] == stats["ocr_recovered_count"] == 1
    assert stats["ocr_retry_count"] == stats["ocr_missing_count"] == 2


def test_stable_route_validates_real_scores_and_rejects_legacy_ocr_reader():
    raw = screen()
    first = review_stable.primary(raw, vote, ocr=False)
    first.update(review_stable.observe(raw, lambda: screen(field=False)))
    row = review_stable.finish(first, lambda: dict(vote(second=True), edge=576))
    model_metrics.validate_route([row], .998, stable=True)
    with pytest.raises(ValueError):
        model_metrics.validate_route([dict(row, ocr_attempts=3)], .998, stable=True)
    params = compare_run.entry("stable", 1)["params"]
    legacy = "a8ed38a21d1d76d949e85edd6fc12be57956c2a4a9e9105893f60176fef99617"
    model = dict(id="stable", status="complete", params=dict(params, semantic_policy_sha256=legacy),
                 rows=[dict(row, id="001", label=row["predicted"], ms=50., peak_mib=42.)])
    with pytest.raises(ValueError, match="기록한 재검토 기준"):
        model_metrics._paired(dict(models=[model], count=1, status="complete"))

def test_results_cache_and_exports_keep_diagnostics_private(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    fields = dict(result_kind="popular", kind_scores=dict(results=.1, popular=.8, none=.1, empty=0),
                  list_error_score=.91, before_list="목록", list_changed=True)
    internal = dict(before_list_detail={"work":"private"}, list_features=[.5])

    def infer(raw, *args, **kw):
        assert kw["stable"] != kw["results"]
        return result(change_status="paired", ocr_attempts=1, **(fields | internal if kw["results"] else {}))

    def run(prev, **kw):
        return classify_screen.classify(tmp_path, lambda:b"after", previous=prev, **kw)
    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    assert not run(b"before", stable=True)["cache_hit"]
    fresh = run(b"before", results=True)
    cached = run(b"before", results=True)
    assert cached["cache_hit"] and not fresh["cache_hit"]
    assert not run(b"different", results=True)["cache_hit"]
    assert not run(b"before", results=True, refresh=True)["cache_hit"]
    assert not set(fields).intersection(run(b"before", stable=True))
    params = compare_run.entry("results", 1)["params"]
    for k in ("results_sha256", "results_gate_sha256", "stable_gate_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    assert params["window_target_ms"] == 5000 and params["window_max_reviews"] == 3
    assert params["policy"] == "qwen-results-v1"
    assert compare_models.dependencies(["stable", "results"]) == list(compare_models.PAIR)
    row = dict(id="001", label="기타", predicted="기타", error=None, first="목록", confidence=.7,
               ms=25., peak_mib=10., reviewed=False, first_ms=25., review_ms=None, first_error=None,
               review_error=None, **fields, **internal)
    sample = dict(id="001", label="기타", host="", note="")
    doc = dict(id="demo", created="", title="test", count=1, status="complete", params={}, protocol="",
               samples=[sample], models=[dict(id="results", rows=[row], done=1, params=params)])
    header = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for k in (*fields, *review_stable.FIELDS):
        assert header.count(k) == 1
    assert not set(header).intersection(internal)
    exported = compare_store.expose(doc)["samples"][0]["predictions"]["results"]
    for view in (fresh, cached, exported, next(model_metrics._predictions([row]))):
        assert all(view[k] == v for k, v in fields.items())
        assert not set(internal).intersection(view)
    monkeypatch.setattr(review_results, "settings", lambda: dict(params, results_gate_sha256="d"*64))
    assert not run(b"before", results=True)["cache_hit"]


def test_results_correction_counts_reference_the_preceding_stage():
    row = dict(label="기타", predicted="기타", first="기타", confidence=.75, ms=10., reviewed=False,
               before_list="목록", result_kind="popular", list_changed=True)
    stats = model_metrics.routing_stats([row, dict(row, label="목록", result_kind="none"),
                                         dict(row, before_list="기타", list_changed=False, result_kind="inactive")])
    assert stats["list_changed_count"] == 2 and stats["list_fixed_count"] == stats["list_lost_count"] == 1
    assert stats["result_popular_count"] == stats["result_none_count"] == stats["result_inactive_count"] == 1
    assert stats["result_empty_count"] == stats["result_results_count"] == 0


@pytest.mark.parametrize("mode,policy", [("stable", review_stable), ("results", review_results)])
def test_results_batch_uses_its_own_flush_and_rejects_four_requests(mode, policy, monkeypatch):
    engine = compare_lazy.OneAtATime(None, mapped=True, **{mode:True})
    monkeypatch.setattr(engine, "ask", lambda *a,**kw:dict(reviewed=True))
    monkeypatch.setattr(policy, "observe", lambda raw,prev:{})
    monkeypatch.setattr(engine, "complete", lambda first,body,costs,*a,**kw: dict(first, **costs))
    calls = []
    def make_flush(key, limit):
        def flush(count, age, recent, last_review):
            calls.append(key)
            return count >= limit, count >= limit and limit == 2
        return flush
    monkeypatch.setattr(review_results, "flush", make_flush("results",2))
    monkeypatch.setattr(compare_lazy.review_banner, "flush", make_flush("stable",3))
    rows = [x for i,x in engine.evaluate(lambda i:bytes([i]), 4, True, windowed=True)]
    assert calls == [mode]*3
    assert [x["review_batch_end"] for x in rows] == ([2,2,4,4] if mode=="results" else [3,3,3,4])
    assert bool(rows[0].get("wait_guard")) == (mode=="results")
    model_metrics._handover_indices(rows, mode)
    with pytest.raises(ValueError,match="교체 구간"):
        model_metrics._handover_indices([dict(x, review_batch_end=4) for x in rows],mode)
