"""Independent, conservative goal reader. No model output, project name, URL or oracle
is available when deriving the constraints. Matching and repair happen afterwards.
"""

from copy import deepcopy
import re
import unicodedata

import functional as base

NUMBERS = (*base.NUMBERS, "no", "none")
NUM = r"(?:\d{1,5}|" + "|".join(NUMBERS) + ")"
NOUN = (
    "cards?|results?|products?|projects?|posts?|items?|entries|matches|books?|records?|"
    "events?|rows?|orders?|tools?|articles?|images?|pictures?|trades?|drawings?|games?|"
    "buttons?|patterns?|tasks?|courses?|dishes|sections?|effects?|listings?|tickets?|tiles?|"
    "photos?|recipes?|works?|videos?|contacts?|links?|options?|files?|students?|jobs?"
)
COUNT = re.compile(
    r"\b("
    + NUM
    + r")\s+(?:(?!and\b|or\b|then\b|should\b|seconds?\b|must\b)[\w-]+\s+){0,3}("
    + NOUN
    + r")\b",
    re.I,
)
CLICK = re.compile(
    r"""(?:^|[.;,]\s*|\bthen\s+|\band\s+|\s+)(?:click|select|choose|tap|open|toggle|press)\s+(?:on\s+)?(?:the\s+)?(?:["“]([^"”]+)["”]|([^.,;\n]{1,100}?)(?=\s+(?:in|on|from|using|under|for|once|twice|then|until|and then|and (?:select|click|enter|wait|press|type|open|check|clear|choose)|as the|to open)\b|[.,;\n]|$))""",
    re.I,
)
KEYS = "Enter Tab Escape Space Backspace Home End ArrowLeft ArrowRight ArrowUp ArrowDown Shift+Tab".split()
PRIORITY = (
    "unsafe",
    "sequence",
    "input",
    "target",
    "polarity",
    "expectation",
    "timing",
    "state",
)
LABEL = dict(
    unsafe="허용되지 않은 동작",
    sequence="요청과 조작 순서 불일치",
    input="입력 또는 선택값 불일치",
    target="요청한 대상과 실제 후보 불일치",
    polarity="표시와 숨김 조건 반전",
    expectation="기대 결과 누락 또는 불일치",
    timing="대기 시간 불일치",
    state="상태 조건 누락 또는 불일치",
    replan="계획 형식 또는 근거 부족",
    binding="조작 대상 불명확",
    loading="화면 전환 지연",
    observation="결과 대상 불명확",
)


def norm(s):
    return base.norm(unicodedata.normalize("NFKC", str(s)))


def number(s):
    s = s.lower()
    return int(s) if s.isdecimal() else 0 if s in ("no", "none") else NUMBERS.index(s)


def name_key(s):
    # Only discount a trailing UI counter when a label contains other characters.
    return re.sub(r"\s+\d+$", "", norm(s)) or norm(s)


def literal(s):
    return s.strip(" \t.,:;“”\"'")


