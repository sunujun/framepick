"""Print a local-only paired report after the original independent audit passes."""
import base64
from collections import Counter
from html import escape as h
import json
import math
from pathlib import Path
import re
import sys
from evaluation.verify_split import verify, ROOT, GENERALIZATION_WORK as W, GENERALIZATION_GROUPS as GROUPS

LABELS = {"form":"폼 입력", "filter":"필터", "data":"데이터 변경", "async":"비동기 로딩"}
METHODS = ("previous", "agent")
METHOD = {"previous":"기존", "agent":"현재"}
RATE = [("결함 탐지율","tp","positives"),("오탐률","fp","negatives"),
        ("회귀 테스트 재현 성공률","verified","generated"),("미판정률","unresolved","count"),
        ("자동 복구 성공률","recovery_successes","retry_count")]
READ = lambda path:json.loads(path.read_bytes())
def rate(n,d):
    return f"{n/d:.2%}" if d else "산출 불가"

def flags(ref):
    return [json.loads(s)[0][4:] for s in ref["trace"] if s.startswith('["ref-')]

def partitions(report):
    tasks={r["id"]:r for g in GROUPS for r in READ(ROOT/"evaluation/discovery_cases"/g/"cases.json")}
    refs={r["version"]:r for r in READ(W/"reference.json")}
    rows=report["cases"]
    pairs=list(zip(rows[::2],rows[1::2],strict=True))
    assert all(a["truth"] and not b["truth"] and a["scenario"]==b["scenario"] for a,b in pairs)
    assert [a["scenario"] for a,b in pairs]==[r["id"] for r in READ(W/"sources.json")["eligible"]]
    def reason(pair):
        return set(k for r in pair for k in flags(refs[r["version"]]))
    def cat(pair):
        return tasks[pair[0]["scenario"]]["category"]
    groups={k:[p for p in pairs if cat(p)==k] for k in LABELS}
    groups.update(all=pairs,listed=[p for p in pairs if not reason(p)],unlisted=[p for p in pairs if reason(p)])
    out={}
    for key,subset in groups.items():
        out[key]={}
        for m in METHODS:
            observations=[r for p in subset for r in p]
            d=[r[m] for r in observations]
            tests=[r[field] for r in observations if (field:=("previous_" if m=="previous" else "")+"regression") in r]
            retries=[r for r in observations if r[m].get("retries")]
            ok=sum(r[m]["reached"] and r[m]["defect"] is r["truth"] for r in retries)
            times=sorted(i["ms"] for i in d)
            both=sum(a[m]["defect"] is True and b[m]["defect"] is False for a,b in subset)
            clean=sum(b[m]["defect"] is False for a,b in subset)
            metrics=dict(count=len(d),positives=len(subset),negatives=len(subset),both=both,correct_clear=clean,
                tp=sum(a[m]["defect"] is True for a,b in subset),
                fp=sum(b[m]["raw"] is True for a,b in subset),
                unresolved=sum(i["defect"] is None for i in d),
                generated=len(tests),verified=sum(t["verified"] for t in tests),
                retry_count=len(retries),recovery_successes=ok,matched=sum(i["reached"] for i in d),
                per_screen_ms_excluding_model_load=round(sum(times)/len(times),2) if times else None,
                p95_ms_excluding_model_load=times[math.ceil(len(times)*.95)-1] if times else None,
                errors=sum(bool(i.get("error")) for i in d))
            for name,(_,a,b) in zip(("recall","fpr","reproduction_rate","unresolved_rate","recovery_rate"),RATE):
                metrics[name]=round(100*metrics[a]/metrics[b],2) if metrics[b] else None
            out[key][m]=metrics
            if key=="all":
                summary=report["summary"][m]
                for k in metrics.keys() & summary.keys():
                    assert metrics[k]==summary[k],(m,k,metrics[k],summary[k])
    return out,groups,tasks,reason

def label(row,m):
    d=row[m]
    if d["defect"] is None:
        return "미판정 · 경로 밖 경고" if d["raw"] else "미판정"
    if d["defect"]:return "탐지" if row["truth"] else "오탐"
    return "놓침" if row["truth"] else "정상 판정"

