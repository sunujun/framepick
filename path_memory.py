"""Plan at most one recovery from pre-action controls and observed transitions.

No reference labels or evaluator traces enter this module. Pixel changes help
locate an interruption, never decide whether the UI passes the assertion.
"""
from dataclasses import dataclass
from io import BytesIO
import json
import re
import shutil
import time

from PIL import Image

import discovery
import evidence
import qa_explore
import recovery
import resilient
import vl_engine
from journey_intent import MAX_STEPS


def thumbnail(jpeg):
    with Image.open(BytesIO(jpeg)) as im:
        im.draft("L", (48, 32))
        return im.convert("L").resize((48, 32)).tobytes()


def changed_percent(left, right):
    return round(100 * sum(abs(x-y) >= 18 for x,y in zip(left,right,strict=True)) / len(left), 1)


class Trail:
    """Keep first exploration in memory, including branches discarded by reset."""
    def __init__(self):
        self.frames = []
        self.images = []
        self.branches = []

    def observe(self, frame, capture):
        if not frame.get("action") and self.frames:
            self.branches.extend(self.transitions())
            self.frames.clear()
            self.images.clear()
        self.frames.append(frame)
        self.images.append(capture)

    def transitions(self):
        last = None
        for i, frame in enumerate(self.frames[1:], 1):
            before = self.frames[i-1]
            if last is None:
                last = thumbnail(self.images[i-1])
            now = thumbnail(self.images[i])
            delta = changed_percent(last, now)
            last = now
            yield dict(action=frame["action"]["sig"], delta=delta,
                       opened=evidence.changed_surface(before,frame),
                       appeared=len(evidence.revealed(before,frame)),
                       busy=bool(frame["boundary"]["busy"]),
                       moved=before["boundary"]["token"] != frame["boundary"]["token"])

    def describe(self):
        return [*self.branches, *self.transitions()]


def available(c):
    return (c.get("onScreen") or c.get("scrollable")) and not c.get("inner", False)


def whole(name, text):
    return bool(name and f" {name} " in f" {text} ")


def named_launcher(goal, controls):
    """No arbitrary tie-break for similar controls. A panel name must be in the request."""
    lead = re.split(r"\b(?:then|followed by|should|must|will)\b|(?:한 뒤|다음에|이후)",goal,maxsplit=1,flags=re.I)[0]
    phrase = evidence.normalize(lead if re.search(r"\b(?:open|opening|expand|click|launch)\b|열고|열어",lead,re.I) else goal)
    options = [c for c in controls if c["role"]=="button" and available(c)
               and c.get("total")==1 and c.get("name") and not evidence.DISMISS.match(c["name"])]
    matched = [c for c in options if whole(evidence.normalize(c["name"]),phrase)
               and set(evidence.normalize(c["name"]).split())-evidence.GENERIC]
    if matched:
        return evidence.unique(matched)
    if evidence.NAV.search(goal):
        menus = [c for c in options if evidence.MENU.fullmatch(evidence.normalize(c["name"]))]
        return evidence.unique(menus)
    return None


def stop_choice(goal, start):
    """Bind a candidate from the original inventory, never from resulting focus."""
    if resilient.SOURCE.search(goal) or evidence.ALTERNATIVE.search(goal):
        return None
    subject = evidence.destination_text(goal)
    items = [c for c in start["paint"]["stops"]+start.get("passive",[])
             if c.get("name") and not c.get("hidden") and not c.get("blocked")]
    role=re.search(r"\b(link|button|input|textbox|option|tab)\b(?!\s+(?:key|stop|order|should))", subject, re.I)
    if role:
        names={"input":("input","textbox","searchbox"),"textbox":("input","textbox")}.get(
            role[1].casefold(),(role[1].casefold(),))
        items=[c for c in items if c["role"] in names]
    if re.search(r"\bheader\b|헤더",subject,re.I):
        items = [c for c in items if c["area"].startswith(("HEADER","NAV"))]
    if re.search(r"\bfooter\b|푸터",subject,re.I):
        items = [c for c in items if c["area"].startswith("FOOTER")]
    if re.search(r"\b(?:menu|navigation|drawer)\b|메뉴", subject,re.I) and not re.search(
            r"\b(?:item|link|entry|option|within|inside)\b|항목|링크",subject,re.I):
        items = [c for c in items if c["role"]=="button" and
                 (evidence.MENU.fullmatch(evidence.normalize(c["name"])) or
                  evidence.MENU.fullmatch(evidence.normalize(c.get("hint",""))))]
        return evidence.unique(items)
    # Visible names and title/aria-description can differ. Reject partial and generic words.
    target = evidence.normalize(subject)
    matching = []
    for c in items:
        if any(whole(n,target) and set(n.split())-evidence.GENERIC
               for n in map(evidence.normalize,(c["name"], c.get("hint","")))):
            matching.append(c)
    return evidence.unique(matching)


