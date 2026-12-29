"""Paired UI evaluation. Goals are provided, neither system receives a prescribed path."""
from datetime import datetime, timezone
import argparse
import shutil
import re
import hashlib
import json
from pathlib import Path
import secrets
import threading
import time

import compare_store
import discovery
import discovery_tracking
import journeys
import qa_jobs
import qa_review
from qa_explore import ms

ROOT=Path(__file__).resolve().parents[1]
DATA=ROOT/".local"
WORK=ROOT/"artifacts/discovery"
CASES=ROOT/"evaluation/discovery_cases"
METHODS=("previous","agent")
FILES=("discovery.py","audit/discovery.mjs","journey_browser.py","journeys.py","journey_intent.py",
       "audit/journey.mjs","audit/qa.mjs","audit/guard.mjs","qa_explore.py","qa_review.py",
       "evaluation/discovery_reference.mjs","evaluation/discovery_benchmark.py","audit/discovery-menu.mjs")


def scored(result,trace):
    item=result.copy()
    item["raw"]=item["defect"]
    item["finished"]=item["reached"]
    if not item["finished"] or not journeys.match(item["route"],trace):
        item.update(reached=False,defect=None,reason="기준 경로 미도달 · "+item["reason"])
    return item


def summarize(rows,method,load):
    data=journeys.summarize(rows,method,load)
    items=[r[method] for r in rows]
    alerts=sum(t['raw'] is True for t in items)
    off=sum(not t["reached"] and t["raw"] is True for t in items)
    bad=sum(not r["truth"] and not r[method]["reached"] and r[method]["raw"] is True for r in rows)
    all_fp=data['fp']+bad
    tests=[r['regression'] for r in rows if r.get('regression')] if method=='agent' else []
    generation=round(sum(r.get('generation_ms',0) for r in rows),2) if method=='agent' else 0
    replay=round(sum(t['before']['ms']+t['after']['ms'] for t in tests),2)
    def pct(x,y):
        return round(100*x/y,2) if y else None
    data.update(alerts=alerts,off_route_alerts=off,off_route_fp=bad,fp=all_fp,
                fpr=pct(all_fp,data['negatives']),precision=pct(data['tp'],alerts),
                coverage=pct(data["reached"],len(rows)),generated=len(tests),
                verified=sum(t["verified"] for t in tests),
                reproduced=sum(t["source"]["status"]=="red" for t in tests),
                replay_ms=replay,generation_ms=generation,
                end_to_end_ms=round(data["total_ms"]+generation+replay,2))
    return data


def digest(files):
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()


def corpus(holdout):
    return ("de", WORK/"holdout.json") if holdout else ("abc", WORK/"reference.json")


def protocol(holdout=False):
    groups,reference=corpus(holdout)
    return dict(model="qwen4",temperature=0,seed=42,max_steps=discovery.MAX_STEPS,
                weights_sha256=qa_review.MODEL.weight_sha256,
                runner_sha256=digest(ROOT/n for n in FILES),
                manifest_sha256=digest(CASES/g/n for g in groups for n in ('cases.json','oracle.mjs')),
                reference_sha256=digest([reference]))


def manifest(holdout=False):
    return load_cases(*corpus(holdout))


def load_cases(groups, reference):
    tasks={}
    for group in groups:
        for task in json.loads((CASES/group/'cases.json').read_bytes()):
            if len(task['versions'])!=2:raise ValueError('missing version')
            for build,v in zip(('before','after'),task['versions']):
                key=group,task['id'],v['version']
                if key in tasks:raise ValueError('duplicate')
                tasks[key]=task,v['url'],build
    for i,ref in enumerate(json.loads(reference.read_bytes()),1):
        task,url,build=tasks.pop((ref['group'],ref['id'],ref['version']))
        if ref['build']!=build or type(ref["defect"]) is not bool or not ref['trace']:
            raise ValueError('invalid independent label')
        spec=dict(url=url,width=task['width'],height=task['height'],goal=task['goal'])
        row=dict(id=f'{i:03}',project=task['project'],title=task['title'],scenario=task['id'],
                 goal=task['goal'],source=task['source'],version=ref['version'],build=build,
                 truth=ref['defect'],evidence=ref['evidence'])
        yield row,spec,ref['trace'],{k:v['url'] for k,v in zip(('before','after'),task['versions'])}
    if tasks:raise ValueError('missing tasks')


