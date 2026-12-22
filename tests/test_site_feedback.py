"""No network, native Vision, Qwen or user library required."""

import hashlib
import io
import json
import sqlite3
import threading

import numpy as np
import pytest
from fastapi.testclient import TestClient

import screen_search as base
import server
import site_experiments as tracking
import site_feedback as api
import site_review
import site_training as ml
import site_tuning as tuning
import site_validation as validation

URL = "/api/sites"
A, B, C = base.LABELS[:3]


def reserve(monkeypatch, idx, example, label):
    path = base.MODEL.parent / "check.npz"
    n = validation.MIN_SIZE + 2
    np.savez_compressed(
        path,
        signature=ml.signature(idx),
        x=np.tile(ml.project(idx, example), (n, 1)),
        scores=np.tile(idx.predict(example).values, (n, 1)),
        y=[label] * n,
        q=[label] * n,
        digest=[hashlib.sha256(f"held-{i}".encode()).hexdigest() for i in range(n)],
        domain=[f"{i}.test" for i in range(n)],
        final=[f"{i}.test" for i in range(n)],
        labels=base.LABELS,
    )
    monkeypatch.setattr(validation, "DATASET", path)
    monkeypatch.setattr(
        validation, "SHA", hashlib.sha256(path.read_bytes()).hexdigest()
    )