@dataclass(frozen=True)
class Plan:
    mode: str
    reason: str
    opener: str = ""
    stop: str = ""
    avoid: tuple = ()
    wait: bool = False


def stop_key(c):
    return json.dumps(resilient.identity(c),sort_keys=True,ensure_ascii=False)


def normalize_counts(goal):
    """Canonicalise written counts next to a key only. Keep labels and other numbers intact."""
    words="one two three four five six seven eight nine ten eleven twelve".split()
    def numeric(match):
        return match[1]+str(words.index(match[2].lower())+1)+" times"
    goal=re.sub(r"(?i)(\b(?:tab|arrow(?:up|down|left|right))(?: key)?\s+)("
                +"|".join(words)+r")\s+times?\b",numeric,goal)
    def korean(match):
        return "Tab "+str("한 두 세 네 다섯 여섯 일곱 여덟 아홉 열".split().index(match[2])+1)+" times"
    return re.sub(r"(?i)(\btab(?:\s*키)?(?:을|를)?\s*)(한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*번(?!째)",korean,goal)


def requested_focus(goal):
    """Extract only an explicit focus assertion, independently of where the focus landed."""
    if not re.search(r"\btab\b",goal,re.I) or re.search(
            r"\b(?:next|previous|last|inside|within|except|alternative|or|instead|any|wrap)\b|대신|또는",goal,re.I):
        return None
    if re.search(r"\bfrom (?:the )?[^.,]*(?:button|link|input|tab stop|field)\b",goal,re.I):
        return None
    # e.g. "The Help link should have focus", "Focus should move to the Help link".
    lead=r"(?:^|[.,;]\s*|\b(?:should|must|will)\s+(?:(?:move (?:focus )?to|focus(?: on)?|reach|land on|reveal)\s+))"
    stem=r"(?:the\s+)?(?:visible\s+)?"
    end=r"(?:\s+(?:should|must) (?:receive|have|gain|get) (?:keyboard )?focus)?[.! ]*$"
    suffix=r"(?P<name>[^,;:!\n]{2,72}?)\s+(?P<role>button|link|tab|input|textbox|option|card|control)"
    prefix=r"(?P<role>(?:skip )?link|button|tab)\s+(?P<name>[^,;:!\n]{2,72}?)"
    parts=re.split(r"\b(?:should|must|will)\s+(?:move (?:focus )?to|focus(?: on)?|reach|land on|reveal)\s+",goal,flags=re.I)
    target=parts[-1] if len(parts)>1 else re.split(r"[.,;]\s+",goal)[-1].strip()
    for pattern in (suffix,prefix):
        match=re.search(lead+stem+pattern+end,target,flags=re.I)
        if not match:continue
        name=match["name"].strip(' “”.‘’"')
        role=match["role"].lower().split()[-1]
        tokens=set(evidence.normalize(name).split())
        if (not tokens-evidence.GENERIC or tokens & {"press","should","must","first","second","third",
                "current","then","move","from","keyboard","tab","focus","open","on","in","and","via",
                "top","near","there","a","the","with","visible","hit","once","twice"}):
            continue
        return dict(name=name,role=role,visible=bool(evidence.VISIBLE.search(goal)))
    return None


def can_recheck(assertion,start):
    if not assertion or start.get("modal",{}).get("count") or start["boundary"].get("busy"):
        return False
    items=start["paint"]["stops"]+start.get("passive",[])
    if not any(c.get("front") and not c.get("hidden") for c in items):
        return False
    # Reject duplicated names and near matches. An explicitly named destination
    # can be missing entirely, but do not guess between duplicate items.
    name=evidence.normalize(assertion["name"])
    same=[c for c in items if whole(name,evidence.normalize(c["name"]))]
    return len(same)<=1 and (not same or evidence.normalize(same[0]["name"])==name)


