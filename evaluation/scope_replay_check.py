"""Development-only replay of affected tests, keeping the blind measurement intact."""
import hashlib
import json
from pathlib import Path

import discovery
import site_experiments
from evaluation.scope_benchmark import WORK, base, kb, GROUPS, REFERENCE
from evaluation.verify_split import verify


def run():
    key=(WORK/"id").read_text().strip()
    report=json.loads((base.DATA/"journeys"/key/"report.json").read_bytes())
    audit=verify(key)
    if not report.get("scoped") or audit["status"]!="complete":
        raise ValueError("Missing independent measurement")
    folder=WORK/"tab-replay"/key
    folder.mkdir(parents=True,exist_ok=True)
    eligible=[]
    for row,(_,spec,_,pair) in zip(report["cases"],kb.paired_entries(GROUPS,REFERENCE),strict=True):
        saved=row.get("regression")
        if not saved:continue
        a=row["agent"]
        if a["kind"]!="focus-bound":continue
        target=json.loads(a["target"])
        if not (target.get("role")=="tab" and target.get("path") and target.get("sequence")
                and target["sequence"][-1].startswith("Arrow")):
            continue
        test=discovery.generate(folder,row["id"],spec,dict(a,roving=True,reached=a["finished"],defect=a["raw"]))
        original=(base.DATA/"journeys"/key/saved["file"]).read_bytes()
        if original.replace(b"audit/scoped.mjs",b"audit/roving.mjs")!=(folder/test["file"]).read_bytes():
            raise ValueError("Replay input changed")
        item=dict(id=row["id"],old_test=saved["sha256"],new_test=test["sha256"],previous=saved["verified"])
        for version in ("before","after"):
            item[version]=discovery.replay(folder,test,pair[version])
        item["verified"]=bool(a["reached"] and row["truth"] and row["build"]=="before" and
            item["before"]["status"]=="red" and item["after"]["status"]=="green")
        eligible.append(item)
    if not eligible:raise ValueError("No affected tests")
    path=folder/"results.json"
    path.write_text(json.dumps(eligible,indent=2))
    print(path.read_text(),flush=True)
    client=site_experiments.client_for(base.DATA)
    parent=audit["mlflow_parent"]
    experiment=client.get_run(parent).info.experiment_id
    record=client.create_run(experiment,run_name="Roving tab replay · development only",
        tags={"mlflow.user":"framepick-local","mlflow.source.name":"Framepick",
              "comparison_run":parent,"cohort":"development_replay_only"})
    rid=record.info.run_id
    try:
        metrics=dict(affected_tests=len(eligible),previous_verified=sum(x['previous'] for x in eligible),
                     replay_verified=sum(x['verified'] for x in eligible),
                     replay_ms=sum(x[v]["ms"] for x in eligible for v in ("before","after")))
        params=dict(source_report=key,source_runner=report["protocol"]["runner_sha256"],
                    replay_sha256=hashlib.sha256((base.ROOT/"audit/roving.mjs").read_bytes()).hexdigest())
        site_experiments.log(client,rid,params,metrics,{})
        client.log_artifact(rid,str(path))
        client.set_terminated(rid,status="FINISHED")
    except BaseException:
        client.set_terminated(rid,status="FAILED")
        raise
    recorded=client.get_run(rid)
    assert recorded.info.status=="FINISHED" and recorded.data.metrics==metrics
    url=f"http://127.0.0.1:4807/#/experiments/{experiment}/runs/{rid}"
    (folder/"mlflow").write_text(url)
    print(url)


if __name__=="__main__":
    run()
