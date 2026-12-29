"""Recompute both arms without running OCR, Qwen or the learned models."""
import argparse
import json
import math

try:
    from . import verify_stable as prior
except ImportError:
    import verify_stable as prior

bench,check=prior.bench,prior.check
MODES=bench.RESULTS_MODES
ARCHIVE=bench.ARCHIVE.with_name("results.csv")
DECISIONS=ARCHIVE.with_name("results_decisions.json")
KINDS=("empty","none","popular","results")


def verify_list(row,trace):
    active=row["search_state"]=="active"
    kind=trace["result_kind"]
    before=trace["before_list"]
    scores,risk=trace["kind_scores"],trace["list_error_score"]
    check(kind in (KINDS if active else ("inactive",)), "검색 내용과 전면 상태 불일치")
    check((risk is None)==(scores is None),"목록 오류 점수 누락")
    final=before
    if scores is not None:
        check(active and prior.joint.probability(risk) and set(scores)==set(KINDS)
              and all(map(prior.joint.probability,scores.values()))
              and abs(math.fsum(scores.values())-1.)<1e-6,"검색 내용 점수 오류")
        check(kind==max(scores,key=scores.get),"검색 내용 순위 오류")
        proposal="목록" if kind=="results" else "기타"
        conflict=(row["first"]=="목록")!=(proposal=="목록")
        support=scores["results"] if proposal=="목록" else 1-scores["results"]
        if (row["retry_status"]!="changed" and before in ("기타","목록")
            and support>=.60 and (risk if conflict else 1-risk)>=.44):
            final=proposal
    check(trace["list_changed"] is (before!=final) and row["predicted"]==final,"목록 교정 판정 오류")
    if before!=final:
        check(row["search_task"]==("results" if final=="목록" else "query"), "검색 동작 불일치")


def recompute(rows,decisions):
    check(len(rows)==100 and len(decisions)==50,"쌍 개수 오류")
    restored=[dict(r) for r in rows]
    counts=dict(list_changed_count=0,list_fixed_count=0,list_lost_count=0,
                intent_hits=0,intent_n=0,intent_all_correct=0)
    for k in (*KINDS,"inactive"):
        counts["result_"+k+"_count"]=0
        counts["intent_"+k+"_n"]=counts["intent_"+k+"_tp"]=0
    for row,copy,info in zip(rows[50:],restored[50:],decisions,strict=True):
        t=info["revision"]
        verify_list(row,t)
        copy["predicted"]=t["before_list"]
        y=info["intent"]
        check(y in (*KINDS,"inactive") and (y=="inactive")==(info["truth"]!="search")
              and (y=="inactive" or (y=="results")==(row["label"]=="목록")), "검색 내용 정답 오류")
        pred=t["result_kind"]
        counts["intent_"+y+"_n"]+=1
        counts["intent_"+y+"_tp"]+=pred==y
        counts["result_"+pred+"_count"]+=1
        counts["intent_all_correct"]+=pred==y
        counts["intent_n"]+=y!="inactive"
        counts["intent_hits"]+=pred==y!="inactive"
        counts["list_changed_count"]+=t["list_changed"]
        counts["list_fixed_count"]+=t["list_changed"] and bench.ok(row)
        counts["list_lost_count"]+=t["list_changed"] and bench.ok(copy)
    # Verify the protected task before list correction. Only the counters
    # defined against the final task should change after that step.
    metrics=prior.recompute(restored,decisions,modes=MODES)
    after=metrics["results"]
    after.update(counts)
    for r,old,info in zip(rows[50:],restored[50:],decisions,strict=True):
        delta=bench.ok(r)-bench.ok(old)
        after[info["condition"]+"_correct"]+=delta
        if info["coexist"]:
            after["coexist_correct"]+=delta
        if r["before_transition"]==r["label"]:
            after["transition_losses"]-=delta
        else:
            after["transition_fixes"]+=delta
        if info["truth"]=="search" and r["label"]=="목록" and info["results"]["state"]=="search":
            after["results_with_task"]+=delta
    return metrics


def summarize(rows,decisions):
    out=bench.summarize(rows)
    for k,v in recompute(rows,decisions).items():
        out[k].update(v)
    return out


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--rows",type=type(ARCHIVE),default=ARCHIVE)
    parser.add_argument("--decisions",type=type(ARCHIVE),default=DECISIONS)
    args=parser.parse_args()
    print(json.dumps(summarize(bench.read(args.rows),json.loads(args.decisions.read_bytes())),
                     ensure_ascii=False,indent=2,allow_nan=False))
