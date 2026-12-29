"""Read-only Fold QA report verification. No Playwright, model or server required."""

import argparse
import hashlib
import json
import math
import re
import sys
from pathlib import Path

VERSIONS = ("c9a4620", "4142daa")
METHODS = ("playwright", "hybrid", "ai", "generic", "assisted")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def decisions(row):
    sid = row["id"]
    checks = row["checks"]
    require(isinstance(checks, list) and checks, f"{sid} 검사 기록 누락")
    for check in checks:
        require(check["source"] in ("common", "scenario") and type(check["passed"]) is bool,
                f"{sid} 검사 결과 형식 오류")
    common = any(not c["passed"] for c in checks if c["source"] == "common")
    full = any(not c["passed"] for c in checks)
    visual = row["ai"]["defect"]
    require(visual is None or type(visual) is bool, f"{sid} AI 판정 형식 오류")
    # An abstention never adds an alert. Count every case in the denominators.
    alert = visual is True
    expected = dict(playwright=full, generic=common, ai=alert,
                    hybrid=full or alert, assisted=common or alert)
    if "probe" in row:
        p=row["probe"]
        decision=p["defect"]
        require(decision is None or type(decision) is bool, f"{sid} DOM 판정 오류")
        cost=p["ms"]+p["plan_ms"]
        require(p["ms"]>=0 and p["plan_ms"]>=0, f"{sid} 검사 시간 오류")
        if decision is None:
            decision=alert
            cost+=row["ai"]["ms"]
        expected.update(explored=common or decision, verified=full or decision)
        for method,base in (("explored","generic"),("verified","playwright")):
            require(row[method]["ms"]==round(row[base]["ms"]+cost,2),f"{sid} 검사 시간 불일치")
    for name, value in expected.items():
        result = row[name]
        if name != "ai":
            require(result["defect"] is value, f"{sid} {name} 판정과 검사 근거 불일치")
        ms = result["ms"]
        require(type(ms) in (float, int) and math.isfinite(ms) and ms >= 0,
                f"{sid} {name} 검증 시간 오류")
    return expected


def verify_images(directory, row):
    for step in ("before", "after"):
        file = directory / f'{row["id"]}-{step}.jpg'
        require(not file.is_symlink() and file.is_file(), f"{file.name} 이미지 누락")
        with file.open("rb") as f:
            digest = hashlib.file_digest(f, "sha256").hexdigest()
        require(digest == row["images"][step], f"{file.name} SHA-256 불일치")


def percentage(n, total):
    return round(n * 100 / total, 2) if total else None


def verify(path):
    path = Path(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict) and data.get("mode") == "fold" and data.get("status") == "complete",
            "완료된 Fold QA 기록이 필요합니다.")
    cases = data.get("cases")
    require(isinstance(cases, list) and cases, "시나리오 기록 누락")
    seen, scenarios = set(), {}
    v2="explored" in data["summary"] or "regression" in data
    methods=METHODS+(("explored","verified") if v2 else ())
    summary = {name: dict(tp=0, tn=0, fp=0, fn=0) for name in methods}
    try:
        for row in cases:
            require(("probe" in row)==v2,"DOM 측정 누락")
            sid, scenario, version = row["id"], row["scenario"], row["version"]
            require(re.fullmatch(r"[0-9]{3,}", sid) and sid not in seen, "화면 번호 오류 또는 중복")
            seen.add(sid)
            require(re.fullmatch(r"[A-Za-z0-9_.-]+", scenario), f"{sid} 시나리오 이름 오류")
            pair = scenarios.setdefault(scenario, {})
            require(version in VERSIONS and version not in pair, f"{sid} 버전 오류 또는 중복")
            truth = row["truth"]
            require(type(truth) is bool, f"{sid} 기준 판정 오류")
            pair[version] = truth
            verify_images(path.parent, row)
            for name, predicted in decisions(row).items():
                key = ("t" if predicted == truth else "f") + ("p" if predicted else "n")
                summary[name][key] += 1
        if v2:
            replay=data["regression"]
            plans={(c["scenario"],c["probe"]["kind"]) for c in cases if c["probe"]["defect"] is True}
            records=replay["results"]
            require(replay["generated"]==len(records)==len(plans),"회귀 검사 개수 불일치")
            require({(r["scenario"],r["kind"]) for r in records}==plans,"회귀 대상 불일치")
            require(all(r[key] in ("pass","fail","error") for r in records for key in ("before","after")),
                    "회귀 실행 상태 오류")
            if plans:
                file=path.with_name("regression.mjs")
                require(file.is_file() and not file.is_symlink() and
                        hashlib.sha256(file.read_bytes()).hexdigest()==replay["sha256"],"테스트 파일 변경")
            for name in ("explored","verified"):
                total=sum(c[name]["ms"] for c in cases)+data["summary"]["browser_ms"]+data["summary"]["load_ms"]
                require(round(total,2)==data["summary"][name]["total_ms"],f"{name} 전체 시간 불일치")
        warnings = []
        for scenario, pair in scenarios.items():
            require(set(pair) == set(VERSIONS), f"{scenario} 버전 쌍 누락")
            if len(set(pair.values())) == 1:
                label = "결함" if pair[VERSIONS[0]] else "정상"
                warnings.append(f"{scenario} 두 버전의 기준 판정이 모두 {label}입니다.")
        for name, stats in summary.items():
            stats["recall"] = percentage(stats["tp"], stats["tp"] + stats["fn"])
            stats["fpr"] = percentage(stats["fp"], stats["fp"] + stats["tn"])
            saved = data["summary"][name]
            for key, actual in stats.items():
                reported = saved[key]
                require(type(reported) is not bool and actual == reported, f"{name}.{key} 집계 불일치")
    except (KeyError, TypeError, OverflowError) as exc:
        raise ValueError(f"검증 기록 형식 오류 {exc}") from exc
    return dict(scenarios=len(scenarios), cases=len(cases), images=len(cases)*2,
                summary=summary, warnings=warnings)


def main():
    parser = argparse.ArgumentParser(description="Fold 변경 전후 화면과 QA 지표 검산")
    parser.add_argument("report", type=Path, help="report.json 경로")
    args = parser.parse_args()
    try:
        result = verify(args.report)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    for message in result["warnings"]:
        print(f"주의  {message}", file=sys.stderr)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