def constraints(goal, controls):
    evidence = []

    def add(kind, **fields):
        item = dict(kind=kind, **fields)
        if item not in evidence:
            evidence.append(item)

    def resolve(text):
        s = name_key(text)
        matches = [
            c
            for c in controls
            if c["kind"] in ("check", "click") and name_key(c["name"]) == s
        ]
        if len(matches) == 1:
            return matches[0]
        return None

    for m in CLICK.finditer(goal):
        s = literal(m[1] or m[2])
        if re.search(
            r"\b(?:avoid|never|do not|don't|without)\s*$", goal[: m.start()], re.I
        ):
            continue
        if any(s.casefold() == k.casefold() for k in KEYS):
            continue
        # A native option and an unrelated button can have the same name.
        # "Select" alone cannot force the latter when the option exists.
        if re.search(r"\b(?:select|choose)\b", m[0], re.I) and any(
            c["kind"] == "select"
            and any(norm(opt) == norm(s) for opt in c.get("options", ()))
            for c in controls
        ):
            continue
        target = resolve(s) or resolve(
            re.sub(r"\s+(?:button|filter|tab|link|chip)$", "", s, flags=re.I)
        )
        if target:
            add(
                "click",
                index=target["i"],
                name=target["name"],
                offset=m.start(),
                repeat=2 if re.match(r"\s+twice\b", goal[m.end() :], re.I) else 1,
            )
    for m in re.finditer(
        r"([가-힣A-Za-z0-9_-]+?)(?:을|를)\s*(?:클릭|선택|누르|눌)", goal
    ):
        c = resolve(m[1])
        if c:
            add("click", index=c["i"], name=c["name"], offset=m.start(), repeat=1)
    for m in re.finditer(
        r'\b(?:type|enter|fill(?: in)?|input|search for|paste)\s+["“]([^"”]+)["”]',
        goal,
        re.I,
    ):
        add("fill", value=m[1], offset=m.start())
    for m in re.finditer(
        r"\b(?:clear|empty|erase)\s+(?:the\s+)?([^,.;]{1,55}?)(?:\s+field)?(?=[,.;]|$)",
        goal,
        re.I,
    ):
        candidates = [
            x for x in controls if x["kind"] == "edit" and norm(m[1]) == norm(x["name"])
        ]
        if len(candidates) == 1:
            add(
                "clear",
                value="",
                index=candidates[0]["i"],
                name=candidates[0]["name"],
                offset=m.start(),
            )
    for m in re.finditer(
        r"\b(?:press|hit)\s+(" + "|".join(map(re.escape, KEYS)) + r")\b", goal, re.I
    ):
        add(
            "press",
            value=next(k for k in KEYS if k.lower() == m[1].lower()),
            offset=m.start(),
        )
    for m in re.finditer(
        r"(?:\bwait\s+(?:for\s+)?("
        + NUM
        + r")\s*(ms|milliseconds?|seconds?|s)\b|(\d+)\s*초\s*(?:대기|기다))",
        goal,
        re.I,
    ):
        add(
            "wait",
            offset=m.start(),
            value=number(m[1] or m[3])
            * (1 if (m[2] or "").lower().startswith("m") else 1000),
        )
    # Quoted strings are indivisible. A negative word inside a quotation is not negation.
    masked = re.sub(r'["“][^"”]+["”]', lambda m: " " * len(m[0]), goal)
    for m in re.finditer(r'["“]([^"”]{1,180})["”]', goal):
        before = re.split(
            r"[.;!?]\s+|,\s*(?:then|and)\s+|\band (?:the |a )?(?=message|text|notice)",
            masked[: m.start()],
            flags=re.I,
        )[-1][-100:]
        after = re.split(
            r"[.;!?]\s+|,|\band\b", masked[m.end() :], maxsplit=1, flags=re.I
        )[0][:55]
        if any(x["kind"] == "fill" and x["value"] == m[1] for x in evidence):
            continue
        if re.search(
            r"\b(?:click|tap|select|choose|enter|type|fill|press|open|pick|search for)\s*(?:the\s*)?$",
            before,
            re.I,
        ):
            continue
        if re.search(
            r"\b(?:message|text|read|say|show|display|include|contain|visible|appear|disappear|see|hide|hidden|expect|notice|heading|warning|title|error)\b|문구|표시|보여|보이|사라|숨",
            before + " " + after,
            re.I,
        ):
            negative = bool(
                re.search(
                    r"\b(?:never|no longer|not|without|absent|disappear|hidden|hide|no such)\b|사라|숨|않|없",
                    before + " " + after,
                    re.I,
                )
            )
            add("absent" if negative else "text", target=m[1])
    for m in re.finditer(
        r"\b(?:should|must)\s+(?:also\s+)?(?:include|show|display|contain|offer)\s+(?:an? |the )?([A-Z][\w&-]*(?: [A-Z][\w&-]*){0,5}) (?:button|card|link|option)\b",
        masked,
    ):
        add("text", target=m[1])
    for section in re.split(r"(?<=[.!?])\s+|;\s*", masked):
        if not re.search(
            r"\b(?:should|must|expect|visible|remain|only|exactly|show|display|result|see)\b|개|건",
            section,
            re.I,
        ):
            continue
        for m in COUNT.finditer(section):
            if re.search(
                r"\b(?:first|last|top|per|page|type|enter|input|add|choose|select|click|showing)\s*$",
                section[: m.start()],
                re.I,
            ):
                continue
            if re.search(
                r"\b(?:at least|at most|more than|fewer than|up to)\s*$",
                section[: m.start()],
                re.I,
            ):
                continue
            if re.search(r"\bfilters?\b", m[0], re.I) and not re.fullmatch(
                "buttons?", m[2], re.I
            ):
                continue
            add("count", target=m[2], value=str(number(m[1])))
        for m in re.finditer(
            r"(결과|항목|상품|카드|게시물|목록|행)(?:는|이|가|은)?\s*(\d+)\s*(?:개|건)",
            section,
        ):
            add("count", target=m[1], value=m[2])
    for m in re.finditer(
        r"(?:^|[.!?]\s+|,\s*|\band\s+)(?:the\s+)?([^.!?,]{1,45}?)\s+(?:button|control|field)\s+(?:should|must)\s+(?:be|remain|become|stay)\s+(disabled|enabled)\b",
        goal,
        re.I,
    ):
        add(m[2].lower(), target=literal(m[1]))
    if re.search(
        r"\b(?:loader|loading (?:screen|overlay|indicator|spinner)|splash screen|spinner)\b.{0,50}\b(?:disappear|gone|hidden|vanish|go away|removed)\b|로딩.{0,20}사라",
        goal,
        re.I,
    ):
        add("ready", target="")
    return evidence