def render(report):
    summary=report["summary"]
    metrics,groups,tasks,reason=partitions(report)
    agg=metrics["all"]
    n=len(groups["all"])
    lines=[]
    for title,a,b in RATE:
        cells=[]
        for m in METHODS:
            x,y=agg[m][a],agg[m][b]
            cells.append(f'<td><b>{rate(x,y)}</b> <small>{x} / {y}</small></td>')
        lines.append('<tr><th>'+title+'</th>'+''.join(cells)+'</tr>')
    for title,key in [('화면당 평균','mean_ms'),('전체 검사','total_ms'),('테스트 생성·재생 포함','end_to_end_ms')]:
        lines.append('<tr><th>'+title+'</th>'+''.join(f'<td><b>{summary[m][key]/1000:.2f}초</b></td>' for m in METHODS)+'</tr>')
    def frac(v,a,b):return f'{v[a]}/{v[b]}'
    breakdown=[]
    for c,title in {**LABELS,"listed":"두 버전 모두 기본 조작 가능","unlisted":"별도 조작 필요"}.items():
        for m in METHODS:
            v=metrics[c][m]
            name=f'<th rowspan="2">{title}<small>{v["positives"]}쌍</small></th>' if m=="previous" else ''
            values=''.join(f'<td>{frac(v,a,b) if v[b] else "—"}</td>' for _,a,b in RATE)
            time=v["per_screen_ms_excluding_model_load"]
            breakdown.append(f'<tr class="{m}">{name}<td>{METHOD[m]}</td>{values}<td>{time/1000:.2f}초</td></tr>')
    base="http://127.0.0.1:4699/journeys.html?run="+report["id"]+"&amp;case="
    filters="".join(f'<button data-c="{c}" aria-pressed="{str(c=="all").lower()}">{title} {len(groups[c])}</button>'
                    for c,title in {"all":"전체",**LABELS}.items())
    cards=[]
    for a,b in groups["all"]:
        sid=a["scenario"]
        assert re.fullmatch('[a-z0-9-]+',sid)
        task=tasks[sid]
        c=task["category"]
        missing=reason((a,b))
        names=dict(click="목록 밖 클릭",wait="대기",press="추가 키",fill="입력",select="선택")
        note=" · ".join(names[k] for k in sorted(missing)) if missing else "기본 조작"
        thumbnails=[]
        for i,r in enumerate((a,b)):
            src=base64.b64encode((W/"evidence"/f"{sid}-{i}.jpg").read_bytes()).decode()
            text="수정 후" if i else "수정 전"
            result="".join('<p><b>'+METHOD[m]+'　'+label(r,m)+f' · {r[m]["ms"]/1000:.2f}초</b><br>'
                +h(r[m]["reason"])+'</p>' for m in METHODS)
            thumbnails.append(f'<section><h4>{text}</h4><a href="{base+r["id"]}">검사 경로 보기 ↗</a>'
                f'<p class="evidence">{h(r["evidence"])}</p><img alt="{text} 독립 재현 화면" loading="lazy" src="data:image/jpeg;base64,{src}">{result}</section>')
        cards.append(f'<details data-c="{c}" data-type="{"unlisted" if missing else "listed"}"><summary>'
            f'<span><small>{h(a["project"])}　/　{LABELS[c]}　/　{note}</small><strong>{h(a["title"])}</strong></span>'
            f'<span>{label(a,"agent")} → {label(b,"agent")}</span></summary>'
            f'<div class="info"><p lang="en">{h(a["goal"])}</p><a rel="noreferrer" href="{h(a["source"])}">원본 수정 내역 ↗</a>'
            f'<div class="pair">{"".join(thumbnails)}</div></div></details>')
    gaps=[]
    reasons={}
    for m in METHODS:
        observations=[r for p in groups["all"] for r in p]
        ref={r["version"]:r for r in READ(W/"reference.json")}
        counts=Counter()
        for r in observations:
            d=r[m]
            if d["defect"] is not None:continue
            expected=ref[r["version"]]
            if flags(expected):counts["별도 조작 필요"]+=1
            elif not d["route"]:counts["조작 기록 없음"]+=1
            elif d["route"]!=expected["trace"]:counts["다른 경로 실행"]+=1
            elif not d["finished"]:counts["경로 일치 후 검증 보류"]+=1
            else:counts["경로 일치 후 판단 근거 부족"]+=1
        assert sum(counts.values())==summary[m]["unresolved"]
        reasons[m]=counts
        metrics["all"][m]["unresolved_by_first_barrier"]={
            key:counts[name] for key,name in zip(("unlisted","no_action","different_path","held","no_verdict"),
            ("별도 조작 필요","조작 기록 없음","다른 경로 실행","경로 일치 후 검증 보류","경로 일치 후 판단 근거 부족"))}
    for name in ("별도 조작 필요","조작 기록 없음","다른 경로 실행","경로 일치 후 검증 보류","경로 일치 후 판단 근거 부족"):
        gaps.append('<tr><th>'+name+'</th>'+''.join(f'<td>{reasons[m][name]}건</td>' for m in METHODS)+'</tr>')
    tpl=(ROOT/'evaluation/generalization_template.html').read_text()
    v=summary["agent"]
    diag=READ(W/"diagnostics.json")
    assert diag["builds"]==2*n and diag["goals"]==n
    notes=""
    if report["id"]=="20261228-100528-c0ad21b3":
        i={r["scenario"]:r for r in report["cases"] if r["truth"]}
        clues=[(i["ar-mortify"],"필터 적용 뒤 특정 글 하나만 남아야 했습니다. 두 방식 모두 글 제목과 현재 포커스만 비교해 수정 전후에 같은 경고를 냈습니다."),
               (i["encounter-roster"],"로딩이 끝나면 명단에 선택지가 생겨야 했습니다. 두 방식 모두 선택지 대신 포커스를 검사해 두 버전 모두 실패로 봤습니다.")]
        notes='<h2>탐지로 집계된 두 건의 판정 근거</h2>'
        for t,detail in clues:
            assert t["agent"]["kind"]=="focus" and t["agent"]["defect"] is True
            notes+='<p><a href="'+base+t["id"]+'">'+h(t["project"])+' ↗</a>　'+detail+'</p>'
        sample=next(r for r in report["cases"] if r["scenario"]=="ar-load" and not r["truth"])
        previous,agent=(sample[m]["ms"]/1000 for m in METHODS)
        notes+='<h2>검사 시간이 달라진 지점</h2><p><a href="'+base+sample["id"]+'">로딩 종료 검사 ↗</a>　'
        notes+=f'이 한 화면에서만 최종 조작 경로가 달랐습니다. 기존 {previous:.2f}초에서 현재 {agent:.2f}초로 {agent-previous:.2f}초 늘었습니다. 현재 방식은 한 번 더 탐색했지만 두 방식 모두 판정을 끝내지 못했습니다. 각 방식을 한 번씩 측정했으므로 항상 느려졌다고 단정할 수는 없습니다.</p>'
    fields=dict(NOTES=notes,COMPILED=diag["custom_assertions"],FALLBACK=diag["fallback"],SAME=diag["identical_all"],
        DOUBLE=diag["agent"]["flagged_both"],OFF=diag["agent"]["off_route_normal_alarms"],
        HALTED=diag["agent"]["interrupted"],GAPS="".join(gaps),ROWS=''.join(lines),DOMAINS=''.join(breakdown),CARDS=''.join(cards),FILTERS=filters,
        COUNT=n,BUILDS=n*2,LINK=base+'001',TRACK=h(report['mlflow']),ELIGIBLE=len(groups["listed"]),
        MISSING=len(groups["unlisted"]),MATCH=v["reached"],CLEARS=agg["agent"]["correct_clear"],
        BEFORE=agg["previous"]["both"],BOTH=agg["agent"]["both"],PIN=report["protocol"]["runner_sha256"][:12],
        ID=report["id"],TP=v["tp"],UNRES=v["unresolved"],FPR=v["fp"])
    html=re.sub(r'@@([A-Z]+)@@',lambda match:str(fields[match[1]]),tpl)
    (W/"report.html").write_text(html)
    (W/"functional-breakdown.json").write_text(json.dumps(metrics,indent=2,allow_nan=False))
    return metrics

if __name__=="__main__":
    key=(W/"id").read_text().strip()
    verify(key)
    report=READ(ROOT/".local/journeys"/key/"report.json")
    print(json.dumps(render(report)["all"],indent=2))
