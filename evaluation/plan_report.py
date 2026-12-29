"""Offline, audit-gated report for paired plan verification. No product imports."""

import base64
import json
import math
import re
from collections import Counter
from html import escape
from pathlib import Path

from evaluation.functional_report import (
    GAPS,
    LABELS,
    METHODS,
    RATES,
    label,
    link,
    read,
    table,
)
from evaluation.verify_plan import verify

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "artifacts/plancheck"
CASES = WORK / "holdout"

FILTERS = {
    "verified": "재현 성공",
    "both": "전후 모두 정답",
    "fp": "수정본 오탐",
    "unknown": "미판정 포함",
    "plan": "계획 복구 시도",
    "browser": "브라우저 복구 시도",
    "css": "CSS 필터 결함",
}


def get_report(dev):
    audit = verify(dev=dev)
    report = read(ROOT / ".local/journeys" / audit["id"] / "report.json")
    assert report["summary"] == audit["summary"]
    return report


def gap(row, method, refs):
    d = row[method]
    expected = refs[row["version"]]["events"]
    if d.get("error"):
        return GAPS[0]
    if not d.get("plan"):
        return GAPS[1]
    if not d["route"]:
        return GAPS[2]
    if d["route"] != expected:
        return GAPS[3]
    return GAPS[4]


def metrics(pairs, method, refs):
    rows = [r for pair in pairs for r in pair]
    items = [r[method] for r in rows]
    test = "previous_regression" if method == "previous" else "regression"
    tests = [r[test] for r in rows if r.get(test)]
    retries = [r for r in rows if r[method].get("retries")]
    gaps = Counter(gap(r, method, refs) for r in rows if r[method]["defect"] is None)
    times = sorted(d["ms"] for d in items)
    return {
        "count": len(rows),
        "positives": len(pairs),
        "negatives": len(pairs),
        "tp": sum(a[method]["defect"] is True for a, b in pairs),
        "fp": sum(b[method]["raw"] is True for a, b in pairs),
        "tn": sum(b[method]["defect"] is False for a, b in pairs),
        "off_route_fp": sum(
            b[method]["raw"] is True and not b[method]["reached"] for a, b in pairs
        ),
        "both": sum(
            a[method]["defect"] is True and b[method]["defect"] is False
            for a, b in pairs
        ),
        "double": sum(
            a[method]["defect"] is True and b[method]["defect"] is True
            for a, b in pairs
        ),
        "generated": len(tests),
        "verified": sum(t["verified"] for t in tests),
        "unresolved": sum(gaps.values()),
        "gaps": dict(gaps),
        "retry_count": len(retries),
        "recovery_successes": sum(
            r[method]["reached"] and r[method]["defect"] is r["truth"] for r in retries
        ),
        "avg_excluding_load_ms": round(sum(times) / len(times), 2),
        "p95_excluding_load_ms": times[math.ceil(0.95 * len(times)) - 1],
    }


def card_part(row, base):
    data = []
    for m, name in METHODS.items():
        d = row[m]
        meta = row.get("regression" if m == "agent" else "previous_regression")
        detail = ""
        if meta:
            outcome = {"red": "실패", "green": "통과", "error": "실행 오류"}
            result = "재현 성공" if meta["verified"] else "재현 조건 미충족"
            detail = f"<small>{result} · 수정 전 {outcome[meta['before']['status']]} / 수정 후 {outcome[meta['after']['status']]}</small>"
        if m == "agent" and d.get("retries"):
            first = d["retries"][0]
            stage = "계획" if first["stage"] == "plan" else "브라우저"
            status = (
                "성공"
                if d["reached"] and d["defect"] is row["truth"]
                else "미판정"
                if d["defect"] is None
                else "오판"
            )
            detail += f'<small class="retry">{stage} 복구 · {status}<br>{escape(first["reason"])}<br>→ {escape(first["strategy"])}</small>'
        data.append(
            f"<p><b>{name} · {label(row, m)} · {d['ms'] / 1000:.2f}초</b><br>{escape(d['reason'])}{detail}</p>"
        )
    image = base64.b64encode(
        (CASES / "shots" / (row["version"] + ".jpg")).read_bytes()
    ).decode()
    text = "수정 전" if row["truth"] else "수정 후"
    return f"""<section><h4>{text}</h4><a href="{base + row["id"]}">검사 경로 보기 ↗</a>
<p class="evidence">{escape(row["evidence"])}</p><img loading="lazy" alt="{text} 독립 재현 화면" src="data:image/jpeg;base64,{image}">{"".join(data)}</section>"""


