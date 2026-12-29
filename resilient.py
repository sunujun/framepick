"""Bounded keyboard exploration, one evidence-directed retry and guarded replay."""
import json
import re
import time

import discovery
import evidence
import qa_explore
import recovery
import route_review
import vl_engine
from journey_intent import MAX_STEPS

PANEL = re.compile(r"\b(?:modal|dialog|menu|drawer|popup|overlay|lightbox|panel|flyout|prompt)\b|모달|대화상자|메뉴|팝업", re.I)
START_OPEN = re.compile(r"already (?:open|visible)|on (?:load|arrival|first visit|first load)|initially (?:open|visible)|이미 열|처음부터 열|첫 방문", re.I)
SOURCE = re.compile(r"\b(?:from|starting (?:at|on)|focus(?:ed)? on) (?:the )?(.+?)(?=,|\.|\b(?:press|should|must|then|with|using)\b|$)",re.I)
ACTIVATE = re.compile(r"\b(?:click|enter|activate|select|follow|spacebar)\b|활성화|클릭|선택",re.I)
ARROW = re.compile(r"\b(?:arrow(?:right|left|down|up)|(?:press|then|use|the) (?:end|home)(?! of)\b)\b",re.I)


def key_sequence(goal):
    """Expand only a specified number of presses. Never infer a count from an expected result."""
    reverse = re.sub(r"shift\s*\+\s*tab", "Shift+Tab", goal, flags=re.I)
    tokens=list(re.finditer(r"(?<![a-z])(Shift\+Tab|Tab|ArrowRight|ArrowLeft|ArrowDown|ArrowUp|Home|End)(?![a-z])",reverse,re.I))
    keys=[]
    accepted=0
    for m in tokens:
        key=m[1].casefold()
        if key in ("end","home") and (re.match(r"\s+of\b",reverse[m.end():],re.I) or
                not re.search(r"(?:press|then|use|hit|and|,|followed by)\s*(?:the )?$",reverse[:m.start()],re.I)):
            continue
        if key=="tab":
            after=reverse[m.end():]
            before=reverse[:m.start()]
            if re.match(r"\s+(?:panel|list|bar|control|widget|component|group|order|navigation|stop|position)\b",after,re.I):
                continue
            if not (re.search(r"(?:^|\b(?:press(?:ing)?|tap|then|use|using|hit|with|by|via|and|the first|the second|the third|the fourth|the fifth|the sixth)|[,→])\s*(?:the )?$",before,re.I)
                    or re.match(r"\s*(?:key\b|twice\b|once\b|\d+ times|키|을|를)",after,re.I)
                    or not keys and evidence.stop_ordinal(goal)):
                continue
        accepted+=1
        key=next(k for k in discovery.KEYS if k.casefold()==key)
        times=re.match(r"\s*(?:key |키를?\s*)?(twice|once|three times|\d+ times|두 번|세 번)",reverse[m.end():],re.I)
        count=1
        if times:
            term=times[1].casefold()
            count=int(term.split()[0]) if term[0].isdigit() else {"once":1,"twice":2,"three times":3,"두 번":2,"세 번":3}[term]
            if not 1<=count<=MAX_STEPS:return []
        keys.extend([key]*count)
    if len(keys)>MAX_STEPS:return []
    if accepted==1 and evidence.stop_ordinal(goal) and keys[0] in ("Tab","Shift+Tab"):
        return evidence.key_plan(goal)
    if not keys and evidence.stop_ordinal(goal):
        return evidence.key_plan(goal)
    return keys


def requested_label(goal):
    """Separate a named destination from its role and the preceding operation."""
    # Only a complete request for keyboard focus may create a literal assertion.
    text=re.split(r"\b(?:should|must|will) (?:move (?:the )?focus to|focus(?: on)?|reach|land on|go to|move to)\s+",goal,flags=re.I)
    if len(text)>1:
        topic=re.split(r"\s+(?:in|inside|within|below|under|next to|on the|before|without|while|near)\s+",text[-1],flags=re.I)[0]
    else:
        m=re.search(r"(?:^|[.,;]\s*)([^.,;]{1,80}?)\s+(?:should|must) (?:receive|get|have) (?:keyboard )?focus",goal,re.I)
        if not m:return None
        topic=m[1]
    topic=re.sub(r"^(?:the|a|an)\s+","",topic.strip().rstrip("."),flags=re.I)
    match=re.fullmatch(r"(.+?)\s+(tab|button|menu item|option|link|control|card|field|input|textbox)",topic,re.I)
    if not match:return None
    name,role=match.groups()
    name=evidence.normalize(name)
    if not name or not set(name.split())-evidence.GENERIC or len(name)>72:return None
    if re.search(r"\b(?:previous|preceding|following|next|first|second|last|third|only|other|same|visible)\b",name):
        return None
    return name,role.lower()


