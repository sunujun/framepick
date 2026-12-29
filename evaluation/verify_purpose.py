"""Verify pre-review additions, guarded dialog changes and both timed arms offline."""
import argparse
import json
from pathlib import Path

try:
    from . import verify_focus as bench, verify_layers as layers
except ImportError:
    import verify_focus as bench
    import verify_layers as layers

ARCHIVE = bench.ARCHIVE.with_name("purpose.csv")
DECISIONS = ARCHIVE.with_name("purpose_decisions.json")
MODES = bench.PURPOSE_MODES


def recompute(rows, decisions, *, modes=MODES):
    out = layers.recompute(rows, decisions, modes=modes)
    for group, key in zip((rows[:50],rows[50:]), modes):
        dialog = [r for r in group if r["modal_reference"] and r["search_reference"] != "active"]
        consent = [r for r in dialog if r["label"] == "설정"]
        other = [r for r in dialog if r["label"] != "설정"]
        target = [r for r in group if r["modal_reference"] and r["first"] != r["label"]]
        out[key].update(
            dialog_reference=len(dialog),
            dialog_correct=sum(map(bench.ok, dialog)),
            dialog_detected=sum(r["modal_active"] and r["search_state"] != "active" for r in dialog),
            dialog_settings=len(consent), dialog_settings_hits=sum(map(bench.ok,consent)),
            dialog_other=len(other), dialog_other_hits=sum(map(bench.ok,other)),
            dialog_false_settings=sum(r["predicted"]=="설정" for r in other),
            open_errors=len(target), open_errors_reviewed=sum(r["reviewed"] for r in target),
            open_errors_recovered=sum(map(bench.ok,target)),
            open_search_reviewed=sum(r["search_reference"]=="active" and r["reviewed"] for r in group),
        )
    current = out[modes[1]]
    current.update(state_promotions=0, promotion_fixes=0, promotion_losses=0,
                   promotions_on_active=0, promotion_service_ms=0, action_evaluated=0,
                   action_changes=0, action_fixes=0, action_losses=0)
    for x, det in zip(rows[50:], decisions):
        route = det["route"]
        scores = [route[k] for k in ("search","modal","pixel_search","pixel_modal")]
        bench.check(all(type(v) in (float,int) and 0<=v<=1 for v in scores)
                    and max(sum(scores[:2]), sum(scores[2:]))<=1.000002, "재검토 점수 오류")
        old = route["before"]
        added = route["promoted"]
        bench.check(old in ("protect","promote","keep","pass","save")
                    and type(added) is bool, "기존 재검토 방식 오류")
        kind = "protect" if added else old
        if modes == bench.STRUCTURE_MODES and det["structure_pass"]["promoted"]:
            bench.check(kind in ("pass","save"), "이미 검토한 화면에 중복 추가")
            kind = "protect" if det["structure_pass"]["reason"]=="panel" else "promote"
        bench.check(x["route_kind"] == kind and x["reviewed"] == (kind in ("protect","keep","promote")),
                    "재검토 기록 오류")
        if added:
            bench.check(old in ("pass","save") and sum(scores[:2])>=.30, "중복 또는 낮은 점수로 추가")
            current["state_promotions"] += 1
            current["promotions_on_active"] += x["modal_reference"]
            current["promotion_fixes"] += x["first"]!=x["label"] and bench.ok(x)
            current["promotion_losses"] += x["first"]==x["label"] and not bench.ok(x)
            current["promotion_service_ms"] += x["review_ms"]
        action = det["action"]
        value = action["score"]
        active = det[modes[1]]["state"]=="modal" and x["reviewed"]
        bench.check((value is not None)==active and type(action["applied"]) is bool, "모달 작업 대상 불일치")
        if active:
            bench.check(type(value) in (float,int) and 0<=value<=1, "모달 작업 점수 오류")
            current["action_evaluated"]+=1
        before, after = action["before"], action["after"]
        bench.check(bool(before and after) and action["applied"]==(before!=after), "작업 변경 기록 오류")
        if action["applied"]:
            bench.check(active and value >= .65 and action["candidate"]==after=="설정", "부적절한 작업 조정")
            current["action_changes"]+=1
            current["action_fixes"]+=after==x["label"]
            current["action_losses"]+=before==x["label"]
    return out


def summarize(rows, decisions):
    result = bench.summarize(rows)
    for key, fields in recompute(rows, decisions).items():
        result[key].update(fields)
    old, new = (result[k] for k in MODES)
    for k in old.keys() & new.keys():
        result["paired"]["delta_"+k] = new[k]-old[k]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="새 50개 화면의 추가 검토와 모달 작업 분류 검산")
    parser.add_argument("--rows", type=Path, default=ARCHIVE)
    parser.add_argument("--decisions", type=Path, default=DECISIONS)
    args = parser.parse_args()
    print(json.dumps(summarize(bench.read(args.rows),json.loads(args.decisions.read_text(encoding="utf-8"))),
                     ensure_ascii=False,indent=2))