def cards(pairs, css, base, followup):
    output, counts = [], Counter()
    for a, b in pairs:
        tags = []
        if a.get("regression", {}).get("verified"):
            tags.append("verified")
        if a["agent"]["defect"] is True and b["agent"]["defect"] is False:
            tags.append("both")
        if b["agent"]["raw"] is True:
            tags.append("fp")
        if any(r["agent"]["defect"] is None for r in (a, b)):
            tags.append("unknown")
        tags.extend(
            sorted(
                {v["stage"] for row in (a, b) for v in row["agent"].get("retries", [])}
            )
        )
        why = css.get(a["scenario"])
        if why:
            tags.append("css")
        revisit = ""
        if followup:
            rerun = [followup["cases"][int(row["id"]) - 1] for row in (a, b)]
            changed = any(
                label(old, "agent") != label(new, "agent")
                for old, new in zip((a, b), rerun, strict=True)
            )
            if changed:
                tags.append("changed")
            extra = " · 판정 변경" if changed else ""
            revisit = (
                f'<p class="again"><b>보완 후 재검사{extra}</b>　'
                + " → ".join(
                    f'<a href="{link(followup["id"]) + row["id"]}">{label(row, "agent")} ↗</a>'
                    for row in rerun
                )
                + "</p>"
            )
        counts.update(tags)
        note = '<p class="note">' + escape(why) + "</p>" if why else ""
        category = a["category"]
        output.append(f"""<details data-c="{category}" data-type="{" ".join(tags)}"><summary>
<span><small>{escape(a["project"])}　/　{LABELS[category]}</small><strong>{escape(a["title"])}</strong></span>
<span>{label(a, "agent")} → {label(b, "agent")}</span></summary>
<div class="info"><p lang="en">{escape(a["goal"])}</p><a rel="noreferrer" href="{escape(a["source"])}">원본 수정 내역 ↗</a>{note}{revisit}
<div class="pair">{card_part(a, base)}{card_part(b, base)}</div></div></details>""")
    options = "".join(
        f'<option value="{k}">{v} {counts[k]}</option>' for k, v in FILTERS.items()
    )
    if followup:
        options += f'<option value="changed">보완 후 변경 {counts["changed"]}</option>'
    return "".join(output), options


def domains(stats):
    rows = []
    for k, name in {
        **LABELS,
        "css": "CSS 필터 결함",
        "other": "CSS 제외",
        "path": "하위 경로 로딩",
        "mixed": "두 그룹 제외",
    }.items():
        for m, label_ in METHODS.items():
            v = stats[k][m]
            title = (
                f'<th rowspan="2">{name}<small>{v["positives"]}쌍</small></th>'
                if m == "previous"
                else ""
            )
            values = "".join(
                f"<td>{v[x]}/{v[y]}</td>" if v[y] else "<td>—</td>" for _, x, y in RATES
            )
            rows.append(
                f'<tr class="{m}">{title}<td>{label_}</td>{values}<td>{v["avg_excluding_load_ms"] / 1000:.2f}초</td></tr>'
            )
    return "".join(rows)