def anchored(c, goal):
    if c["kind"] not in ("text", "absent"):
        return True
    target, value = norm(c["target"]), norm(c.get("value", ""))
    if not target or target not in norm(goal):
        return False
    if not value:
        return True
    # Do not accept a model-supplied third text field without a matching
    # label/value relationship in the request.
    return c["kind"] == "text" and bool(
        re.search(
            re.escape(target)
            + r"\s+(?:should|must)\s+(?:show|display|read|contain)\s+"
            + re.escape(value)
            + r"(?:\s|$)",
            norm(goal),
        )
    )


def inspect(plan, spec, controls, goal):
    """Return reasons plus a proposed patch. Caller must review the patch again."""
    fixed = deepcopy(plan)
    acts, checks = fixed["actions"], fixed["checks"]
    issues = []

    def issue(tag):
        if tag not in issues:
            issues.append(tag)

    requirements = sorted((x for x in spec if "offset" in x), key=lambda x: x["offset"])
    clicks = [a for a in acts if a["op"] == "click"]
    pins = [x for x in requirements if x["kind"] == "click" for _ in range(x["repeat"])]
    explicit = {x["index"] for x in pins}
    by_id = {x["i"]: x for x in controls}
    if (
        clicks
        and pins
        and len(clicks) > len(pins)
        and not re.search(
            r"\b(?:dismiss|double|add|open|close|hide|save|submit|check|uncheck)\b",
            goal,
            re.I,
        )
    ):
        verbs = len(
            re.findall(
                r"\b(?:click|choose|select|tap|press|toggle)\b|클릭|선택|누르|눌",
                goal,
                re.I,
            )
        )
        if len(clicks) > verbs and any(
            a.get("i") not in explicit
            and not (norm(a.get("name")) and norm(a["name"]) in norm(goal))
            for a in clicks
        ):
            issue("sequence")
    if len(pins) == len(clicks) and pins:
        for a, p in zip(clicks, pins):
            if (
                a.get("i") != p["index"]
                or norm(a.get("name", "")) != norm(p["name"])
                and not (norm(a.get("name", "")) and norm(a["name"]) in norm(p["name"]))
            ):
                issue("target")
                a.update(base.reference(str(p["index"]), controls, p["name"]))
    elif pins and (
        any(not any(a.get("i") == k for a in clicks) for k in explicit)
        or len(pins) > len(clicks)
    ):
        issue("sequence")
    if clicks:
        for a in clicks:
            node = by_id.get(a.get("i"))
            if (
                node
                and node.get("type") == "submit"
                and a.get("i") not in explicit
                and norm(node["name"]) not in norm(goal)
                and not re.search(
                    r"\b(?:submit|send|save|add|register|join|confirm|search|apply|sign up|subscribe)\b|저장|등록|제출|검색|확인|전송",
                    goal,
                    re.I,
                )
            ):
                issue("unsafe")
    for op in ["fill", "wait", "press"]:
        req = [x for x in requirements if x["kind"] == op]
        actual = [a for a in acts if a["op"] == op]
        if not req:
            continue
        if op == "fill":
            actual = [a for a in actual if a["value"] != ""]
        if len(req) == len(actual):
            for r, a in zip(req, actual):
                if r["value"] != a["value"]:
                    issue("timing" if op == "wait" else "input")
                    a["value"] = r["value"]
        elif any(x["value"] not in [a["value"] for a in actual] for x in req):
            issue("sequence")
    for req in requirements:
        if req["kind"] == "clear" and not any(
            a["op"] == "fill" and a.get("i") == req["index"] and a["value"] == ""
            for a in acts
        ):
            issue("input")
            if (
                len(acts) < 6
                and req == requirements[-1]
                and any(a["op"] == "fill" and a.get("i") == req["index"] for a in acts)
            ):
                acts.append(
                    dict(
                        op="fill",
                        value="",
                        **base.reference(str(req["index"]), controls, req["name"]),
                    )
                )
    expected = [
        "fill" if x["kind"] == "clear" else x["kind"]
        for x in requirements
        for _ in range(x.get("repeat", 1))
    ]
    if len(expected) == len(acts) and expected != [a["op"] for a in acts]:
        issue("sequence")
    for a in acts:
        node = by_id.get(a.get("i"))
        if (
            a["op"] == "click"
            and node
            and re.search(
                r"\b(?:do not|never|without)\s+(?:click(?:ing)?\s+)?"
                + re.escape(node["name"])
                + r"\b",
                goal,
                re.I,
            )
        ):
            issue("unsafe")
        if (
            a["op"] == "click"
            and node
            and re.search(r"\bdo not submit\b", goal, re.I)
            and node.get("type") == "submit"
            and a.get("i") not in explicit
        ):
            issue("unsafe")
        if a["op"] == "fill" and node and node["kind"] != "edit":
            issue("input")
        if a["op"] == "select" and node and node["kind"] != "select":
            issue("target")
        if a["op"] == "wait" and not 0 < a["value"] <= 8000:
            issue("unsafe")
    # Match counts to their own noun. Two requested numbers are not
    # contradictory when they refer to different groups.
    counts = {}
    for rule in spec:
        if rule["kind"] != "count":
            continue
        noun = norm(rule["target"])
        if counts.setdefault(noun, rule["value"]) != rule["value"]:
            issue("expectation")
    for x in spec:
        if "offset" in x:
            continue
        k = x["kind"]
        target = x.get("target", "")
        match = [
            c
            for c in checks
            if c["kind"] == k
            and (k in ("count", "ready") or norm(c["target"]) == norm(target))
        ]
        if k == "count":
            candidates = match
            noun = norm(target)
            match = [
                c
                for c in candidates
                if norm(c["target"]) == noun or norm(c["target"]).endswith(" " + noun)
            ]
            # Do not overwrite a neighbouring count or silently choose one
            # out of several peers. A generic rows/items alias is allowed
            # only for a single unambiguous result set.
            if len(match) > 1:
                issue("expectation")
                continue
            if (
                not match
                and len(candidates) == 1
                and len(counts) == 1
                and (
                    norm(candidates[0]["target"]) in ("rows", "items", "results")
                    or (
                        noun in {"결과", "항목", "목록"}
                        and norm(candidates[0]["target"])
                        in {"cards", "products", "posts", "files", "entries"}
                    )
                )
                and noun not in ("button", "buttons")
            ):
                match = candidates
        if k in ("absent", "text"):
            wrong = [
                c
                for c in checks
                if c["kind"] in ("text", "absent")
                and c["kind"] != k
                and norm(c["target"]) == norm(target)
            ]
            if wrong:
                issue("polarity")
                for c in wrong:
                    checks.remove(c)
        if match and k == "count" and match[0]["value"] != x["value"]:
            issue("expectation")
            match[0]["value"] = x["value"]
        if not match:
            issue("state" if k in ("enabled", "disabled", "ready") else "expectation")
            if k in ("disabled", "enabled", "ready"):
                checks[:] = [
                    c
                    for c in checks
                    if not (
                        c["kind"]
                        in (
                            "text",
                            "absent",
                            "selected",
                            "unselected",
                            "checked",
                            "unchecked",
                            "disabled",
                            "enabled",
                        )
                        and (
                            norm(target) in norm(c["target"])
                            if target
                            else re.search("loader|loading|spinner", c["target"], re.I)
                        )
                    )
                ]
            checks.append(dict(kind=k, target=target, value=x.get("value", "")))
    if any(not anchored(c, goal) for c in checks):
        issue("expectation")
    for c in checks:
        if c["kind"] in ("text", "absent") and any(
            d["kind"] in ("text", "absent")
            and d["kind"] != c["kind"]
            and norm(c["target"]) == norm(d["target"])
            for d in checks
        ):
            issue("polarity")
    if len(checks) > 4 or not checks:
        issue("expectation")
    return sorted(set(issues), key=PRIORITY.index), fixed