class FirstPass(resilient.Strategy):
    def __init__(self,goal,excluded):
        super().__init__(goal,excluded)
        self.banner=bool(re.search(r"\b(?:banner|notice|consent)\b|배너|안내문",goal,re.I)
                         and re.search(r"\besc(?:ape)?\b",goal,re.I)
                         and not re.search(r"\b(?:click|open|select|choose)\b|열고|클릭",goal,re.I))
        if self.banner:
            self.keyboard=False
        elif self.sequence and any(k.startswith("Arrow") for k in self.sequence) and re.search(
                r"\bpress\s+(?:shift\s*\+\s*)?tab\b",goal,re.I) and not resilient.ACTIVATE.search(goal):
            self.keyboard=True

    def initial(self,frames,rule):
        if self.banner:
            # Never accept/dismiss consent by clicking a different element.
            self.initial_panel=True
            self.retryable=True
            return True
        return super().initial(frames,rule)

    def prepare(self,address,frames,step,condition,rule):
        if self.banner:
            # A named, already-open dialog can be checked here. A generic overlay
            # needs the notice-specific observer before any interaction.
            if not frames[0]["modal"]["count"] or not any(
                    re.search(r"cookie|consent|notice|쿠키|동의",s,re.I)
                    for s in frames[0].get("surfaces",[]) if s):
                return False
        return super().prepare(address,frames,step,condition,rule)


def diagnose(goal, strategy, result, frames, events):
    status = result["review"]["status"]
    if result["defect"] is not None or status=="unavailable" or not frames:
        return None
    start = frames[0]
    intent = discovery.intent(goal)
    keys = intent["keys"]
    if status=="aligned":
        return Plan("settle", "같은 경로에서 화면과 동작의 근거를 다시 확인합니다.", wait=True)
    if getattr(strategy,"banner",False):
        return Plan("notice","키 입력 전에 이미 표시된 안내 영역을 확인합니다. 동의 버튼을 누르지 않습니다.",wait=True)
    if evidence.ALTERNATIVE.search(goal):
        return None
    if start["boundary"]["busy"] or (not start["controls"] and not start["paint"]["stops"]):
        return Plan("loading", "첫 화면에 조작 대상이 없어 로딩 후 다시 확인합니다.", wait=True)
    opener = named_launcher(goal, start["controls"])
    explicit_open = bool(re.search(r"\bopen(?:ing|ed)?\b|열고|연 뒤|열어",goal,re.I))
    if strategy.keyboard and not ("Escape" in keys and explicit_open and opener):
        stop = stop_choice(goal,start)
        if stop and strategy.sequence and not resilient.ACTIVATE.search(goal):
            return Plan("focus", "첫 화면의 역할과 이름을 다시 대조하고 지정된 키만 누릅니다.",
                        stop=stop_key(stop))
        contract=requested_focus(goal)
        if (strategy.sequence and all(key in ("Tab","Shift+Tab") for key in strategy.sequence)
                and not resilient.ACTIVATE.search(goal) and can_recheck(contract,start)
                and not evidence.NESTED.search(goal)):
            return Plan("literal","처음 목록에서 목적지를 확정하지 못해 지정된 키를 다시 누르고 포커스 이름과 역할을 직접 대조합니다.",
                        stop=json.dumps(contract,ensure_ascii=False))
        if not start["paint"]["stops"]:
            return Plan("loading","첫 화면에 키보드 이동 대상이 없어 렌더링 후 다시 확인합니다.", wait=True)
        return None
    if strategy.initial_panel:
        return Plan("loading", "첫 방문 창이 보일 때까지 기다린 뒤 같은 키 입력을 확인합니다.", wait=True)
    clicked = [e for e in events if not e["action"].startswith("key:")]
    dead = tuple(dict.fromkeys(e["action"] for e in clicked if not e["opened"] and
                               not e["appeared"] and e["delta"]<1 and not e["moved"]))
    if opener:
        sig = discovery.signature(opener)
        if intent["kind"]=="expanded" and not intent["keys"] and reveal_goal(goal) and not evidence.NESTED.search(goal):
            return Plan("reveal","첫 클릭으로 새 요소를 찾지 못해 요청한 대상이 클릭 전후에 표시되는지 직접 비교합니다.",sig,wait=True)
        opened = any(e["action"]==sig and e["opened"] for e in clicked)
        if sig in dead or any(e["busy"] for e in clicked):
            return Plan("transition","클릭 후 화면 변화가 작거나 로딩 중이어서 같은 열기 동작을 더 오래 관찰합니다.",sig,wait=True)
        if opened and intent["button"] and intent["finish"]=="button":
            return Plan("dismiss", "열린 영역을 유지하고 그 안에 새로 나타난 닫기 버튼만 찾습니다.",sig)
        if opened and status in ("uncertain","target","operation","incomplete"):
            return Plan("keep", "첫 시도에서 열린 영역을 확인했습니다. 같은 버튼에서 마지막 조작을 다시 검증합니다.",sig)
        if not clicked or sig!=clicked[0]["action"]:
            return Plan("rebind", "첫 화면에서 요청한 이름과 일치하는 다른 열기 버튼을 찾았습니다.",sig)
        return Plan("transition","대상 버튼과 화면 전환 시점이 일치하는지 다시 확인합니다.",sig,wait=True)
    if status=="incomplete" and any(e["busy"] for e in events):
        return Plan("loading","조작 중 로딩 화면이 나타나 전환 후 다시 확인합니다.",wait=True)
    blocked = [sig for sig in dead if any(discovery.signature(c)==sig for c in start["controls"])]
    if status=="target" and clicked:
        blocked.append(clicked[0]["action"])
    if blocked and any(available(c) and c["role"]=="button" and
                       discovery.signature(c) not in blocked for c in start["controls"]):
        return Plan("branch","반응이 없거나 목적이 다른 조작을 제외하고 첫 화면에서 다시 선택합니다.",
                    avoid=tuple(dict.fromkeys(blocked)))
    if status=="incomplete" and clicked and clicked[0]["delta"]>=5:
        # A large scene change with no accessible dialog may be a custom blocking layer.
        # Recheck the exact button, never infer the verdict from changed pixels.
        first=clicked[0]["action"]
        candidates=[c for c in start["controls"] if discovery.signature(c)==first and c["total"]==1
                    and c["role"]=="button" and available(c)]
        if candidates and resilient.PANEL.search(goal):
            return Plan("overlay","화면이 바뀌었지만 열린 영역이 불분명해 가려진 배경과 창 내부를 구분합니다.",first)
    if not clicked and strategy.retryable:
        return Plan("loading","화면 밖의 후보와 로딩 상태를 다시 확인합니다.",wait=True)
    return None


