"""Independently record truth and ordered role/name/ordinal event signatures."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import journey_browser

BASE = Path(__file__).resolve().parents[1] / "artifacts/journeys"


def reference(item):
    group,task,build=item
    with journey_browser.browser(BASE) as send:
        journey_browser.start(send, {**task, **build}, "reference", "001")
        frames=journey_browser.manual(send,task["steps"],"001")
        result=send("oracle",group=group,id=task["id"])
    if type(result.get("defect")) is not bool or not result.get("evidence"):
        raise ValueError("정답을 확인할 수 없는 경로입니다.")
    return dict(group=group,id=task["id"],version=build["version"],
                trace=[s["action"]["sig"] for s in frames],**result)


def run(independent):
    groups = ("d","e") if independent else ("a/fresh/folio","b","c/fresh")
    dest = BASE / ("independent.json" if independent else "preflight.json")
    items = [(g,t,v) for g in groups for t in json.loads((BASE/g/"cases.json").read_bytes())
             for v in t["versions"]]
    with ThreadPoolExecutor(3) as pool:
        results = list(pool.map(reference,items))
    content=json.dumps(results,ensure_ascii=False)
    if dest.exists() and dest.read_text()!=content:
        other=dest.with_suffix(".recheck.json")
        other.write_text(content)
        raise ValueError(f"기존 기준과 달라 새 결과를 {other.name}에 분리했습니다.")
    dest.write_text(content)
    print(f"{dest.name} · {len(results)} cases · {sum(r['defect'] for r in results)} positive")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--independent",action="store_true")
    run(p.parse_args().independent)
