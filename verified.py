"""Plan validation and bounded, cause-specific recovery for local functional QA."""

from copy import deepcopy
import json
import re
import time
from pathlib import Path

import functional as base
import plan_review as review
import journey_browser
import vl_engine
from qa_explore import ms

RUNNER = Path(__file__).parent / "audit/checked.mjs"
STRATEGY = {
    "literal": "목표 문장에서 조건 복원 후 재검증",
    "branch": "빠진 조작이나 조건을 지정해 재계획",
    "rebind": "화면에서 다른 대상 후보 재탐색",
    "settle": "화면 전환을 기다린 뒤 재확인",
    "keep": "목록 역할과 접근성 이름으로 재확인",
}
INSTRUCTION = """Use disabled|control name or enabled|control name ONLY for a request to check whether a button or input is disabled or enabled.
If zero results are expected AND an empty-state message should appear, use count|rows|0 AND text|the literal message. A quoted negative message is still visible.
Use text for visible button labels, not value. Use value only on a named editable input.
Do not turn result descriptions into extra clicks. Each typed value or cleared input is a separate fill. Select a custom tab or filter via click, and a native option via select."""
HINTS = dict(
    input="Fix the input values and actual editable IDs. Use fill with empty final part to clear.",
    sequence="Preserve the order and the exact number of actions. Do not click outputs.",
    target="Use the control explicitly named by the goal, not an adjacent or default control.",
    polarity="Distinguish missing results from a visible message. Review display vs absence.",
    expectation="Only assert requested literal results or states. Restore any missing expectation.",
    state="Use the exact state asked for, including disabled or enabled if applicable.",
    timing="Copy only explicitly requested delays, in seconds.",
    replan="Rebuild the plan using valid operations, actual ID and exact label. Use ID 0 for a future target.",
)


def proposal(address, goal, controls, hint=""):
    prompt = hint
    if not hint and re.search(r"\b(?:disabled|enabled)\b|활성", goal, re.I):
        prompt = INSTRUCTION + "\n"
    payload = base.request(goal, controls, prompt)
    answer = vl_engine._post(address, payload, timeout=65)
    raw = base.decode(answer)
    if (
        not isinstance(raw, dict)
        or set(raw) != {"do", "expect"}
        or not isinstance(raw["expect"], list)
    ):
        raise ValueError("계획 스키마 불일치")
    # A clear instruction is a fill with an empty string. Only normalize
    # a click on that exact input if it was already populated by this plan.
    actions = list(raw["do"])
    if re.search(r"\b(?:clear|erase|empty)\b", goal, re.I):
        for i, item in enumerate(actions):
            if not isinstance(item, str):
                continue
            fields = item.split("|")
            if len(fields) != 3 or fields[0] != "click":
                continue
            index = fields[1]
            found = next(
                (c for c in controls if str(c["i"]) == index and c["kind"] == "edit"),
                None,
            )
            if (
                found
                and any(str(x).startswith("fill|" + index + "|") for x in actions[:i])
                and re.search(
                    r"\b(?:clear|erase|empty)\s+(?:the\s+)?"
                    + re.escape(found["name"])
                    + r"\b",
                    goal,
                    re.I,
                )
            ):
                actions[i] = "fill|" + index + "|" + found["name"] + "|"
    raw["do"] = actions
    # State checks are not usable as actions. Only names grounded in the goal
    # and an explicit state verb can request either of these new checks.
    states = []
    existing = []
    for item in raw["expect"]:
        if not isinstance(item, str):
            raise ValueError("조건 형식 오류")
        kind, _, target = item.partition("|")
        if kind not in ("disabled", "enabled"):
            existing.append(item)
            continue
        if (
            not target
            or "|" in target
            or not re.search(r"\b" + kind + r"\b|활성", goal, re.I)
        ):
            raise ValueError("목표에 없는 상태")
        field = base.reference(target, controls, "" if target.isdecimal() else target)[
            "name"
        ]
        if not base.check_value(field, goal):
            raise ValueError("목표에 없는 상태 대상")
        states.append(dict(kind=kind, target=field, value=""))
    if len(states) + len(existing) > 4:
        raise ValueError("조건 개수 초과")
    if states and not existing:
        # Reuse the pinned action validator; discard its placeholder immediately.
        existing = ["checked|" + states[0]["target"]]
        plan = base.validate(dict(do=raw["do"], expect=existing), goal, controls)
        plan["checks"] = []
    else:
        try:
            plan = base.validate(dict(do=raw["do"], expect=existing), goal, controls)
        except ValueError as exc:
            if str(exc) != "기대 결과를 검증 조건으로 특정하지 못함":
                raise
            plan = base.validate(
                dict(do=raw["do"], expect=["checked|control"]), goal, controls
            )
            plan["checks"] = []
    plan["checks"].extend(states)
    return plan


