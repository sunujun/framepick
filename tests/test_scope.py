"""Task binding must use the instruction, never the observed end focus."""
import json

import pytest
import discovery
import scoped
from evaluation import scope_benchmark,verify_split


def test_submenu_trigger_and_final_label_are_distinct():
    goal="Press Tab twice to reach Topics. ArrowDown should move focus to the Design link in that submenu."
    s=scoped.First(goal,set())
    assert s.keyboard and s.sequence==["Tab","Tab","ArrowDown"]
    assert s.contract["origin"]=="Topics"
    assert s.contract["requested"]==dict(name="design",region="submenu",role="link",visible=False,owner="Topics")
    calls=[]
    rule={}
    assert s.traverse(None,[],calls.append,rule)
    assert calls==["key:Tab","key:Tab","key:ArrowDown"]
    assert json.loads(rule["target"])==s.contract
    assert s.verify(None,calls,[{}]*4,"focus-bound",rule["target"])=="aligned"
    assert s.verify(None,calls[:-1],[{}]*3,"focus-bound",rule["target"])=="operation"


@pytest.mark.parametrize("goal",[
    "Press Tab. Focus should reach the Main account button.",
    "Press Tab. Focus should reach the Account link or the Start link in the sidebar.",
    "Click Preferences, press Tab. Focus should reach the Name input in the dialog.",
    "From the Edit button press Tab. It should reach the Help link in the sidebar.",
])
def test_ambiguous_or_different_operation(goal):
    assert not scoped.contract(goal,["Tab"])


def test_korean_focus():
    t=scoped.contract("Tab을 두 번 누르면 헤더의 도움말 링크에 포커스가 가야 해요.",["Tab","Tab"])
    assert t["requested"]["name"]=="도움말"
    assert t["requested"]["region"]=="header"


def test_identically_named_openers():
    def candidate(region):
        return dict(name="Tasks",onScreen=True,role="button",scope={"tree":[[region,""]],"owner":""})
    a,b=candidate("main"),candidate("footer")
    assert scoped.choose_in_region("Open Tasks in the footer.",[a,b]) is b
    assert scoped.choose_in_region("Open Tasks in the footer.",[a,b,b]) is None
    assert scoped.choose_in_region("Open Tasks.",[a,b]) is None


def test_single_snapshot_for_auditing():
    assert scope_benchmark.FILES==verify_split.SCOPE_FILES
    assert verify_split.cohort({"scope_sha256":"x"})==(scope_benchmark.GROUPS,scope_benchmark.REFERENCE)


def test_scoped_test_runner_does_not_replace_older_replays(tmp_path):
    goal=dict(kind="collapsed",target="",stable=[None],route=["key:Escape"],
              reached=True,defect=True,recovery=True,resilient=True,memory=True,retries=[{}])
    for feature,runner in ((False,"memory"),(True,"scoped")):
        test=discovery.generate(tmp_path,"003",dict(width=390,height=844),dict(goal,scoped=feature))
        assert f"audit/{runner}.mjs" in (tmp_path/test["file"]).read_text()