def retries(rows, agent_only=False):
    stats = {}
    lines = []
    for stage, name in [
        ("previous", "기존 · 재계획"),
        ("plan", "신규 · 실행 전 계획"),
        ("browser", "신규 · 조작 및 관찰"),
    ]:
        if agent_only and stage == "previous":
            continue
        key = "previous" if stage == "previous" else "agent"
        items = [
            (r[key], r["truth"])
            for r in rows
            if r[key].get("retries")
            and r[key]["retries"][0].get("stage", "previous") == stage
        ]
        count = len(items)
        correct = sum(d["reached"] and d["defect"] is truth for d, truth in items)
        skipped = sum(d["defect"] is None for d, _ in items)
        wrong = count - skipped - correct
        elapsed = round(
            sum(d["ms"] - d["retries"][0]["initial_ms"] for d, _ in items), 2
        )
        stats[stage] = {
            "attempts": count,
            "correct": correct,
            "wrong": wrong,
            "unresolved": skipped,
            "ms": elapsed,
        }
        ratio = f"{correct / count:.1%}" if count else "—"
        lines.append(
            f"<tr><th>{name}</th><td>{count}</td><td>{correct}</td><td>{wrong}</td><td>{skipped}</td><td>{ratio}</td><td>{elapsed / 1000:.2f}초</td></tr>"
        )
    return stats, "".join(lines)


def examples(report, base):
    path = WORK / "observations.json"
    if not path.is_file():
        return ""
    examples = read(path)
    assert report["id"] == examples["id"]
    body = ["<h2>실제 실행 기록</h2>"]
    for sid, build, title, detail in examples["examples"]:
        row = next(
            r for r in report["cases"] if r["scenario"] == sid and r["build"] == build
        )
        body.append(
            f'<p class="sample"><a href="{base + row["id"]}">{escape(title)} ↗</a><br>{escape(detail)}</p>'
        )
    return "".join(body)