def retry_hint(tags, constraints):
    hints = " ".join(HINTS.get(t, "") for t in tags)
    hints += (
        "\nIndependently extracted requirements (wait in ms): "
        + json.dumps(constraints, ensure_ascii=False)[:720]
    )
    return hints


def fingerprint(plan):
    if not plan:
        return None
    return (
        [(x["op"], x.get("i"), x.get("value"), x.get("name")) for x in plan["actions"]],
        [(x["kind"], x["target"], x["value"]) for x in plan["checks"]],
    )


def recover_browser(plan, result, goal):
    cause = result.get("failure")
    changed = deepcopy(plan)
    if cause == "loading":
        changed["repair"] = "settle"
        return "settle", changed
    if cause == "observation":
        changed["repair"] = "observe"
        return "keep", changed
    if cause != "binding":
        return None, None
    step = changed["actions"][result["failedOp"]]
    options = result.get("candidates", [])
    valid = {"fill": ("edit",), "select": ("select",), "click": ("click", "check")}[
        step["op"]
    ]
    # Only a unique candidate with an exact name or a matching field identifier
    # can override the original binding. Broader DOM search is still bounded.
    matches = [
        c
        for c in options
        if c["kind"] in valid
        and base.norm(step["name"])
        and base.norm(step["name"]) in (base.norm(c["name"]), base.norm(c["id"]))
    ]
    if len(matches) == 1:
        step.update(base.reference(str(matches[0]["i"]), options, step["name"]))
    changed["repair"] = "rebind"
    return "rebind", changed