def reveal_goal(goal):
    """Extract a stated postcondition, not a hidden route or a guessed selector."""
    phrase=re.split(r"\b(?:should|must|will)\s+(?:reveal|show|open|display)\s+",goal,flags=re.I)
    if len(phrase)!=2:return None
    text=phrase[1].rstrip(".!? ")
    link=re.fullmatch(r"(?:the |a )?([\w &'-]{2,48}) link",text,re.I)
    if link:return dict(kind="link",name=link[1])
    dialog=re.fullmatch(r"(?:the |a |an )?(?:[\w-]+ ){0,3}(?:dialog|modal|popup)(?: with (?:a |an |the )?([\w -]{2,42}) (?:field|input|textbox))?",text,re.I)
    if dialog:return dict(kind="field" if dialog[1] else "dialog",name=dialog[1] or "")
    return None


class RecoveryStrategy(resilient.Strategy):
    """Use the live, guarded candidate set. Never click from an old snapshot."""
    runner=discovery.ROOT/"audit/memory.mjs"

    def __init__(self, goal, plan, previous):
        super().__init__(goal, {(sig,) for sig in plan.avoid}, previous)
        self.path = plan
        self.strict_close = plan.mode=="dismiss"
        self.inspect_open = plan.mode=="reveal"
        if plan.opener:
            self.keyboard = False

    def initial(self,frames,rule):
        if self.path.mode=="notice":
            self.initial_panel=True
            return True
        return super().initial(frames,rule)

    def plan(self,address):
        if self.inspect_open:
            self.rule=dict(kind="expanded",keys=[],finish="keys",button=False,
                           target=json.dumps(reveal_goal(self.goal),ensure_ascii=False))
            return self.rule
        if self.path.mode=="notice":
            self.keyboard=False
            self.rule=dict(kind="collapsed",keys=["Escape"],finish="keys",button=False,target="@notice")
            return self.rule
        if self.path.opener and re.search(r"\besc(?:ape)?\b",self.goal,re.I):
            rule = discovery.intent(self.goal)
            if rule["kind"] in ("collapsed","focus-return"):
                self.rule = dict(rule,button=False,finish="keys")
                return self.rule
        return super().plan(address)

    def openers(self,address,controls,skip):
        if not self.path.opener:
            return super().openers(address,controls,skip)
        if self.path.mode=="overlay":
            return [c for c in controls if discovery.signature(c)==self.path.opener and
                    c["total"]==1 and available(c) and self.path.opener not in skip]
        chosen = named_launcher(self.goal, controls)
        if not chosen or discovery.signature(chosen)!=self.path.opener or self.path.opener in skip:
            return []
        return [chosen]

    def direct(self,controls,skip):
        if self.path.opener:
            if not controls:
                return "none"
            self.opener = self.path.opener
            return self.opener
        return super().direct(controls,skip)

    def can_probe(self,frames,rule):
        if self.path.opener and len(frames)==2 and frames[-1]["action"]["sig"]==self.path.opener:
            return self.inspect_open or (evidence.changed_surface(*frames) and not evidence.NESTED.search(self.goal))
        return super().can_probe(frames,rule)

    def dismiss(self,current,rule,skip):
        if self.strict_close:
            choices = [c for c in self.new if c["role"]=="button"
                       and evidence.DISMISS.match(c["name"]) and discovery.signature(c) not in skip]
            if len(choices)==1:
                return discovery.signature(choices[0])
            return None
        return super().dismiss(current,rule,skip)

    def prepare(self,address,frames,step,condition,rule):
        if self.inspect_open:
            if len(frames)!=2 or frames[1]["action"]["sig"]!=self.path.opener:return False
            self.expected=[self.opener]
            name=evidence.normalize(json.loads(self.opener)[1])
            self.bound=whole(name,evidence.normalize(self.goal)) or bool(
                evidence.NAV.search(self.goal) and evidence.MENU.fullmatch(name))
            return self.bound
        if self.path.mode=="notice":
            initial=frames[0].get("notice")
            if not initial or initial["count"]!=1 or len(frames)!=1:return False
            if discovery.intent(self.goal)["keys"]!=["Escape"]:return False
            if re.search(r"cookie|consent|쿠키|동의",self.goal,re.I) and not initial["consent"]:return False
            self.opened=True
            self.bound=initial["consent"] and bool(re.search(r"cookie|consent|쿠키|동의",self.goal,re.I))
            self.expected=["key:Escape"]
            return True
        if (self.first_focus and self.path.opener and len(frames)==2 and evidence.NAV.search(self.goal)
                and re.search(r"(inside|within|into) (?:the )?(?:navigation|menu)(?: panel| drawer)?[.! ]*$",self.goal,re.I)
                and frames[1]["action"]["sig"]==self.path.opener and evidence.changed_surface(*frames)):
            self.expected=[self.opener]
            self.opened=True
            self.bound=bool(evidence.MENU.fullmatch(evidence.normalize(json.loads(self.opener)[1])))
            condition.update(kind="focus-inside",target="@revealed-menu")
            return True
        if (self.first_focus and self.path.opener and len(frames)==2
                and not frames[0]["modal"]["count"] and frames[1]["modal"]["count"]==1
                and frames[1]["action"]["sig"]==self.path.opener
                and re.search(r"(?:inside|within|into) (?:its |the |an? )?(?:opened |new |"+
                              re.escape(json.loads(self.path.opener)[1])+r" )?(?:dialog|panel|modal|popup)[.!? ]*$",self.goal,re.I)):
            self.expected=[self.opener]
            name=evidence.normalize(json.loads(self.opener)[1])
            self.bound=whole(name,evidence.normalize(self.goal)) and bool(set(name.split())-evidence.GENERIC)
            self.opened=True
            condition.update(kind="focus-inside",target="")
            return True
        ok = super().prepare(address,frames,step,condition,rule)
        # Only bind a literal when a single opener revealed the expected panel.
        # Every key, source constraint and final action still goes through verify().
        if (ok and self.path.opener and self.opened and len(frames)==2 and
                frames[1]["action"]["sig"]==self.path.opener and
                rule["keys"] and rule["keys"][-1]=="Escape" and
                condition["kind"] in ("collapsed","focus-return") and
                not evidence.NESTED.search(self.goal)):
            name=evidence.normalize(json.loads(self.path.opener)[1])
            literal=whole(name,evidence.normalize(self.goal)) and set(name.split())-evidence.GENERIC
            if literal and frames[1]["modal"]["count"]==1 and not frames[0]["modal"]["count"]:
                self.bound=True
        return ok

    def traverse(self,address,frames,step,condition):
        if not self.path.stop:
            return super().traverse(address,frames,step,condition)
        if self.path.mode=="literal":
            contract=json.loads(self.path.stop)
            if not can_recheck(contract,frames[0]):return False
            self.expected=["key:"+key for key in self.sequence]
            self.bound=self.explicit=True
            self.description=contract["name"]
            self.binding=json.dumps(dict(requested=contract,sequence=self.sequence),ensure_ascii=False)
            condition.update(kind="focus-bound",target=self.binding)
            for action in self.expected:
                step(action)
            return True
        target=stop_choice(self.goal,frames[0])
        if not target or stop_key(target)!=self.path.stop or not self.sequence:
            return False
        self.stop=target
        self.expected=["key:"+key for key in self.sequence]
        self.bound=self.explicit=True
        self.description=target["name"]
        self.binding=json.dumps(dict(**resilient.identity(target),sequence=self.sequence,
            passive=bool(target.get("passive")),visible=bool(evidence.VISIBLE.search(self.goal)),
            avoid=bool(evidence.SKIP_HIDDEN.search(self.goal))),ensure_ascii=False,separators=(",",":"))
        condition.update(kind="focus-bound",target=self.binding)
        for action in self.expected:
            step(action)
        return True