def followup_summary(report, refs, original):
    marker = WORK / "post/tracking.json"
    if not marker.is_file():
        return "", None
    audit = verify(followup=True)
    recheck = read(ROOT / ".local/journeys" / audit["id"] / "report.json")
    tracking = read(marker)
    assert recheck["observed_cohort"] == report["id"]
    rows = recheck["cases"]
    assert [r["version"] for r in rows] == [r["version"] for r in report["cases"]]
    pairs = list(zip(rows[::2], rows[1::2], strict=True))
    after = metrics(pairs, "agent", refs)
    summary = audit["summary"]["agent"]
    for k in after.keys() & summary.keys():
        assert after[k] == summary[k]
    stats, recovery_rows = retries(rows, agent_only=True)
    domains_after = {
        c: metrics([p for p in pairs if p[0]["category"] == c], "agent", refs)
        for c in LABELS
    }
    per_category = "".join(
        f"<tr><th>{LABELS[k]}</th><td>{d['tp']}/{d['positives']}</td><td>{d['fp']}/{d['negatives']}</td><td>{d['verified']}/{d['generated']}</td><td>{d['unresolved']}/{d['count']}</td><td>{d['both']}/{d['positives']}</td></tr>"
        for k, d in domains_after.items()
    )
    (WORK / "post/breakdown.json").write_text(
        json.dumps(
            dict(all=after, recovery=stats, categories=domains_after),
            ensure_ascii=False,
            indent=2,
        )
    )

    def history(scenario, truth):
        return link(audit["id"]) + next(
            row["id"]
            for row in rows
            if row["scenario"] == scenario and row["truth"] == truth
        )

    data = table(
        {"previous": report["summary"]["agent"], "agent": summary},
        {"previous": original, "agent": after},
    )
    return (
        f"""<h2 id="again">보완 후 같은 33건 재검사</h2>
<p class="note">최초 결과를 확인한 뒤 선택지와 클릭 대상, 항목별 수량, 표시 이름과 값, 재요청 방식을 고쳤습니다. 여기서는 이미 본 66개 화면을 모두 다시 실행했습니다. 위 최초 비교와 분리한 개발용 수치이며, 새 프로젝트에 일반화되는지는 아직 확인하지 않았습니다.</p>
<div class="scroll"><table class="scores"><thead><tr><th>항목</th><th>첫 검증기</th><th>보완 후</th></tr></thead><tbody>{data}</tbody></table></div>
<p class="hint">보완 후 수정 전후를 모두 맞힌 프로젝트는 {after["both"]}개입니다. 계획 복구는 {stats["plan"]["attempts"]}회 중 {stats["plan"]["correct"]}회, 브라우저 복구는 {stats["browser"]["attempts"]}회 중 {stats["browser"]["correct"]}회 성공했습니다.</p>
<div class="scroll" tabindex="0" aria-label="재검사 복구 단계별 결과"><table class="domain"><thead><tr><th>보완 후 단계</th><th>시도</th><th>성공</th><th>오판</th><th>미판정</th><th>성공률</th><th>추가 시간</th></tr></thead><tbody>{recovery_rows}</tbody></table></div>
<p class="hint">과제별로 결과 차이가 큽니다. 데이터 변경에서는 수정본 4개 중 미판정이 있어 오탐 0건만으로 신뢰도를 판단하기 어렵습니다.</p>
<div class="scroll" tabindex="0" aria-label="재검사 기능별 결과"><table class="domain"><thead><tr><th>보완 후 기능</th><th>탐지</th><th>오탐</th><th>재현</th><th>미판정</th><th>전후 모두 정답</th></tr></thead><tbody>{per_category}</tbody></table></div>
<p class="hint"><a href="{history("study-progress", False)}">학습 현황 ↗</a>　항목명 옆의 329와 9를 개별적으로 확인해 판정을 복구했습니다. <a href="{history("az-topics", True)}">분류 필터 ↗</a>　결함 화면에서 버튼 묶음을 특정하지 못해 미판정으로 남았습니다. <a href="{history("property-broker", False)}">매물 상세 ↗</a>　정상 화면에서 중개업체 이름이 있는 영역을 제대로 찾지 못해 오탐이 생겼습니다.</p>
<p><a href="{link(audit["id"])}001">재검사 66개 기록 ↗</a>　<a href="{escape(tracking["url"])}">재검사 MLflow ↗</a></p>""",
        recheck,
    )


