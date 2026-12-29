"""Pool independent held-out projects, keeping references to both measured MLflow runs."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from evaluation import verify_route_review as audit

WORK=audit.WORK
COSTS=("total_ms","end_to_end_ms","review_ms")
COUNTS=("count","positives","negatives","tp","fp","generated","verified","unresolved","suppressed")
METHODS=("previous","agent")


def pool(cohorts):
    seen=set()
    for item in cohorts:
        projects={row["project"] for row in item["cases"]}
        if not projects or projects & seen:
            raise ValueError("Empty or overlapping projects")
        seen.update(projects)
    output={}
    for method in METHODS:
        total={k:round(sum(r["summary"][method][k] for r in cohorts),2) for k in (*COSTS,*COUNTS)}
        for key,n,d in (("recall","tp","positives"),("fpr","fp","negatives"),
                        ("reproduction_rate","verified","generated")):
            total[key]=round(100*total[n]/total[d],2) if total[d] else None
        total["mean_ms"]=round(total["total_ms"]/total["count"],2)
        output[method]=total
    return output


def engine_hash(report):
    pin=report["protocol"]["runner_sha256"]
    root=WORK/"frozen"/pin
    if not root.is_dir():
        root=audit.ROOT
    files=[root/name for name in audit.FILES
           if not name.startswith("evaluation/") and name!="discovery_tracking.py"]
    return audit.digest(files)


def collect():
    groups=[]
    for name,expected in (("id-holdout","ij"),("id-additional","klm")):
        key=(WORK/name).read_text().strip()
        # Revalidate all observations and the stored MLflow tree before pooling.
        audit.verify(key)
        report=audit.read(audit.ROOT/".local/journeys"/key/"report.json")
        refs=audit.read(WORK/("holdout.json" if name=="id-holdout" else "additional.json"))
        if (set(expected)!={r["group"] for r in refs} or
            [r["version"] for r in refs]!=[r["version"] for r in report["cases"]]):
            raise ValueError("Unexpected evaluation split")
        groups.append(report)
    if len({(engine_hash(g),g["protocol"]["weights_sha256"]) for g in groups})!=1:
        raise ValueError("Inference engines or weights changed")
    return groups


def main():
    import discovery_tracking
    import site_experiments
    groups=collect()
    metrics=pool(groups)
    source_ids=[g["tracking"]["parent_id"] for g in groups]
    params=dict(split="independent",aggregation="pooled counts and summed time",
                engine_sha256=engine_hash(groups[0]),weights_sha256=groups[0]["protocol"]["weights_sha256"],
                projects=len({r["project"] for g in groups for r in g["cases"]}),
                time_unit="milliseconds",score_unit="percent",
                source_a=source_ids[0],source_b=source_ids[1])
    payload={"summary":metrics,"inputs":params}
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True).encode()).hexdigest()
    client=site_experiments.client_for(audit.ROOT/".local")
    experiment=client.get_experiment_by_name(discovery_tracking.EXPERIMENT)
    eid=experiment.experiment_id
    if any(str(g["tracking"]["experiment_id"])!=eid for g in groups):
        raise ValueError("Inputs must belong to the local discovery experiment")
    found=client.search_runs([eid],filter_string=f"tags.pooled_id = '{digest}' AND attributes.status = 'FINISHED'")
    values={m+"."+k:v for m in METHODS for k,v in metrics[m].items() if v is not None}
    if found:
        run_id=found[0].info.run_id
    else:
        run_id=client.create_run(eid,run_name=f"Goal verification · {params['projects']} projects · pooled",
                 tags={"mlflow.user":"framepick-local","mlflow.source.name":"Framepick",
                       "pooled_id":digest, "type":"summary_only"}).info.run_id
        try:
            site_experiments.log(client,run_id,params,values,{})
            with TemporaryDirectory() as tmp:
                path=Path(tmp)/"pooled.json"
                path.write_text(json.dumps(payload,indent=2,allow_nan=False))
                client.log_artifact(run_id,str(path))
            client.set_terminated(run_id)
        except BaseException:
            client.set_terminated(run_id,status="FAILED")
            raise
    saved=client.get_run(run_id)
    if saved.info.status!="FINISHED" or saved.data.metrics!=values or saved.data.params!={k:str(v) for k,v in params.items()}:
        raise ValueError("Pooled metric verification failed")
    payload["mlflow"]=f"http://127.0.0.1:4807/#/experiments/{eid}/runs/{run_id}"
    (WORK/"pooled.json").write_text(json.dumps(payload,indent=2,allow_nan=False))
    print(payload["mlflow"])


if __name__=="__main__":
    main()