def preserve(folder, sid, steps):
    # Normal captures use the same filenames on retry. Keep the original, hashed
    # sequence in a separate namespace so the first and final views cannot mix.
    first=[]
    for index, step in enumerate(steps):
        name=f"{sid}-first-{index}.jpg"
        (folder/name).unlink(missing_ok=True)
        shutil.copyfile(folder/step["image"],folder/name)
        (folder/name).chmod(0o600)
        first.append(dict(step,image=name))
    return first


def run_agent(address,folder,sid,spec,check,progress, *, policy=None):
    start=time.perf_counter()
    goal=normalize_counts(spec.get("goal") or discovery.DEFAULT_GOAL)
    if not re.fullmatch("[0-9]{3}",sid):
        raise ValueError("Invalid case id")
    trail=Trail()
    retries=[]
    delayed=False
    strategy=(policy.first if policy else FirstPass)(goal,set())

    def run(strategy, wait=False, observe=None):
        check()
        raw=discovery.run_agent(address,folder,sid,dict(spec,goal=goal,_strategy=strategy,
                                _patience=wait,_observe=observe),check,progress)
        check()
        return strategy.review(address,raw)

    with vl_engine.count_requests() as counts:
        first=result=run(strategy,observe=trail.observe)
        review_ms=first["review"]["ms"]
        if first["defect"] is None:
            events=trail.describe()
            plan=(policy.plan if policy else diagnose)(goal,strategy,first,trail.frames,events)
            if plan:
                delayed=plan.wait
                status=first["review"]["status"]
                retries.append(dict(status=status,reason=plan.reason,mode=plan.mode,
                                    labels=[s["label"] for s in first["steps"][1:]],
                                    steps=preserve(folder,sid,first["steps"]),
                                    transitions=events,initial_ms=first["ms"]))
                if record := spec.get("_record_retry"):
                    record(retries[0],delayed)
                strategy=(policy.retry if policy else RecoveryStrategy)(goal,plan,status)
                result=run(strategy,wait=delayed)
                review_ms+=result["review"]["ms"]
                if (plan.mode=="settle" and any(first[k]!=result[k] for k in ("route","kind","target"))):
                    result.update(defect=None,reached=False,reason="관찰을 연장한 동안 원래 경로가 바뀌었습니다.")
                    result["review"].update(status="uncertain",reason=result["reason"])
        check()
    calls=counts["calls"]
    result["review"]["ms"]=round(review_ms,2)
    result.update(recovery=True,resilient=True,memory=True,patience=delayed,retries=retries,
                  keyboard=strategy.keyboard,ms=qa_explore.ms(start),model_calls=calls,
                  proof=dict(mode="hybrid" if calls else "browser",reason=result["review"]["reason"]))
    return result