def label_candidate(goal,items):
    label=requested_label(goal)
    if not label:return None,None
    name,role=label
    roles={"tab":{"tab"},"button":{"button"},"link":{"link"},"input":{"input","textbox"},
           "field":{"input","textbox","searchbox"},"option":{"menuitem","option","button","radio"},
           "menu item":{"menuitem","link","button"}}
    phrases=[name]
    # A descriptive modifier before "card" may not belong to the accessible name.
    if role=="card" and len(name.split())>=3:
        phrases.append(name.rsplit(" ",1)[0])
    for phrase in phrases:
        same=[c for c in items if c["role"] in roles.get(role,{c["role"]}) and
              " "+phrase+" " in " "+evidence.normalize(c["name"])+" "]
        if len(same)==1:return same[0],phrase
        if same:return None,None
    return None,None


def bind(goal,items):
    subject=evidence.destination_text(goal)
    # Controls can expose a longer name than their visible label or field type.
    field=re.search(r"\b(e[- ]?mail|phone|password|search) (?:field|input|textbox|box)\b",subject,re.I)
    if field:
        term=field[1].casefold().replace("-","").replace(" ","")
        return evidence.unique([c for c in items if c["role"] in ("input","textbox","searchbox")
                               and term in evidence.normalize(c["name"]).replace(" ","")])
    return evidence.explicit_stop(goal,items)


def identity(stop):
    return {key:stop[key] for key in ("name","role","area")}