def run(reuse=None,holdout=False):
    entries=list(manifest(holdout))
    rows=[entry[0] for entry in entries]
    previous=None
    if reuse:
        if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}",reuse):
            raise ValueError("실험 ID가 잘못됐습니다.")
        earlier=DATA/'journeys'/reuse
        previous=json.loads((earlier/'report.json').read_bytes())
        if (previous["status"]!="complete" or previous["id"]!=reuse or
              any(previous["protocol"][k]!=v for k,v in protocol(holdout).items() if k!="runner_sha256")):
            raise ValueError("비교할 입력이 변경되었습니다.")
    now=datetime.now(timezone.utc)
    key=now.strftime('%Y%m%d-%H%M%S-')+secrets.token_hex(4)
    folder=DATA/'journeys'/key
    folder.mkdir(parents=True,mode=0o700)
    (WORK/('id-holdout' if holdout else 'id')).write_text(key)
    r=dict(id=key,created=now.isoformat(),title=f"경로 자동 발견 · {len(set(t['project'] for t in rows))}개 프로젝트",
           mode='benchmark',discovery=True,status='running',phase='모델 준비',done=0,total=len(rows)*2,
           loads={},summary={},protocol=protocol(holdout),cases=rows)
    if holdout:
        r["title"]=f"경로 자동 발견 · 추가 검증 {len(set(t['project'] for t in rows))}개 프로젝트"
    if reuse:
        r.update(reuse=reuse,title="경로 자동 발견 · 재검사",baseline_sha256=digest([earlier/'report.json']))
    def save():
        qa_jobs.save(folder,r)
    save()
    try:
        for method in METHODS:
            if method=='previous' and previous:
                for row,old in zip(rows,previous['cases'],strict=True):
                    if not all(old[k]==v for k,v in row.items()):raise ValueError("기준 경로 변경")
                    row['previous']=old['previous']
                shutil.copytree(earlier/'previous',folder/'previous',symlinks=True)
                r['loads'][method]=previous['loads'][method]
                r['done']+=len(rows)
                continue
            runner=journeys.run_agent if method=='previous' else discovery.run_agent
            r['phase']='기존 방식 검사' if method=='previous' else 'AI 경로 발견'
            save()
            with qa_review.session(folder,threading.Event()) as (address,load,check):
                print(method,"load",load,flush=True)
                r['loads'][method]=load
                for row,spec,trace,_ in entries:
                    check()
                    sid=row['id']
                    images=folder/'previous' if method=='previous' else folder
                    images.mkdir(exist_ok=True,mode=0o700)
                    start=time.perf_counter()
                    try:
                        result=runner(address,images,sid,spec.copy(),check,lambda *_:None)
                    except (ValueError,RuntimeError) as exc:
                        if isinstance(exc,RuntimeError) and '브라우저' not in str(exc):raise
                        print('INCONCLUSIVE',method,sid,repr(exc)[:130],flush=True)
                        result=dict(reached=False,defect=None,ms=ms(start),reason='조작 계획 또는 브라우저 실행 중단',route=[],steps=[],error=True)
                    if method=='agent':
                        for s in result['steps']:
                            s['image']=f"/api/journeys/{key}/images/{s['image']}"
                        if result['defect'] is True:
                            t=time.perf_counter()
                            row['regression']=discovery.generate(folder,sid,spec,result)
                            row['generation_ms']=ms(t)
                    row[method]=scored(result,trace)
                    print(method,sid,result['ms'],row[method]['reached'],result['defect'],flush=True)
                    r["done"]+=1
                    save()
        r.update(phase="회귀 테스트 재생",total=r['total']+2*sum(bool(t.get("regression")) for t in rows))
        save()
        for row,_,trace,pair in entries:
            test=row.get('regression')
            if test is None:continue
            for build in ('before','after'):
                test[build]=discovery.replay(folder,test,pair[build])
                print("test",row['id'],build,test[build],flush=True)
                r["done"]+=1
                save()
            test['source']=test[row['build']]
            peer,=[other for other,_,_,_ in entries if other["scenario"]==row["scenario"] and other["project"]==row["project"] and other["build"]!=row["build"]]
            test['verified']=bool(row['agent']['reached'] and row['truth'] and not peer['truth']
                                  and row['build']=='before' and test['before']['status']=='red'
                                  and test['after']['status']=='green')
        if r['protocol']!=protocol(holdout):raise RuntimeError('frozen inputs changed')
        r['summary']={m:summarize(rows,m,r['loads'][m]) for m in METHODS}
        r.update(status='complete',phase='비교 완료')
        save()
    except Exception:
        r.update(status='failed',error='실험 중단')
        save()
        raise
    print(json.dumps(r['summary']),flush=True)
    r['tracking']=discovery_tracking.record(DATA,r)
    r['mlflow']=compare_store.mlflow_url(r)
    save()
    print(r['mlflow'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reuse",help="Reuse baseline observations for the identical corpus")
    parser.add_argument("--holdout",action="store_true",help="Run both systems on the independent projects")
    run(**vars(parser.parse_args()))