@pytest.fixture
def examples(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DATA", tmp_path / "db")
    monkeypatch.setenv("FRAMEPICK_AI", "off")
    monkeypatch.setattr(base, "available", lambda: True)
    # Synthetic feature blocks and one screen in each class.
    n = len(base.LABELS)
    xs = [
        {
            "visual": x,
            "layout": x,
            "text": {"some": 1, "text": i},
            "structure": {"button": 1},
        }
        for i, x in enumerate(np.eye(n, dtype=np.float32))
    ]
    labels = np.arange(n)
    state = base.channels(xs)
    weights = np.array([0.65, 0.05, 0.1, 0.2], np.float32)
    coef, bias = base.fit(
        base.kernel(base.sim_matrix(state), weights), labels, ml.REGULARIZATION
    )
    items = [
        {"id": f"{i:016x}", "title": str(i), "category": v}
        for i, v in enumerate(base.LABELS)
    ]
    f = tmp_path / "public.npz"
    np.savez(
        f,
        **state,
        version=base.VERSION,
        weights=weights,
        threshold=0.15,
        boost=0.15,
        prior=np.eye(n),
        blend=0,
        coef=coef,
        offset=bias,
        classes=base.LABELS,
        y=labels,
        items=json.dumps(items),
    )
    monkeypatch.setattr(base, "MODEL", f)
    idx = base.index()
    reserve(monkeypatch, idx, xs[-1], len(xs) - 1)
    with np.load(validation.DATASET, allow_pickle=False) as data:
        search = dict(data)
    size = len(search["y"])
    search.update(
        digest=[hashlib.sha256(f"tune-{i}".encode()).hexdigest() for i in range(size)],
        domain=[f"{i}.search" for i in range(size)],
        final=[f"{i}.search" for i in range(size)],
    )
    data_path = tmp_path / "tuning.npz"
    np.savez_compressed(data_path, **search)
    monkeypatch.setattr(tuning, "DATASET", data_path)
    monkeypatch.setattr(
        tuning, "SHA", hashlib.sha256(data_path.read_bytes()).hexdigest()
    )
    monkeypatch.setattr(tuning, "TRIALS", 3)

    def classify(*args):
        prediction = idx.predict(xs[0])
        prediction.index = idx
        prediction.features = xs[0]
        return prediction

    monkeypatch.setattr(base, "classify", classify)
    monkeypatch.setattr(
        ml, "from_image", lambda index, _raw: ml.encode(ml.project(index, xs[0]))
    )
    monkeypatch.setattr(
        site_review,
        "browser",
        lambda *_: (
            {
                "title": "test",
                "timings": {},
                "warning": "",
                "evidence": {"samples": ["PRIVATE"]},
            },
            b"old",
        ),
    )
    return idx, xs


@pytest.fixture
def client(examples):
    with TestClient(server.app, headers={"x-framepick": "local"}) as c:
        yield c


def add(image=b"old", category=A, status="done"):
    with server.db() as c:
        return c.execute(
            """INSERT INTO web_runs(url,device,full,hasParams,expectText,created,status,stage,title,result,image)
                VALUES ('https://example.org','desktop',0,0,'','2026-01-01',?,'','demo',?,?)""",
            (status, json.dumps({"category": category}), image),
        ).lastrowid


def edit(client, i, category, code=200, **options):
    r = client.post(f"{URL}/{i}/correction", json={"category": category, **options})
    assert r.status_code == code, r.text
    return r.json()


def train(client, state, action="fit", code=200):
    r = client.post(f"{URL}/training/{action}", json={"revision": state["revision"]})
    assert r.status_code == code, r.text
    return r.json()


def predict():
    d = site_review.Target(url="https://example.org", learnedOnly=True)
    result, _ = site_review.analyze(d, threading.Event(), lambda _: None)
    assert "PRIVATE" not in json.dumps(result) and "vector" not in result
    return result


def test_retrain_predict_undo_restart_and_no_mutation(client, examples):
    idx, _ = examples
    frozen = base.MODEL.read_bytes()
    i = add()
    before = predict()
    assert before["category"] == A and before["trainingCount"] == 0
    state = edit(client, i, B)
    assert state["dirty"] and state["active"] == 0 and predict()["category"] == A
    assert edit(client, i, B) == state
    fitted = train(client, state)
    assert fitted["active"] == 1 and not fitted["dirty"]
    train(client, state, code=409)
    with server.db() as c:
        api.init(c)
    assert api.active(idx)[1] == 1
    after = predict()
    assert after["category"] == B and after["trainingCount"] == 1
    assert after["learning"]["neighbors"] == before["learning"]["neighbors"]
    assert base.MODEL.read_bytes() == frozen
    detail = client.get(f"{URL}/{i}").json()
    assert detail["result"]["category"] == A
    assert detail["correction"] == {"category": B, "applied": True}
    reverted = train(client, fitted, "reset")
    assert reverted["dirty"] and not reverted["active"]
    assert predict()["category"] == A
    train(client, reverted)
    assert edit(client, i, None)["changes"] == []
    assert predict()["category"] == A


def test_duplicate_screenshot_edits_delete_and_cascade(client):
    i, j, k = add(), add(), add(b"different")
    active = train(client, edit(client, i, B))
    assert edit(client, j, B) == active
    assert client.get(f"{URL}/{j}").json()["duplicateCorrection"] == {
        "id": i,
        "category": B,
        "applied": True,
    }
    edit(client, j, C, 409)
    edit(client, j, C, 409, replaceId=k)
    edit(client, i, None, 409, revision=0)
    edit(client, i, C, 409, revision=0)
    s = edit(client, j, C, replaceId=i, revision=active["revision"])
    assert len(s["changes"]) == 1 and s["changes"][0]["id"] == j
    assert client.get(f"{URL}/{i}").json()["correction"] is None
    train(client, s)
    s = edit(client, k, C)
    assert s["active"] == 1 and s["dirty"]
    assert train(client, s)["active"] == 2
    s = edit(client, j, B)
    assert not s["active"] and len(s["changes"]) == 2
    train(client, s)
    assert client.post(f"{URL}/{j}/delete").status_code == 200
    s = client.get(URL + "/training/state").json()
    assert s["active"] == 0 and s["dirty"] and len(s["changes"]) == 1
    assert s["changes"][0]["id"] == k
    with server.db() as c:
        assert not c.execute(
            "SELECT * FROM web_vectors WHERE run_id=?", (j,)
        ).fetchone()
        assert c.execute("SELECT payload FROM web_training").fetchone()[0] is None


def test_invalid_requests_and_state(client):
    train(client, {"revision": 0}, code=409)
    i = add()
    for label in [A, "INVALID", 123, []]:
        edit(client, i, label, 422)
    edit(client, add(status="queued"), C, 409)
    edit(client, add(category=None), B, 409)
    edit(client, 999, B, 404)
    assert (
        client.post(
            f"{URL}/{i}/correction",
            headers={"x-framepick": "other"},
            json={"category": B},
        ).status_code
        == 403
    )
    assert not client.get(URL + "/training/state").json()["changes"]


def test_failed_retrain_preserves_last_model(client, monkeypatch):
    i = add()
    train(client, edit(client, i, B))
    pending = edit(client, add(b"new"), C)

    def fail(*_):
        raise ValueError("not public")

    monkeypatch.setattr(ml, "train", fail)
    result = train(client, pending, code=422)
    assert "not public" not in str(result)
    assert predict()["category"] == B
    assert client.get(URL + "/training/state").json() == pending


def test_concurrent_edit_aborts_outdated_publish(client, monkeypatch):
    i = add()
    s = edit(client, i, B)
    original = ml.train

    def race(*args):
        train(client, s, code=409)
        assert client.get(URL + "/training/state").json()["busy"]
        edit(client, i, C)
        return original(*args)

    monkeypatch.setattr(ml, "train", race)
    train(client, s, code=409)
    assert predict()["trainingCount"] == 0
    state = client.get(URL + "/training/state").json()
    assert not state["busy"] and state["changes"][0]["category"] == C


def test_projection_and_weighted_solution(examples):
    idx, xs = examples
    x = np.stack([ml.project(idx, x) for x in xs])
    gram = base.kernel(base.sim_matrix(idx.state), idx.state["weights"])
    np.testing.assert_allclose(x @ x.T, gram, atol=1e-6)
    raw = ml.encode(x[0])
    sig = hashlib.sha256(b"new").hexdigest()
    payload = ml.train(idx, {sig: (B, raw)})
    full = np.vstack([x] + [x[0]] * ml.CORRECTION_WEIGHT)
    y = np.r_[idx.state["y"], [1] * ml.CORRECTION_WEIGHT]
    coef, bias = base.fit(full @ full.T, y, ml.REGULARIZATION)
    with np.load(io.BytesIO(payload), allow_pickle=False) as data:
        np.testing.assert_allclose(
            x @ data["weights"] + data["bias"], x @ full.T @ coef + bias, atol=1e-6
        )
        assert data["count"] == len(x) + 1
    replaced = ml.train(idx, {idx.items[0]["id"] + "a" * 48: (B, raw)})
    p = base.classify()
    assert ml.apply(p, x[0], replaced).count == len(x)


@pytest.mark.parametrize("corrupt", ["signature", "payload"])
def test_incompatible_private_model_can_be_repaired(client, corrupt):
    i = add()
    train(client, edit(client, i, B))
    with server.db() as c:
        if corrupt == "signature":
            c.execute("UPDATE web_training SET signature='obsolete'")
        else:
            c.execute("UPDATE web_training SET payload=?", (b"truncated",))
    info = client.get(URL + "/training/state").json()
    detail = client.get(f"{URL}/{i}").json()
    assert info["active"] == 0 and info["dirty"]
    assert not detail["correction"]["applied"]
    assert predict()["category"] == A
    assert train(client, info)["active"] == 1 and predict()["category"] == B


def test_new_vectors_do_not_require_recapturing_or_ocr(client, examples, monkeypatch):
    idx, xs = examples
    i = add()
    with server.db() as c:
        api.save_vector(c, i, (ml.signature(idx), ml.encode(ml.project(idx, xs[0]))))
    monkeypatch.setattr(
        ml, "from_image", lambda *_: pytest.fail("unexpected image read")
    )
    train(client, edit(client, i, B))
    assert predict()["category"] == B
    assert client.post(f"{URL}/{i}/delete").status_code == 200
    assert not api.active(idx)[1]


def test_optional_vector_error_preserves_completed_run(client, monkeypatch):
    def fail(*_):
        raise sqlite3.OperationalError("no vector")

    monkeypatch.setattr(api, "save_vector", fail)
    i = add(status="queued")
    site_review.work(
        i,
        site_review.Target(url="https://example.org", learnedOnly=True),
        threading.Event(),
    )
    r = client.get(f"{URL}/{i}").json()
    assert r["status"] == "done"
    assert "특징" in r["result"]["warning"]
    assert client.get(f"{URL}/{i}/image").content == b"old"
    j = add(status="running")
    assert client.post(f"{URL}/{j}/cancel").json()["status"] == "canceled"


def test_rejected_trial_keeps_live_personalized_bytes(client, examples, monkeypatch):
    idx, xs = examples
    # The first correction improves a separate validation set with the same
    # feature projection. Conflicting pending examples then degrade it.
    reserve(monkeypatch, idx, xs[0], 1)
    first = add()
    state = train(client, edit(client, first, B))
    current, active = api.active(idx)
    assert active == 1 and current and predict()["category"] == B
    initial = state["experiments"][0]
    assert initial["decision"] == "accepted" and initial["before"] < initial["after"]
    for i in range(4):
        state = edit(client, add(f"conflict-{i}".encode()), C)
    final = train(client, state)
    trial = final["experiments"][0]
    assert trial["decision"] == "rejected" and trial["after"] < trial["before"]
    assert (
        trial["baseline"] == initial["candidate"]
        and trial["candidate"] != trial["baseline"]
    )
    assert api.active(idx) == (current, 1) and predict()["category"] == B
    assert final["active"] == 1 and final["dirty"] and len(final["changes"]) == 5
    assert final["changes"] == state["changes"]
    assert client.get(f"{URL}/{first}").json()["correction"]["applied"]
    assert client.get(URL + "/training/state").json() == final
    for entry, expected in [(trial, "kept_current"), (initial, "applied")]:
        run = tracking.client_for(server.DATA).get_run(entry["runId"])
        assert (
            run.info.status == "FINISHED" and run.data.tags["publication"] == expected
        )
        assert run.data.metrics["candidate_accuracy"] == entry["after"] / entry["size"]
        assert run.data.params["candidate_model"] == entry["candidate"]
        assert "example.org" not in str(run.data) and "PRIVATE" not in str(run.data)
    train(client, state, code=409)


@pytest.mark.parametrize(
    ("scores", "decision"),
    [
        ((20, 20, 0), "accepted"),
        ((21, 20, 1), "accepted"),
        ((19, 22, 0), "rejected"),
        ((23, 19, 2), "rejected"),
    ],
)
def test_gate_checks_both_modes(examples, monkeypatch, scores, decision):
    idx, _ = examples
    monkeypatch.setattr(
        validation,
        "scores",
        lambda _idx, _d, _mask, p: (20, 20, 2) if p is None else scores,
    )
    trial = validation.compare(idx, None, b"candidate", {}, [])
    assert trial["decision"] == decision


def test_validation_excludes_duplicate_and_redirected_domains(examples):
    idx, _ = examples
    data = validation.corpus(idx)
    trial = validation.compare(
        idx, None, None, {data["digest"][2]: None}, ["https://www.4.test/a"]
    )
    assert trial["size"] == len(data["y"]) - 2
    with pytest.raises(validation.Unavailable):
        validation.compare(
            idx, None, None, {}, [f"https://{x}.test/" for x in range(5)]
        )


@pytest.mark.parametrize("failure", ["missing", "corrupt", "tracking", "closing"])
def test_guard_fails_closed(client, examples, monkeypatch, failure):
    idx, _ = examples
    train(client, edit(client, add(), B))
    current = api.active(idx)
    state = edit(client, add(b"pending"), C)

    def broken(*_args, **_kwargs):
        raise RuntimeError("PRIVATE")

    if failure == "tracking":
        monkeypatch.setattr(tracking, "record", broken)
    elif failure == "closing":
        monkeypatch.setattr(
            type(tracking.client_for(server.DATA)), "set_terminated", broken
        )
    elif failure == "missing":
        validation.DATASET.unlink()
    else:
        validation.DATASET.write_bytes(b"invalid")
    response = train(
        client, state, code=503 if failure in ("tracking", "closing") else 422
    )
    assert "PRIVATE" not in str(response)
    result = client.get(URL + "/training/state").json()
    assert (
        result["revision"] == state["revision"]
        and result["changes"] == state["changes"]
    )
    assert not result["busy"] and result["experiments"] == state["experiments"]
    assert result["validationReady"] == (failure in ("tracking", "closing"))
    assert api.active(idx) == current
    assert predict()["category"] == B


def test_redirect_is_excluded_when_training_from_saved_check(client):
    i = add()
    with server.db() as c:
        c.execute(
            "UPDATE web_runs SET result=? WHERE id=?",
            (
                json.dumps(
                    {"category": A, "finalUrl": "https://www.4.test/path?q=redacted"}
                ),
                i,
            ),
        )
    state = train(client, edit(client, i, B))
    assert state["experiments"][0]["size"] == validation.MIN_SIZE + 1


def test_publication_retry_uses_committed_run(client, monkeypatch):
    c = tracking.client_for(server.DATA)
    real = type(c).set_tag

    def broken(_client, _run, key, *_args, **_kwargs):
        assert key == "publication"
        raise RuntimeError("offline")

    with monkeypatch.context() as m:
        m.setattr(type(c), "set_tag", broken)
        state = train(client, edit(client, add(), B))
    r = state["experiments"][0]["runId"]
    assert type(c).set_tag is real and state["active"] == 1
    assert c.get_run(r).data.tags["publication"] == "pending"
    with server.db() as con:
        assert con.execute("SELECT run_id FROM web_publications").fetchone()[0] == r
        api.init(con)
        assert not con.execute("SELECT 1 FROM web_publications").fetchone()
    assert c.get_run(r).data.tags["publication"] == "applied"


def test_guard_missing_when_reference_file_wrong(client):
    validation.DATASET.write_bytes(b"broken")
    state = edit(client, add(), B)
    assert not state["validationReady"]
    train(client, state, code=422)
    assert not client.get(URL + "/training/state").json()["experiments"]


def test_effective_class_weights_limit_repeated_edits():
    params = {"balance": 1.0, "decay": 1.0, "correction_weight": 2.0}
    labels = np.array([0] * 20 + [1] + [0] * 4 + [1])
    weights, groups = ml.sample_weights(labels, 21, params)
    assert weights[20] == 2.0 and 0.5 <= weights[0] < 1
    assert weights[21:25].sum() == pytest.approx(2 * weights[0])
    assert weights[-1] == pytest.approx(2 * weights[20])
    assert groups[0]["corrections"] == 4 and groups[1]["base"] == 1
    assert groups[0]["feedbackWeight"] == pytest.approx(weights[21])
    assert groups[2]["base"] == groups[2]["corrections"] == 0
    assert groups[2]["classWeight"] == 1


def test_objective_gives_small_classes_equal_macro_weight():
    # A majority-only classifier has higher accuracy but lower balanced accuracy.
    y = np.array([0] * 9 + [1])
    majority = np.zeros(10, dtype=int)
    more_even = np.array([0] * 6 + [1] * 4)
    score = tuning.evaluate(y, majority, more_even)
    assert score["accuracy"] == 0.9 and score["localAccuracy"] == 0.7
    assert score["balancedAccuracy"] == 0.5
    assert score["localBalancedAccuracy"] == pytest.approx(5 / 6)
    assert score["score"] == pytest.approx(
        0.4 * 0.5 + 0.3 * 0.9 + 0.2 * 5 / 6 + 0.1 * 0.7
    )


def test_optuna_repeats_and_ignores_validation_labels(examples, monkeypatch):
    idx, xs = examples
    samples = {"own": (C, ml.encode(ml.project(idx, xs[0])))}
    monkeypatch.setattr(tuning, "TRIALS", 15)
    selection, history = tuning.optimize(idx, samples, ["https://3.search"])
    # Change the adoption set entirely. No trial, score or choice may change.
    reserve(monkeypatch, idx, xs[2], 0)
    other, new_history = tuning.optimize(idx, samples, ["https://3.search"])
    assert new_history == history and len(history) == 15
    assert selection["bestTrial"] == other["bestTrial"]
    assert selection["score"] == max(r["score"] for r in history)
    assert selection["size"] == validation.MIN_SIZE + 1
    assert selection["params"] == history[selection["bestTrial"]]["params"]
    assert all(0 < r["params"]["balance"] <= 1 for r in history)


@pytest.mark.parametrize("kind", ["domain", "digest", "integrity", "short"])
def test_tuning_fails_closed_on_overlap_or_bad_search_data(
    client, examples, monkeypatch, kind
):
    idx, _ = examples
    train(client, edit(client, add(), B))
    old = api.active(idx)
    pending = edit(client, add(b"new"), C)
    with np.load(tuning.DATASET, allow_pickle=False) as archive:
        data = dict(archive)
    if kind == "domain":
        data["final"][0] = validation.corpus(idx)["domain"][0]
    elif kind == "digest":
        data["digest"][0] = validation.corpus(idx)["digest"][0]
    elif kind == "short":
        data["domain"] = np.array(["example.org"] * len(data["y"]))
    if kind == "integrity":
        tuning.DATASET.write_bytes(b"bad")
    else:
        np.savez_compressed(tuning.DATASET, **data)
        monkeypatch.setattr(
            tuning, "SHA", hashlib.sha256(tuning.DATASET.read_bytes()).hexdigest()
        )
    train(client, pending, code=422)
    assert api.active(idx) == old
    state = client.get(URL + "/training/state").json()
    assert state["changes"] == pending["changes"]
    assert state["experiments"] == pending["experiments"]


def test_trial_history_and_selected_params_in_mlflow(client):
    entry = train(client, edit(client, add(), B))["experiments"][0]
    s = entry["tuning"]
    tracker = tracking.client_for(server.DATA)
    run = tracker.get_run(entry["runId"])
    steps = tracker.get_metric_history(entry["runId"], "search_score")
    assert {m.step for m in steps} == set(range(s["trials"]))
    assert run.data.metrics["best_score"] == max(m.value for m in steps) == s["score"]
    assert run.data.params["search_id"] == s["searchId"] != entry["validationId"]
    for key, value in s["params"].items():
        assert float(run.data.params[key]) == value
    assert "PRIVATE" not in str(s) and "example.org" not in str(run.data)


@pytest.mark.parametrize("missing", ["optuna", "mlflow"])
def test_fit_availability_checks_local_tools(client, monkeypatch, missing):
    find = tuning.find_spec
    monkeypatch.setattr(
        tuning, "find_spec", lambda name: None if name == missing else find(name)
    )
    assert not client.get(URL + "/training/state").json()["validationReady"]


def test_redirect_groups_are_indivisible_and_deterministic():
    # Three domains joined by two independent redirects must move together.
    start = np.array(["a", "b", "c", "e", "f", "g", "h", "i", "j", "k"])
    end = np.array(["x", "c", "x", "e", "f", "g", "h", "i", "j", "k"])
    truth = np.arange(10)
    folds = tuning.partitions(start, end, truth)
    assert folds[0] == folds[1] == folds[2]
    assert set(folds) == set(range(5))
    assert np.array_equal(folds, tuning.partitions(start, end, truth))
    for f in range(5):
        held = set(start[folds == f]) | set(end[folds == f])
        assert not held.intersection(set(start[folds != f]) | set(end[folds != f]))
    with pytest.raises(validation.Unavailable):
        tuning.partitions(start[:5], end[:5], truth[:5])


def test_each_fold_excludes_its_reference_labels_and_answers(examples):
    idx, xs = examples
    samples = {"user": (B, ml.encode(ml.project(idx, xs[0])))}
    fixed = ml.dataset(idx, samples)
    ref = tuning.reference(idx, samples, [])
    # Distinct labels and row values let the test detect off-by-one slicing.
    n = len(ref["y"])
    ref["y"] = np.arange(n) % len(base.LABELS)
    ref["q"] = (ref["y"] + 1) % len(base.LABELS)
    ref["x"] = np.stack(
        [ml.project(idx, xs[i]) * float(1 + j / n) for j, i in enumerate(ref["y"])]
    )
    folds = tuning.partitions(ref["domain"], ref["final"], ref["y"])

    def split(ref):
        x, y, _ = ml.augment(*fixed, (ref["x"], ref["y"], ref["q"]))
        return list(tuning.split_matrices(idx, x, y, fixed[2], ref, folds))

    held = []
    for index, (left, gram, cross, labels, kept, prior) in enumerate(split(ref)):
        held.extend(left.tolist())
        keep = folds != index
        train_x, train_y, k = ml.augment(
            *fixed, (ref["x"][keep], ref["y"][keep], ref["q"][keep])
        )
        assert k == kept and len(labels) == kept + 1
        np.testing.assert_array_equal(train_y, labels)
        np.testing.assert_allclose(gram, train_x @ train_x.T, atol=1e-5)
        np.testing.assert_allclose(cross, ref["x"][left] @ train_x.T, atol=1e-5)
        perturbed = {k: v.copy() for k, v in ref.items()}
        perturbed["q"][left] = 0
        perturbed["y"][left] = 1
        perturbed["x"][left] *= 2
        changed = split(perturbed)[index]
        np.testing.assert_array_equal(prior, changed[-1])
        np.testing.assert_array_equal(labels, changed[3])
        np.testing.assert_array_equal(gram, changed[1])
    assert sorted(held) == list(range(n))


def test_margin_tapers_the_same_calibrated_vote_in_replay_and_live(examples):
    idx, _ = examples
    n = len(base.LABELS)
    original = idx.state["prior"].copy()
    posterior = ml.calibrate(idx, np.array([2, 2]), np.array([1, 1]))
    np.testing.assert_allclose(posterior.sum(axis=1), 1)
    np.testing.assert_allclose(original, idx.state["prior"])
    assert posterior[1, 2] == pytest.approx(2 / (ml.PRIOR_SUPPORT + 2))
    assert np.array_equal(posterior[0], original[0])
    policy = (posterior, 0.15)
    values = np.zeros((3, n))
    values[:, 0] = [0.005, 0.14, 0.15]
    predictions = [ml.prediction(idx, row, [], policy) for row in values]
    assert predictions[0].adjustment[1, 1] > predictions[1].adjustment[1, 1]
    assert [p.decisive for p in predictions] == [False, False, True]
    assert [p.combine(B) for p in predictions] == [B, A, A]
    auto, local, calls = validation.predictions(
        idx, values, np.ones(3, dtype=int), policy
    )
    assert list(auto) == [1, 0, 0] and list(local) == [0, 0, 0] and calls == 2
    assert ml.prediction(idx, values[1], []).combine(B) == B


def test_serialized_fusion_policy_and_oof_metrics(client, examples):
    idx, _ = examples
    state = train(client, edit(client, add(), B))
    entry = state["experiments"][0]
    t = entry["tuning"]
    assert len(t["folds"]) == 5 and sum(f["size"] for f in t["folds"]) == t["size"]
    for key, total in [("hits", "accuracy"), ("localHits", "localAccuracy")]:
        assert sum(f[key] for f in t["folds"]) / t["size"] == t[total]
    assert sum(f["calls"] for f in t["folds"]) == t["calls"]
    assert all(f["size"] + f["trainSize"] == t["size"] for f in t["folds"])
    payload, _ = api.active(idx)
    _, _, count, policy = ml.unpack(idx, payload, with_policy=True)
    assert count == len(idx.items) + 1 + t["size"]
    assert policy[1] == t["params"]["fusion_strength"]
    tracker = tracking.client_for(server.DATA)
    for f in t["folds"]:
        key = f"cv_{f['number']}_accuracy"
        steps = tracker.get_metric_history(entry["runId"], key)
        assert len(steps) == t["trials"]
        assert next(
            m for m in steps if m.step == t["bestTrial"]
        ).value == pytest.approx(f["hits"] / f["size"])


@pytest.mark.parametrize(
    "field,value",
    [
        ("strength", float("nan")),
        ("posterior", np.zeros((10, 10))),
        ("reference", 51),
        ("fusion_version", 999),
    ],
)
def test_bad_fusion_policy_is_not_used(client, examples, field, value):
    idx, _ = examples
    train(client, edit(client, add(), B))
    payload, _ = api.active(idx)
    with np.load(io.BytesIO(payload), allow_pickle=False) as archive:
        fields = dict(archive)
    fields[field] = value
    out = io.BytesIO()
    np.savez(out, **fields)
    with pytest.raises(ValueError):
        ml.unpack(idx, out.getvalue())


@pytest.mark.parametrize("by_digest", [False, True])
def test_exclude_transitive_aliases_from_tuning_and_gate(by_digest):
    n = validation.MIN_SIZE
    clean = [f"{i}.test" for i in range(n)]
    d = {
        "digest": ["first", "middle", "last", *clean],
        "domain": ["three.test", "two.test", "one.test", *clean],
        "final": ["four.test", "three.test", "two.test", *clean],
    }
    mask = validation.eligible(
        d,
        {"last": None} if by_digest else {},
        [] if by_digest else ["https://one.test/x"],
    )
    assert mask.tolist() == [False] * 3 + [True] * n
