"""A warning on the wrong route can be both unresolved and a false positive."""
import pytest
from evaluation import recovery_benchmark as benchmark
from evaluation import verify_recovery as audit


def run(reached, raw, *, retry=False, keyboard=False):
    return dict(reached=reached, raw=raw, defect=raw if reached else None, ms=7,
                keyboard=keyboard, retries=[{"status": "operation"}] if retry else [],
                visual={"status":"confirmed"} if reached else {},
                review=dict(ms=1, original_alert=raw is True, status="aligned"))


def row(truth, reached, raw, **kwargs):
    result=dict(id="001",build="before",truth=truth, previous=run(reached, raw, **kwargs), agent=run(reached, raw, **kwargs))
    if raw:
        bad=dict(ms=3,status="red")
        replay=dict(before=bad,after=dict(ms=4,status="green"),source=bad,verified=truth and reached)
        result.update(regression=replay, previous_regression=replay,
                      generation_ms=1, previous_generation_ms=1)
    return result


@pytest.mark.parametrize("method",benchmark.previous.METHODS)
def test_score_keeps_unresolved_and_rejected_warnings_in_their_denominators(method):
    rows=[row(True,True,True,retry=True),row(True,False,None,keyboard=True),
          row(False,False,True),row(False,True,False,keyboard=True)]
    s=benchmark.summarize(rows,method,10)
    assert audit.metrics(rows,method,10)==s
    assert s["recall"]==s["fpr"]==s["reproduction_rate"]==s["unresolved_rate"]==50
    assert (s["total_ms"],s["end_to_end_ms"],s["review_ms"])==(38,54,4)
    assert (s["retry_count"],s["keyboard_count"],s["cross_checked"])==(1,2,2)
    assert benchmark.summarize([row(False,False,None)],method,1)["reproduction_rate"] is None


def test_independent_projects_and_frozen_runner_file_order():
    assert benchmark.FILES==audit.FILES
    groups="nopqrstu"
    repos=set()
    for group in groups:
        tasks=audit.read(benchmark.base.CASES/group/"cases.json")
        sources={t["source"].split("/commit/")[0].lower() for t in tasks}
        assert not sources & repos
        repos.update(sources)
    assert len(repos)==11
    with pytest.raises(ValueError):
        benchmark.reference("../example")
