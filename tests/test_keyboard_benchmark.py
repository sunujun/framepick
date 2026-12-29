"""Keep input separation and the independent audit stable without a model or web access."""
import json
from pathlib import Path

import pytest

from evaluation import keyboard_benchmark as bench, verify_split as audit


def test_new_pairs_are_disjoint_and_controlled(tmp_path,monkeypatch):
    assert bench.FILES==audit.KEYBOARD_FILES
    refs=[]
    seen=set()
    for group in bench.GROUPS:
        path=bench.base.CASES/group/"preflight.json"
        cases=json.loads(path.read_bytes())
        for index,item in enumerate(cases):
            record=dict(item,build="after" if index%2 else "before")
            refs.append(record)
            assert record["defect"] is (index%2==0)
            assert record["version"] not in seen
            seen.add(record["version"])
    reference=tmp_path/"reference.json"
    monkeypatch.setattr(bench,"REFERENCE",reference)
    reference.write_text(json.dumps(refs))
    entries=bench.entries()
    assert len(entries)>=60
    for row,spec,trace,pair in entries:
        assert set(spec)=={"goal","width","height","url"}
        assert set(pair)=={"before","after"}
        assert row["truth"] is (row["build"]=="before")
        assert 1<=len(trace)<=6
    refs[0]["trace"]=["key:Home"]
    reference.write_text(json.dumps(refs))
    with pytest.raises(ValueError,match="oracle mismatch"):
        bench.entries()


def test_generated_test_uses_observation_hooks_for_delayed_recheck(tmp_path):
    import discovery
    import base64
    import re
    result=dict(reached=True,defect=True,recovery=True,resilient=True,patience=True,
                route=["key:Tab"],kind="focus-order",target="@main")
    meta=discovery.generate(tmp_path,"001",{"width":390,"height":844},result)
    script=(tmp_path/meta["file"]).read_text()
    assert "audit/resilient.mjs" in script
    data=json.loads(base64.b64decode(re.search("Buffer.from\\('([^']+)'",script)[1]))
    assert data["patience"] is True and data["route"]==result["route"]


def test_percentage_point_changes_use_unrounded_counts():
    from evaluation.split_report import metric
    stats=dict(previous=dict(fp=2,negatives=35,fpr=5.71),agent=dict(fp=1,negatives=35,fpr=2.86))
    assert "-2.86%p" in metric("오탐률","fpr",("fp","negatives"),stats)