def run_agent(address, folder, sid, spec, check, progress):
    if not re.fullmatch(r"\d{3}", sid):
        raise ValueError("시나리오 식별자 오류")
    started = time.perf_counter()
    goal = spec["goal"]
    calls = 0
    planning = 0
    review_ms = 0
    retries = []
    history = []
    plan = pending = None
    hint = ""
    first_issue = first_plan = None
    with journey_browser.browser(folder, runner=RUNNER, timeout=60) as send:
        for attempt in range(2):
            check()
            screen = send(
                "reset" if attempt else "start",
                id=sid,
                **{k: spec[k] for k in ("url", "width", "height", "goal")},
            )
            controls = screen["controls"]
            progress(1, 6)
            t = time.perf_counter()
            rules = review.constraints(goal, controls)
            review_ms += ms(t)
            step_start = time.perf_counter()
            error = None
            if pending is not None:
                plan = pending
            else:
                calls += 1
                try:
                    plan = proposal(address, goal, controls, hint)
                except (KeyError, TypeError, IndexError, ValueError) as exc:
                    error = str(exc)[:90]
                    plan = None
            planning += ms(step_start)
            check()
            t = time.perf_counter()
            if plan:
                tags, patch = review.inspect(plan, rules, controls, goal)
            else:
                tags = ["replan"]
                patch = None
            if (
                attempt
                and not tags
                and hint
                and fingerprint(plan) == fingerprint(first_plan)
            ):
                tags = ["sequence"]
                error = "같은 계획 반복을 중단했습니다."
            history.append(dict(accepted=not tags, issues=tags, evidence=rules))
            review_ms += ms(t)
            if tags:
                reason = error or " · ".join(review.LABEL[x] for x in tags)
                result = dict(
                    steps=screen["steps"],
                    actions=[],
                    results=[],
                    defect=None,
                    reason="계획 검증 보류 · " + reason,
                    failure=tags[0],
                )
            else:
                result = send("run", plan=plan)
            if result["defect"] is not None or attempt:
                break
            first_plan = deepcopy(plan)
            first_issue = result.get("failure")
            if first_issue in (None, "unsafe"):
                break
            if tags:
                # Never execute a plan rejected by the independent reader.
                if (
                    patch
                    and fingerprint(patch) != fingerprint(plan)
                    and not review.inspect(patch, rules, controls, goal)[0]
                ):
                    mode, pending = "literal", patch
                else:
                    # Schema failures have no usable plan. Keep the repair prompt
                    # short and preserve the parser error, without invented actions.
                    hint = (
                        "Try again. Use exact control labels and explicitly stated checks only. "
                        + result["reason"][:80]
                        if tags == ["replan"]
                        else INSTRUCTION + "\n" + retry_hint(tags, rules)
                    )
                    mode, pending = "branch", None
            else:
                mode, pending = recover_browser(plan, result, goal)
            if not mode:
                break
            frames = result["steps"]
            for frame in frames:
                src = folder / frame["image"]
                frame["image"] = frame["image"].replace(sid + "-", sid + "-first-")
                src.rename(folder / frame["image"])
            retries = [
                dict(
                    mode=mode,
                    stage="plan" if tags else "browser",
                    cause=first_issue,
                    status="incomplete",
                    steps=frames,
                    initial_ms=ms(started),
                    labels=[s["label"] for s in frames[1:]],
                    reason=result["reason"],
                    strategy=STRATEGY[mode],
                    transitions=[],
                    plan=first_plan,
                )
            ]
    if plan and not tags:
        for action, observed in zip(plan["actions"], result["actions"]):
            if "ref" in observed:
                action.update(
                    i=observed["i"],
                    ref={
                        k: observed["ref"][k] for k in ("name", "kind", "context", "id")
                    },
                )
    route = [
        {k: v for k, v in ev.items() if k in ("op", "path", "value")}
        for ev in result["actions"]
    ]
    known = result["defect"] is not None
    verdict = dict(
        status="aligned" if known else "incomplete",
        reason=result["reason"],
        original_alert=result["defect"] is True,
        ms=round(review_ms, 2),
    )
    return dict(
        steps=result["steps"],
        defect=result["defect"],
        reached=known,
        route=route,
        reason=result["reason"],
        ms=ms(started),
        functional=True,
        checked=True,
        kind="functional",
        plan=None if tags else plan,
        observations=result["results"],
        retries=retries,
        validation=history,
        proof=dict(
            mode="hybrid",
            reason="목표에서 따로 추출한 조건과 대조하고 브라우저에서 확인합니다.",
        ),
        review=verdict,
        model_calls=calls,
        planning_ms=round(planning, 2),
        keyboard=any(a["op"] == "press" for a in route),
    )


def test_bytes(spec, result):
    payload = dict(
        version=2,
        goal=spec["goal"],
        width=spec["width"],
        height=spec["height"],
        rule=dict(kind="functional"),
        **result["plan"],
    )
    template = base.discovery._TEMPLATE.replace(
        "audit/discovery.mjs", "audit/checked.mjs"
    ).replace(
        "Uses the recorded role/name/ordinal and key events.",
        "Uses a verified plan and local browser assertions.",
    )
    return template.replace(
        "PAYLOAD",
        base.base64.b64encode(
            json.dumps(payload, ensure_ascii=False).encode()
        ).decode(),
    ).encode()


def generate(folder, sid, spec, result):
    if result["defect"] is not True or not result["reached"]:
        return None
    if not re.fullmatch(r"\d{3}", sid) or not result["validation"][-1]["accepted"]:
        raise ValueError("검증된 계획이 필요합니다.")
    raw = test_bytes(spec, result)
    name = sid + "-regression.mjs"
    (folder / name).write_bytes(raw)
    return dict(file=name, sha256=base.digest(raw))
