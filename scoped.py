"""Bind a task to a semantic container before observing the resulting focus."""
import json
import re

import discovery
import evidence
import path_memory
import resilient

AREAS = {
    "sub-menu":"submenu", "sub menu":"submenu", "submenu":"submenu", "하위 메뉴":"submenu",
    "menu":"menu", "메뉴":"menu", "navigation":"nav", "nav":"nav", "header":"header",
    "헤더":"header", "footer":"footer", "푸터":"footer", "main":"main", "본문":"main",
    "sidebar":"aside", "사이드바":"aside", "modal":"dialog", "dialog":"dialog", "대화상자":"dialog",
    "모달":"dialog", "toolbar":"toolbar", "도구 모음":"toolbar",
}
REGION = re.compile(r"(?<![\w-])("+"|".join(AREAS)+r")(?![a-z-])", re.I)


def area(text):
    m=REGION.search(text)
    return AREAS[m[1].lower()] if m else ""


def within(c, region):
    scope=c.get("scope") or {}
    if not scope or scope.get("ambiguous"):
        return False
    tree={key for key,_ in scope["tree"]}
    if region=="submenu":
        return bool(scope["owner"] or "menu" in tree)
    if region=="menu":
        return bool(scope["owner"] or tree.intersection({"nav","menu"}))
    return region in tree


def contract(goal, sequence):
    """Extract only explicit keyboard-only tasks. Do not infer a target from the result."""
    if not sequence or evidence.ALTERNATIVE.search(goal) or resilient.ACTIVATE.search(goal):
        return None
    if re.search(r"\b(?:except|skip over|from (?:the )?[^.,]*(?:button|field|input|link)|trap|wrap|escape)\b",goal,re.I):
        return None
    label=resilient.requested_label(goal)
    subject=evidence.destination_text(goal)
    # A word in a control's name (e.g. "Main account") is not a location.
    clauses=re.findall(r"\b(?:in|within|inside|under|on) (?:the |that |this |its |an? )?"
                       r"(?:(?:open|opened|expanded|new|active) )?(sub[- ]?menu|menu|nav(?:igation)?|header|footer|main|sidebar|modal|dialog|toolbar)\b",
                       subject,re.I)
    region=AREAS[clauses[-1].lower()] if clauses else ""
    if not label:
        kr=re.search(r"(?:하위 메뉴|메뉴|헤더|푸터|본문|사이드바|모달|대화상자)(?:의| 안의|에서)?\s+[‘“\"']?([^‘’“”\"'.,]{1,32}?)[’”\"']?\s*(링크|버튼|입력란)(?:으로|로|에|이|가)",goal)
        if kr and "포커스" in goal:
            label=kr[1].strip(),{"링크":"link","버튼":"button","입력란":"input"}[kr[2]]
            region=area(kr[0])
    if not (region and label):
        return None
    name,role=label
    name=re.sub(r"^(?:the |visible )+","",name)
    if not name or len(name)>72 or not set(name.split())-evidence.GENERIC:
        return None
    requested=dict(name=name,role=role,region=region,visible=bool(evidence.VISIBLE.search(goal)))
    origin=None
    if sequence[-1].startswith("Arrow") and len(sequence)>1:
        m=re.search(r"\b(?:reach|focus on|land on)\s+(?:the )?([^.,;]{1,48}?)(?: button)?[.,;]\s*(?:then )?(?:press )?Arrow",goal,re.I)
        if m:
            origin=m[1].strip()
            if region=="submenu":
                requested["owner"]=origin
    return dict(requested=requested,sequence=sequence,origin=origin)


def choose_in_region(goal,controls):
    """Require explicit location language for duplicate openers."""
    prefix=re.split(r"[,.;]|\b(?:then|should|must|will)\b",goal,maxsplit=1,flags=re.I)[0]
    region=area(prefix)
    if not region or region in ("menu","submenu") or not re.search(r"\b(?:open|click|press|expand)\b|클릭|열",prefix,re.I):
        return None
    choices=[c for c in controls if c["role"]=="button" and c.get("onScreen") and within(c,region)
             and path_memory.whole(evidence.normalize(c["name"]),evidence.normalize(prefix))]
    return evidence.unique(choices)