class Strategy(evidence.Strategy):
    resilient=True
    runner=discovery.ROOT/"audit/resilient.mjs"

    def __init__(self,goal,excluded,previous=None):
        super().__init__(goal,excluded,previous)
        self.sequence=key_sequence(goal)
        self.explicit=False
        self.initial_panel=False
        self.retryable=False
        self.first_focus=False
        self.confirm_stop=None
        self.panel_step=False
        self.open_name=None
        if self.sequence and not ACTIVATE.search(goal) and not re.search(r"\b(?:esc|escape)\b",goal,re.I):
            if ARROW.search(goal) and not re.search(r"dialog|drawer|menu|popup|modal",goal,re.I) and re.search(r"focus|포커스",goal,re.I):
                self.keyboard=True
            first_key=route_review.KEY.search(goal)
            before=goal[:first_key.start()] if first_key else goal
            opening=re.search(r"\b(?:open(?:ing)?|expand(?:ing)?|click(?:ing)?)\s+(?:on )?(?:the |a )?(.+?)(?=[,.]|\s+(?:and|then|press)|$)",before,re.I)
            if opening and PANEL.search(goal):
                self.keyboard=False
                self.open_name=opening[1].strip()
            elif self.count and first_key and not re.search(r"열고|연 뒤|open(?:ed|ing)|popup|dialog|wrap",before,re.I):
                self.keyboard=True
        # Words such as Select can be part of the name of the opener.
        if self.sequence and PANEL.search(goal) and not re.search(r"\besc(?:ape)?\b",goal,re.I):
            before=re.split(r"\b(?:press|hit|using)\b",goal,maxsplit=1,flags=re.I)[0]
            m=re.match(r"(?:after )?(?:open(?:ing)?|expand(?:ing)?) (?:the )?([^,.]+?)(?:,| and | then |$)",before,re.I)
            if m and re.search(r"\bfocus\b",goal,re.I) and not re.search(r"\b(?:inside|within|trap|wrap)\b",goal,re.I):
                self.panel_step=True
                self.keyboard=False
                self.open_name=m[1].strip()

    def plan(self,address):
        if self.panel_step:
            self.rule=dict(kind="focus",target="",keys=self.sequence,finish="keys",button=False)
            return self.rule
        if (not self.keyboard and re.search(r"\b(?:settings|preferences)\b|설정",self.goal,re.I)
                and re.search(r"\b(?:esc|escape)\b",self.goal,re.I)):
            rule=discovery.intent(self.goal)
            if rule["kind"] in ("collapsed","focus-return"):
                self.rule=dict(rule,button=False,finish="keys")
                return self.rule
        if not self.keyboard and PANEL.search(self.goal) and not evidence.NESTED.search(self.goal):
            if re.search(r"\b(?:esc|escape)\b",self.goal,re.I):
                rule=discovery.intent(self.goal)
                if rule["kind"] in ("collapsed","focus-return"):
                    if re.search(r"\b(?:return|restore|back)\b|복귀|돌아",self.goal,re.I) and re.search(r"focus|포커스",self.goal,re.I):
                        rule["kind"]="focus-return"
                    rule.update(button=False,finish="keys")
                    self.rule=rule
                    return rule
            if evidence.NAV.search(self.goal) and re.search(r"\bout of the way\b|가리지",self.goal,re.I):
                self.rule=dict(kind="arrival",target="close",keys=[],finish="link",button=True)
                return self.rule
        if (not self.keyboard and PANEL.search(self.goal) and not route_review.KEY.search(self.goal)
                and re.search(r"\bfocus\b|포커스",self.goal,re.I)
                and re.search(r"\b(?:open(?:ing|s|ed)?|initial(?:ly)?)\b|열리|열었",self.goal,re.I)
                and not re.search(r"return|close|dismiss|복귀|닫",self.goal,re.I)):
            self.first_focus=True
            self.rule=dict(kind="focus",target="",keys=[],button=False,finish="keys")
            return self.rule
        return super().plan(address)

    def initial(self,frames,rule):
        start=frames[0]
        self.retryable=bool(start["boundary"].get("busy") or not start["controls"] or start["modal"]["count"])
        # Never invent an opening click for a request concerning an already open prompt.
        self.initial_panel=bool(PANEL.search(self.goal) and rule["keys"] and
             START_OPEN.search(self.goal) and rule["kind"] in ("collapsed","focus-inside"))
        self.retryable |= self.initial_panel
        return self.initial_panel

    def openers(self,address,controls,skip):
        # Off-screen controls require a name match, or a second explicit semantic selection.
        if self.open_name and not evidence.ALTERNATIVE.search(self.goal):
            same=[c for c in controls if (c["onScreen"] or c.get("scrollable"))
                  and c["role"]=="button" and evidence.normalize(self.open_name)==evidence.normalize(c["name"])
                  and c["total"]==1 and discovery.signature(c) not in skip]
            if len(same)==1:return same
        offered=[c for c in controls if c["onScreen"] or (c.get("scrollable") and
                 (self.previous or evidence.literal(self.goal,[c]) or
                  set(evidence.normalize(c["name"]).split()).intersection(evidence.normalize(self.goal).split()) - evidence.GENERIC))]
        if any(c.get("scrollable") and not c["onScreen"] for c in controls):
            self.retryable=True
        return recovery.Strategy.openers(self,address,offered or controls,skip)

    def direct(self,controls,skip):
        if self.open_name and len(controls)==1 and controls[0]["role"]=="button" and (
                evidence.normalize(controls[0]["name"])==evidence.normalize(self.open_name)):
            self.opener=discovery.signature(controls[0])
            return self.opener
        sig=super().direct(controls,skip)
        if sig or evidence.NESTED.search(self.goal) or evidence.ALTERNATIVE.search(self.goal):
            return sig
        buttons=[c for c in controls if c["role"]=="button" and discovery.signature(c) not in skip
                 and c["total"]==1 and not evidence.DISMISS.match(c["name"])]
        match=evidence.literal(self.goal,buttons)
        # A translated control name can be a literal parenthetical part of the goal.
        if not match:
            named=re.findall(r"[（(“‘]([^()（）”’]{2,72})[）)”’]",self.goal)
            match=evidence.unique([c for c in buttons if c["name"] in named])
        if not match:
            def topics(text):
                return {re.sub(r"(.)\1ing$",r"\1",w) for w in evidence.normalize(text).split()
                        if w not in evidence.GENERIC and len(w)>2}
            # Match multi-word actions only. A single overlapping word is ambiguous.
            requested=topics(self.goal)
            match=evidence.unique([c for c in buttons if len(topics(c["name"]))>=2
                                   and topics(c["name"])<=requested])
        if match and PANEL.search(self.goal) and not evidence.NAV.search(self.goal):
            self.opener=discovery.signature(match)
        return self.opener

    def can_probe(self,frames,rule):
        if (self.panel_step or self.first_focus) and len(frames)>1 and evidence.changed_surface(*frames[-2:]):
            return True
        return super().can_probe(frames,rule)

    def prepare(self,address,frames,step,condition,rule):
        if self.panel_step or (self.first_focus and evidence.NAV.search(self.goal)):
            current=frames[-1]
            self.opened=evidence.changed_surface(frames[0],current)
            if not self.opened or len(frames)-1+len(rule["keys"])>MAX_STEPS:return False
            new=evidence.revealed(frames[0],current)
            match,phrase=label_candidate(self.goal,new)
            if not match and re.search(r"\bfirst (?:link|menu item)\b",self.goal,re.I):
                links=[c for c in new if c["role"] in ("link","menuitem")]
                if links and evidence.normalize(links[0]["name"]) in evidence.normalize(self.goal).split():
                    match=links[0]
            if not match or not match["name"] or sum(c["name"]==match["name"] for c in new)!=1:return False
            condition.update(kind="focus",target=match["name"])
            self.expected=[f["action"]["sig"] for f in frames[1:]]+["key:"+k for k in rule["keys"]]
            self.bound=bool(self.opener and self.expected[0]==self.opener and len(frames)==2)
            return True
        if self.initial_panel and len(frames)==1:
            if frames[0]["modal"]["count"]!=1:return False
            self.expected=["key:"+k for k in rule["keys"]]
            self.opened=True
            return True
        if self.first_focus:
            current=frames[-1]
            if current["modal"]["count"]!=1 or frames[0]["modal"]["count"]:return False
            self.opened=True
            self.expected=[f["action"]["sig"] for f in frames[1:]]
            options=[s for s in current["paint"]["stops"] if s["front"] and s["inScope"] and not s["hidden"]]
            stop=bind(self.goal,options)
            if not stop and re.search(
                    r"(?:inside|within|into) (?:the )?(?:open(?:ed)? )?(?:dialog|modal|panel|popup)[.?! ]*$|"
                    r"(?:모달|창|대화상자) (?:안으로|내부로)[. ]*$",self.goal,re.I):
                condition.update(kind="focus-inside",target="")
                return True
            if not stop:
                stop=recovery.pick_stop(address,self.goal,options,False)
                self.confirm_stop=stop
            if not stop or sum(c["name"]==stop["name"] for c in options)!=1:return False
            condition.update(kind="focus",target=stop["name"])
            return True
        return super().prepare(address,frames,step,condition,rule)

    def traverse(self,address,frames,step,condition):
        self.retryable=bool(frames[0]["boundary"].get("busy") or not frames[0]["paint"]["stops"])
        if ACTIVATE.search(self.goal) or evidence.ALTERNATIVE.search(self.goal):
            return False
        keys=self.sequence
        if not keys:
            if route_review.KEY.search(self.goal) or ARROW.search(self.goal):
                return False
            return super().traverse(address,frames,step,condition)
        if len(keys)>MAX_STEPS:return False
        if self.count and recovery.main_shortcut(self.goal):
            if len(keys)!=self.count or any(k not in ("Tab","Shift+Tab") for k in keys):return False
            self.expected=["key:"+k for k in keys]
            self.description="본문 바로가기"
            condition.update(kind="focus-order",target="@main")
            for key in self.expected:step(key)
            return True
        start=frames[0]
        items=[c for c in start["paint"]["stops"]+start.get("passive",[]) if c["name"]
               and not c["hidden"] and not c["blocked"] and ("stop",c["position"]) not in self.excluded]
        source=SOURCE.search(re.split(r"\b(?:should|must|will)\b",self.goal,maxsplit=1,flags=re.I)[0])
        anchor=None
        if source and not self.count and not recovery.START.search(self.goal):
            anchor=bind(source[1],items)
        choices=evidence.narrow(self.goal,[c for c in items if c!=anchor])
        for word,areas in ((r"footer|푸터",("FOOTER",)),(r"header|헤더",("HEADER","NAV"))):
            if re.search(word,evidence.destination_text(self.goal),re.I):
                choices=[c for c in choices if c["area"].startswith(areas)]
        if re.search(r"sidebar|side bar|사이드바",self.goal,re.I):
            choices=[c for c in choices if c.get("side")]
        stop,phrase=label_candidate(self.goal,choices)
        stop=stop or bind(self.goal,choices)
        mixed=len(set(keys))>1 or bool(ARROW.search(self.goal))
        if not stop and mixed:
            stop=recovery.pick_stop(address,self.goal,choices,False)
            self.bound=False
        else:
            self.bound=bool(stop)
        if not stop:
            if mixed:return False
            if not self.count and not anchor:
                # A single explicit key is a one-step assertion, never a seek.
                if source or len(keys)!=1:return False
                self.count=1
                self.keys=keys
            return super().traverse(address,frames,step,condition)
        if sum(identity(c)==identity(stop) for c in items)!=1:return False
        if source and not self.count and not anchor and not recovery.START.search(self.goal) and not mixed:
            return super().traverse(address,frames,step,condition)
        if anchor:
            if anchor.get("passive") or len(keys)!=1 or sum(identity(c)==identity(anchor) for c in items)!=1:
                return False
            visited=set()
            while not recovery.at(frames[-1],anchor):
                token=frames[-1]["boundary"]["token"]
                if token in visited or len(frames)>=MAX_STEPS:return False
                visited.add(token)
                step("key:Tab")
            keys=["Tab"]*(len(frames)-1)+keys
        self.stop,self.source=stop,anchor
        self.explicit=True
        self.description=stop["name"]
        self.expected=["key:"+k for k in keys]
        binding=dict(**identity(stop),sequence=keys,visible=bool(evidence.VISIBLE.search(self.goal)),
                     avoid=bool(evidence.SKIP_HIDDEN.search(self.goal)))
        if anchor:binding["source"]=identity(anchor)
        if phrase and not anchor and len(phrase.split())>=2:
            binding["phrase"]=phrase
        self.binding=json.dumps(binding,ensure_ascii=False,separators=(",",":"))
        condition.update(kind="focus-bound",target=self.binding)
        for sig in self.expected[len(frames)-1:]:step(sig)
        return True

    def verify(self,address,route,steps,kind,target):
        if self.initial_panel and (any(not s.startswith("key:") for s in route) or route!=self.expected):
            return "operation"
        if self.first_focus:
            if route!=self.expected:return "operation"
            if self.confirm_stop:
                status=evidence.verify_stop(address,self.goal,self.confirm_stop,None)
                if status!="aligned":return status
        if self.explicit:
            if route!=self.expected or not route or len(steps)!=len(route)+1 or not all(k.startswith("key:") for k in route):
                return "operation"
            if target!=self.binding or kind!="focus-bound":return "target"
            return "aligned" if self.bound else evidence.verify_stop(address,self.goal,self.stop,self.source)
        return super().verify(address,route,steps,kind,target)


