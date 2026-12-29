"""Recompute paired metrics for foreground geometry, repetition and arbitration."""
import argparse
import json
import math
from pathlib import Path

try:
    from . import verify_focus as bench, verify_layers as boxes, verify_purpose as prior
except ImportError:
    import verify_focus as bench
    import verify_layers as boxes
    import verify_purpose as prior

ARCHIVE = bench.ARCHIVE.with_name("structure.csv")
DECISIONS = ARCHIVE.with_name("structure_decisions.json")
MODES = bench.STRUCTURE_MODES
check = bench.check


def unit(x):
    return type(x) in (float, int) and 0 <= x <= 1


def recompute(rows, decisions):
    out = prior.recompute(rows, decisions, modes=MODES)
    current = out["structure"]
    current.update(panel_recovered=0, structure_promotions=0, repeat_promotions=0,
                   structure_total_ms=0., verdict_evaluated=0, verdict_changes=0, verdict_fixes=0,
                   verdict_losses=0, extra_corrected=0, extra_regressed=0, extra_review_ms=0.,
                   recovered_localized=0, repeat_positives=0, repeat_true_positive=0,
                   repeat_false_positive=0)
    for key in MODES:
        out[key].update(dialog_localized=0, dialog_boxes=0, dialog_iou_total=0., raw_dialog_hits=0, raw_iou_total=0., discarded_dialog_hits=0,
                        plain_lists=0, plain_lists_correct=0)
    for a, b, det in zip(rows[:50], rows[50:], decisions, strict=True):
        targets=det["dialogs"]
        check(isinstance(targets,list) and bool(targets)==(det["truth"]=="modal"),"모달 영역 기준 오류")
        for box in targets:
            boxes.check_box(box)
        for row, key in zip((a,b),MODES,strict=True):
            arm=out[key]
            side=det[key]
            raw=side["raw_box"]
            if raw is not None:
                boxes.check_box(raw)
            value=boxes.overlap(raw,targets)
            check(math.isclose(value,side["raw_iou"],abs_tol=1e-7),"후보 경계 겹침 오류")
            arm["raw_dialog_hits"] += value>=.5
            arm["raw_iou_total"] += value
            box=side["dialog_box"]
            check(box==(raw if side["state"]=="modal" else None),"상태 적용 후 모달 좌표 오류")
            arm["discarded_dialog_hits"] += value>=.5 and not box
            if box is not None:
                boxes.check_box(box)
                check(side["state"]=="modal","다른 유형에 모달 경계가 있습니다.")
            iou=boxes.overlap(box,targets)
            check(math.isclose(iou,side["dialog_iou"],abs_tol=1e-7),"모달 겹침 오류")
            arm["dialog_boxes"] += box is not None
            arm["dialog_localized"] += iou>=.5
            arm["dialog_iou_total"] += iou
            if not row["modal_reference"] and row["label"]=="목록":
                arm["plain_lists"]+=1
                arm["plain_lists_correct"]+=bench.ok(row)
        q=det["structure_pass"]
        check(unit(q["repeat"]) and unit(q["quality"]) and math.isfinite(q["ms"])
              and q["ms"]>=0 and type(q["promoted"]) is bool,"구조 단서 오류")
        current["structure_total_ms"]+=q["ms"]
        panel=q["panel"]
        check((panel is None)==(q["quality"]==0),"경계 품질 오류")
        if panel is not None:
            boxes.check_box(panel)
            check(not b["interior_used"] and det["structure"]["raw_box"]==panel,"이미 분리한 창과 중복됨")
            current["panel_recovered"]+=1
            current["recovered_localized"]+=boxes.overlap(panel,targets)>=.5
        if not b["modal_reference"] and b["label"] in ("목록","랜딩"):
            current["repeat_positives"]+=b["label"]=="목록"
            if q["repeat"]>=.451183:
                current["repeat_true_positive" if b["label"]=="목록" else "repeat_false_positive"]+=1
        old=det["route"]
        eligible=not old["promoted"] and old["before"] in ("pass","save")
        reason="none"
        if eligible:
            if panel:
                reason="panel"
            elif b["first"]=="랜딩" and q["repeat"]>=.451183:
                reason="repeat"
        check(q["reason"]==reason and q["promoted"]==(reason!="none"),"재검토 추가 근거 오류")
        if q["promoted"]:
            current["structure_promotions"]+=1
            current["repeat_promotions"]+=reason=="repeat"
            current["extra_review_ms"]+=b["review_ms"]
            current["extra_corrected"]+=b["first"]!=b["label"] and bench.ok(b)
            current["extra_regressed"]+=b["first"]==b["label"] and not bench.ok(b)
        result=det["verdict"]
        score=result["score"]
        label=result["candidate"]
        check((score is None)==(label is None) and (score is None or
              unit(score) and b["reviewed"] and label in ("목록","기타","설정","로그인")),"최종 단서 점수 오류")
        changed=b["prior_verdict"]!=b["predicted"]
        check(result["before"]==b["prior_verdict"] and type(result["applied"]) is bool
              and changed==result["applied"],"최종 변경 기록 오류")
        current["verdict_evaluated"]+=score is not None
        if changed:
            check(label==b["predicted"] and score is not None and score>=(.75 if label=="설정" else .85)
                  and b["retry_status"]=="skip" and b["prior_verdict"]!="로그인","잘못된 최종 판정 변경")
            if label=="목록":
                check(q["repeat"]>=.451183 and b["first"]=="랜딩" and not b["modal_active"],"목록 근거 오류")
            else:
                check(det["structure"]["state"]=="modal","활성 창 근거 오류")
            current["verdict_changes"]+=1
            current["verdict_fixes"]+=bench.ok(b)
            current["verdict_losses"]+=b["prior_verdict"]==b["label"]
    for arm in out.values():
        arm["raw_iou_mean"]=arm["raw_iou_total"]/arm["dialog_reference"]
        arm["dialog_iou_mean"]=arm["dialog_iou_total"]/arm["dialog_reference"]
        arm["dialog_localized_pct"]=100*arm["dialog_localized"]/arm["dialog_reference"]
    return out


def summarize(rows, decisions):
    totals=bench.summarize(rows)
    for key, fields in recompute(rows,decisions).items():
        totals[key].update(fields)
    a,b=(totals[k] for k in MODES)
    totals["paired"].update({"delta_"+k:b[k]-a[k] for k in a.keys() & b.keys()})
    return totals


if __name__=="__main__":
    p=argparse.ArgumentParser(description="구조 분석과 최종 판정 실험 100행 검산")
    p.add_argument("--rows",type=Path,default=ARCHIVE)
    p.add_argument("--decisions",type=Path,default=DECISIONS)
    args=p.parse_args()
    print(json.dumps(summarize(bench.read(args.rows),json.loads(args.decisions.read_text(encoding="utf8"))),
                     ensure_ascii=False,indent=2))
