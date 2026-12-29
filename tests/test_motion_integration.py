"""Exercise pair handling in both execution paths without launching any VLM."""
import csv
from contextlib import nullcontext
from io import StringIO
import sys

import pytest

import classify_screen
import compare_lazy
import compare_models
import compare_run
import compare_store
import model_metrics
import review_motion
import semantic_cache
from test_review_pixel import screen, vote
from test_semantic_cache import result


def test_motion_cli_uses_matching_before_and_rejects_ambiguous_sequences(tmp_path, monkeypatch):
    after, before = tmp_path/"after.jpg", tmp_path/"before.jpg"
    after.write_bytes(screen())
    before.write_bytes(screen(field=False))
    got = []

    def classify(data, load, **opts):
        got.append((load(), opts))
        return dict(error=None)

    monkeypatch.setattr(classify_screen, "classify", classify)
    args = ["classify", "--motion", "--before", str(before), "--refresh", str(after)]
    monkeypatch.setattr(sys, "argv", args)
    assert classify_screen.main() == 0
    assert got[0][0] == compare_store.normalize(after)
    assert got[0][1]["previous"] == compare_store.normalize(before)
    assert got[0][1]["motion"] and got[0][1]["refresh"] and not got[0][1]["transition"]
    for more in ("--transition", str(after), "--consensus"):
        monkeypatch.setattr(sys, "argv", args+[more])
        with pytest.raises(SystemExit):
            classify_screen.main()


def test_motion_batch_forwards_each_previous_frame_and_runs_one_policy(monkeypatch):
    seen = []
    engine = compare_lazy.OneAtATime(None, mapped=True, motion=True)
    assert engine.edge_policy is review_motion
    engine.previous = lambda i: bytes([i])
    monkeypatch.setattr(engine, "ask", lambda *a, **kw: dict(reviewed=False))
    monkeypatch.setattr(review_motion, "observe", lambda raw, before: seen.append((raw, before())) or {})
    monkeypatch.setattr(engine, "complete", lambda *a, **kw: {})
    # Bypass model accounting, but run the actual pre-review image loop.
    frames = [screen(), screen(field=False)]
    list(engine.evaluate(frames.__getitem__, 2, True, windowed=True))
    assert seen == [(frames[0], b"\x00"), (frames[1], b"\x01")]
    with pytest.raises(ValueError):
        compare_lazy.OneAtATime(None, mapped=True, motion=True, transition=True)


def test_motion_cache_isolated_by_policy_pair_and_refresh(tmp_path, monkeypatch):
    monkeypatch.setattr(classify_screen.vl_engine, "reserve_for_comparison", lambda _: nullcontext())
    calls = []

    def infer(raw, *args, **options):
        calls.append((options["motion"], options.get("previous")))
        return result(motion_kind="open", motion_open=.8, gate_override=False,
                      change_status="paired", prior_surface={"state_choice":"modal"})

    monkeypatch.setattr(classify_screen.compare_inference, "on_demand", infer)
    def run(previous, **kw):
        return classify_screen.classify(tmp_path, lambda:b"current", previous=previous, **kw)
    assert not run(b"prev", transition=True)["cache_hit"]
    assert not run(b"prev", motion=True)["cache_hit"]
    cached = run(b"prev", motion=True)
    assert cached["cache_hit"] and cached["motion_kind"] == "open" and cached["motion_open"] == .8
    assert cached["prior_surface"] == {"state_choice":"modal"}
    assert not run(b"other", motion=True)["cache_hit"]
    assert not run(b"prev", motion=True, refresh=True)["cache_hit"]
    assert calls == [(False,b"prev"),(True,b"prev"),(True,b"other"),(True,b"prev")]
    assert semantic_cache.identity("motion") != semantic_cache.identity("transition")


def test_motion_route_replay_and_metrics_include_all_five_scores():
    img = screen()
    first = review_motion.primary(img, vote, ocr=False)
    first.update(review_motion.observe(img, lambda:screen(field=False)))
    row = review_motion.finish(first, lambda:dict(vote(second=True),edge=576))
    model_metrics.validate_route([row], .998, motion=True)
    with pytest.raises(ValueError):
        model_metrics.validate_route([dict(row, motion_close=float("nan"))], .998, motion=True)
    stats = model_metrics.routing_stats([dict(row, label=row["predicted"], ms=120., wait_ms=0.)])
    assert stats["motion_" + row["motion_kind"] + "_count"] == 1
    assert stats["motion_deferred"] == int(row["gate_score"] is not None and not row["gate_override"])
    params = compare_run.entry(compare_models.MOTION,1)["params"]
    for k in ("motion_sha256", "motion_gate_sha256", "motion_state_sha256", "transition_sha256"):
        assert model_metrics._settings(params, model_metrics._WEIGHTS)[k] == params[k]
    assert compare_models.dependencies(["motion", "transition"]) == list(compare_models.PAIR)
    doc = dict(samples=[], models=[dict(id=m, rows=[]) for m in ("motion","transition")])
    fields = next(csv.reader(StringIO(compare_store.csv_output(doc).decode("utf-8-sig"))))
    for field in ("motion_open", "motion_stay", "motion_close", "motion_banner",
                  "motion_control", "motion_kind", "gate_score", "prior_surface"):
        assert fields.count(field) == 1