def run_agent(address,folder,sid,spec,check,progress):
    """Retry an unresolved observation only. A conclusive failure must never trigger retry."""
    start=time.perf_counter()
    goal=spec.get("goal") or discovery.DEFAULT_GOAL
    previous=None
    retries=[]
    excluded=set()
    review_ms=0
    delayed=False
    with vl_engine.count_requests() as counts:
        for turn in range(2):
            check()
            strategy=Strategy(goal,excluded,previous)
            raw=discovery.run_agent(address,folder,sid,
                dict(spec,goal=goal,_strategy=strategy,_patience=delayed),check,progress)
            check()
            result=strategy.review(address,raw)
            check()
            review_ms+=result["review"]["ms"]
            previous=result["review"]["status"]
            if turn or result["defect"] is not None or previous=="unavailable":break
            reason=result["review"]["reason"]
            if previous=="aligned":
                # Preserve the original task. A conflicting observation is never a veto.
                delayed=True
                reason="화면 증거 부족 · 같은 경로를 더 길게 관찰"
            elif strategy.keyboard:
                if strategy.stop and previous in ("target","uncertain") and not strategy.explicit:
                    excluded={("stop",strategy.stop["position"])}
                elif strategy.retryable:
                    delayed=True
                else:break
            elif previous=="incomplete" and not raw["route"]:
                if not strategy.retryable:break
                delayed=True
            else:
                cut=recovery.retry_prefix(raw["route"],previous)
                if not cut and previous!="operation":break
                if cut:excluded={cut}
            retries.append(dict(status=previous,reason=reason,labels=[s.get("label","") for s in raw["steps"][1:]]))
            if record := spec.get("_record_retry"):
                record(retries[0],delayed)
            if delayed:original=(raw["route"],raw["kind"],raw["target"])
    if delayed and retries[0]["status"]=="aligned" and original!=(result["route"],result["kind"],result["target"]):
        result.update(defect=None,reached=False,reason="재확인 중 원래 경로가 바뀌었습니다.")
        result["review"].update(status="uncertain",reason=result["reason"])
    calls=counts["calls"]
    result["review"]["ms"]=round(review_ms,2)
    result.update(recovery=True,resilient=True,patience=delayed,retries=retries,keyboard=strategy.keyboard,
                  ms=qa_explore.ms(start),model_calls=calls,proof=dict(mode="hybrid" if calls else "browser",
                  reason=result["review"]["reason"]))
    return result