def render(report, dev):
    provenance = read(WORK / "sources.json")
    css = {s["id"]: s["reason"] for s in read(WORK / "css-families.json")}
    paths = set(read(WORK / "path-families.json"))
    refs = {r["version"]: r for r in read(CASES / "reference.json")}
    rows = report["cases"]
    pairs = list(zip(rows[::2], rows[1::2], strict=True))
    assert [a["scenario"] for a, b in pairs] == [
        r["id"] for r in provenance["eligible"]
    ]
    assert all(
        a["truth"] and not b["truth"] and a["scenario"] == b["scenario"]
        for a, b in pairs
    )
    assert len(dev["cases"]) == 66 and set(refs).isdisjoint(
        r["version"] for r in dev["cases"]
    )
    groups = {c: [p for p in pairs if p[0]["category"] == c] for c in LABELS}
    groups.update(
        all=pairs,
        path=[p for p in pairs if p[0]["scenario"] in paths],
        mixed=[
            p
            for p in pairs
            if p[0]["scenario"] not in paths and p[0]["scenario"] not in css
        ],
        css=[p for p in pairs if p[0]["scenario"] in css],
        other=[p for p in pairs if p[0]["scenario"] not in css],
    )
    assert {p[0]["scenario"] for p in groups["path"]} == paths and paths.isdisjoint(css)
    assert len(groups["css"]) == len(css) > 0
    stats = {k: {m: metrics(s, m, refs) for m in METHODS} for k, s in groups.items()}
    full = stats["all"]
    for m, d in full.items():
        ref = report["summary"][m]
        for k in d.keys() & ref.keys():
            assert d[k] == ref[k], (k, m, d[k], ref[k])

    retry, recovery = retries(rows)
    stats["retry_diagnostics"] = retry
    assert (
        retry["plan"]["attempts"] + retry["browser"]["attempts"]
        == full["agent"]["retry_count"]
    )
    assert (
        retry["plan"]["correct"] + retry["browser"]["correct"]
        == full["agent"]["recovery_successes"]
    )
    constrained = sum(
        bool(r["agent"].get("validation", [{}])[0].get("evidence")) for r in rows
    )
    elapsed = sum(r["agent"].get("review", {}).get("ms", 0) for r in rows)
    base = link(report["id"])
    filters = "".join(
        f'<button data-c="{c}" aria-pressed="{str(c == "all").lower()}">{title} {len(groups[c])}</button>'
        for c, title in {"all": "전체", **LABELS}.items()
    )
    comparison, latest = followup_summary(report, refs, full["agent"])
    body, options = cards(pairs, css, base, latest)
    gaps = "".join(
        "<tr><th>"
        + name
        + "</th>"
        + "".join(f"<td>{d['gaps'].get(name, 0)}건</td>" for d in full.values())
        + "</tr>"
        for name in GAPS
    )
    a, b = full["previous"], full["agent"]
    d = dev["summary"]["agent"]
    fields = {
        "EXAMPLES": examples(report, base),
        "AFTER": comparison,
        "JUMP": '<a href="#again">보완 후 재검사 ↓</a>' if latest else "",
        "OLDERRORS": sum(
            r.get("previous_regression", {}).get(k, {}).get("status") == "error"
            for r in rows
            for k in ("before", "after")
        ),
        "NEWERRORS": sum(
            r.get("regression", {}).get(k, {}).get("status") == "error"
            for r in rows
            for k in ("before", "after")
        ),
        "ROWS": table(report["summary"], full),
        "DOMAINS": domains(stats),
        "CARDS": body,
        "OPTIONS": options,
        "LINK": base + "001",
        "DEVLINK": link(dev["id"]) + "001",
        "TRACK": escape(report["mlflow"]),
        "COUNT": len(pairs),
        "BUILDS": len(rows),
        "BEFORE": a["both"],
        "BOTH": b["both"],
        "CLEARS": b["tn"],
        "TP": b["tp"],
        "FP": b["fp"],
        "VERIFIED": b["verified"],
        "RECOVERY": recovery,
        "CONSTRAINED": constrained,
        "REVIEWMS": f"{elapsed:.1f}",
        "PREOFF": a["off_route_fp"],
        "OFF": b["off_route_fp"],
        "PREDOUBLE": a["double"],
        "DOUBLE": b["double"],
        "DEVTP": d["tp"],
        "DEVFP": d["fp"],
        "DEVUN": d["unresolved"],
        "DEVGEN": d["generated"],
        "DEVOK": d["verified"],
        "PATH": len(paths),
        "MIXED": len(groups["mixed"]),
        "MIXPRE": stats["mixed"]["previous"]["tp"],
        "MIXNEW": stats["mixed"]["agent"]["tp"],
        "CSS": len(css),
        "REST": len(groups["other"]),
        "PREOTHER": stats["other"]["previous"]["tp"],
        "OTHER": stats["other"]["agent"]["tp"],
        "PRIOR": provenance["prior_ids"],
        "ID": report["id"],
        "PIN": report["protocol"]["runner_sha256"],
        "GAPS": gaps,
        "FILTERS": filters,
    }
    template = (ROOT / "evaluation/plan_template.html").read_text()
    html = re.sub("@@([A-Z]+)@@", lambda x: str(fields[x[1]]), template)
    (WORK / "report.html").write_text(html)
    (WORK / "breakdown.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2, allow_nan=False)
    )
    return full


if __name__ == "__main__":
    print(
        json.dumps(
            render(get_report(False), get_report(True)), indent=2, ensure_ascii=False
        )
    )