class Scoped:
    runner=discovery.ROOT/"audit/scoped.mjs"
    scoped=True

    def __init__(self,*args):
        super().__init__(*args)
        self.related=[]
        self.contract=contract(self.goal,self.sequence)
        if self.contract and not re.search(r"\b(?:open|expand|click)(?:ing)?\b|열고|연 뒤",self.goal,re.I):
            self.keyboard=True

    def traverse(self,address,frames,step,condition):
        if not self.contract:
            ok=super().traverse(address,frames,step,condition)
            if ok and self.explicit and self.stop and not self.source and self.stop.get("focusPath"):
                key=self.stop["focusPath"]
                if sum(c.get("focusPath")==key for c in frames[0]["paint"]["stops"])==1:
                    target=json.loads(condition["target"])
                    target["path"]=key
                    self.binding=json.dumps(target,ensure_ascii=False,separators=(",",":"))
                    condition["target"]=self.binding
            return ok
        request=self.contract["requested"]
        self.expected=["key:"+key for key in self.sequence]
        self.bound=self.explicit=True
        self.description=request["region"]+" · "+request["name"]
        self.binding=json.dumps(self.contract,ensure_ascii=False,separators=(",",":"))
        condition.update(kind="focus-bound",target=self.binding)
        for action in self.expected:
            step(action)
        return True

    def direct(self,controls,skip):
        selected=choose_in_region(self.goal,controls)
        if selected and discovery.signature(selected) not in skip and not getattr(self,"path",None):
            self.opener=discovery.signature(selected)
            return self.opener
        return super().direct(controls,skip)

    def prepare(self,address,frames,step,condition,rule):
        self.related=[]
        if (getattr(self,"banner",False) and len(frames)==1 and rule["keys"]==["Escape"]
            and frames[0].get("notice")=={"count":1,"consent":True}
            and re.search(r"cookie|consent|쿠키|동의",self.goal,re.I)):
            condition.update(kind="collapsed",target="@consent")
            self.expected=["key:Escape"]
            self.opened=self.bound=True
            return True
        # Resolve initial-focus assertions from the opened scope alone. Background
        # controls are intentionally excluded even if they expose an identical label.
        if (self.first_focus and len(frames)==2 and frames[1]["action"]["sig"]==self.opener
                and evidence.changed_surface(*frames) and not evidence.ALTERNATIVE.search(self.goal)):
            first,opened=frames
            name=evidence.normalize(opened["action"]["name"])
            controls=[c for c in opened["paint"]["stops"] if c["front"] and not c["blocked"]
                      and not c["hidden"] and (sc:=c.get("scope")) and not sc["ambiguous"]]
            dialog=opened["modal"]["count"]==1 and not first["modal"]["count"]
            candidates=[c for c in controls if (dialog and within(c,"dialog")) or
                        (name and evidence.normalize(c["scope"]["owner"])==name)]
            if candidates:
                label=resilient.requested_label(self.goal)
                match=resilient.bind(self.goal,candidates)
                if match and label and evidence.normalize(match["name"])==label[0]:
                    request=dict(role=match["role"],name=match["name"],visible=bool(evidence.VISIBLE.search(self.goal)))
                    if dialog:
                        request["region"]="dialog"
                    elif name:
                        request["owner"]=opened["action"]["name"]
                    self.opened=True
                    self.expected=[self.opener]
                    self.bound=bool(path_memory.whole(name,evidence.normalize(self.goal))
                            or evidence.NAV.search(self.goal) and evidence.MENU.fullmatch(name))
                    condition.update(kind="focus-bound",target=json.dumps(dict(initial=request),ensure_ascii=False))
                    return True
        ok=super().prepare(address,frames,step,condition,rule)
        if ok and len(frames)>1 and self.expected and not self.keyboard:
            opened=frames[-1]
            before=frames[-2]
            if opened["action"]["type"]=="click":
                owner=evidence.normalize(opened["action"]["name"])
                self.related=[c for c in opened["controls"] if c["onScreen"] and
                    (sc:=c.get("scope")) and not sc["ambiguous"] and
                    ((owner and evidence.normalize(sc["owner"])==owner)
                     or (opened["modal"]["count"]==1 and not before["modal"]["count"] and within(c,"dialog")))]
        return ok

    def destination(self,address,current,skip):
        candidates=[c for c in getattr(self,'related',[]) if c["role"] in ("link","menuitem","tab")
                    and discovery.signature(c) not in skip]
        exact=evidence.literal(self.goal,candidates)
        if exact:
            self.destination_sig=discovery.signature(exact)
            return self.destination_sig
        if candidates:
            self.new=candidates
            if len({evidence.normalize(c["name"]) for c in candidates})<len(candidates):
                return "none"
        return super().destination(address,current,skip)

    def dismiss(self,current,rule,skip):
        if rule["finish"]=="button":
            choices=[c for c in getattr(self,'related',[]) if c["role"]=="button"
                     and evidence.DISMISS.search(c["name"]) and discovery.signature(c) not in skip]
            if choices:
                return discovery.signature(choices[0]) if len(choices)==1 else "none"
        return super().dismiss(current,rule,skip)


class First(Scoped,path_memory.FirstPass):
    pass


class Retry(Scoped,path_memory.RecoveryStrategy):
    pass


class Policy:
    first=First
    retry=Retry
    plan=staticmethod(path_memory.diagnose)


def run_agent(address,folder,sid,spec,check,progress):
    result=path_memory.run_agent(address,folder,sid,spec,check,progress,policy=Policy)
    result["scoped"]=True
    if result.get("kind")=="focus-bound" and result.get("target"):
        target=json.loads(result["target"])
        if (target.get("role")=="tab" and target.get("path") and target.get("sequence")
                and target["sequence"][-1].startswith("Arrow")):
            result["roving"]=True
    return result
