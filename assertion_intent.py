"""Compile clear acceptance criteria before looking at any page or model output.

The contract contains a requested action, not a locator. Only a live, allowed
opener can be used. Free-form or compound goals stay on the scoped strategy.
"""
import json
import re

import discovery
import evidence
import path_memory
import resilient
import scoped


def find(pattern, text):
    return re.search(pattern, text, re.I)


def clean(text):
    return re.sub(r"^(?:the|its|an?|visible|currently visible)\s+", "", text.strip(), flags=re.I).strip(" \"'‘’“”")


ROLE = r"button|link|input|textbox|field|tab|option|menu item|control|card|checkbox|radio button"
KR = {"링크":"link", "입력란":"input", "버튼":"button", "탭":"tab", "메뉴 항목":"menu item"}
PANEL = r"dialog|modal|popup|lightbox|overlay|drawer|panel|menu|navigation|popover|dropdown"
KEY = r"\b(?:shift\s*\+\s*tab|tab|arrow(?:up|down|right|left)|esc(?:ape)?)\b"
FORBID = r"\b(?:unless|except|either|without|instead|rather|avoid|never|not|until|trap|wrap|skip over|only if|hidden|disabled|notably)\b|않|제외|대신|아니|숨겨"
OPEN = r"\b(?:open(?:ing)?|expand(?:ing)?|click(?:ing)?|tap(?:ping)?|show(?:ing)?)\b|열고|열면|연 뒤|클릭|누르면"
FOCUS = r"(?:keyboard )?focus"
TARGET = r"(?P<name>[^.;!?\n]{1,76}?)\s+(?P<role>"+ROLE+r")\b"
LOCATION = r"\s+(?:inside|within|in|under|on|of)\s+(?:the |that |this |its |an? )?(?P<where>[^.,;!?]{1,50})"
GENERIC = {"next","previous","last","first","second","third","fourth","any","other","another","current",
           "selected","same","corresponding","active","only","should","when","then","must","press","from"}


def destination(text):
    """Read the expectation, never a noun in the earlier action clause."""
    text=text.strip().rstrip(".! ")
    # Separate ordering context from the destination. "Before B" alone
    # must never become a request for B.
    text=re.sub(r"\s+(?:before|above) (?:the |its )?[^.,]+ (?:link|button)$","",text,flags=re.I)
    text=re.sub(r"(?<= link) before [^,.;]+$","",text,flags=re.I)
    text=re.sub(r"\s+itself,?\s*$","",text,flags=re.I)
    # A visible focus ring and node visibility are different assertions.
    if find(r"\b(?:outline|focus ring|focus indicator|visible keyboard focus)\b",text):return None
    if m:=find(r"(?:^|[.,;]\s*)(?:the )?focused (.+?)\s+(link|button|input) (?:should|must) be visible(?: and unobstructed(?: by [^,.;]+)?)?$",text):
        return dict(name=clean(m[1]),role=m[2].lower(),region="",visible=True)
    if m:=find(r"\bfocus (?:should|must) (?:move to|land on|reach|be on) (?:the )?(?:[\w-]+ ){0,3}(?:display|output|readout) (?:showing|reading) [‘“\"']?([^.;!?]{1,24})[’”\"']?$",text):
        return dict(name=clean(m[1]),role="output",region="",visible=True)
    if m:=find(r"\bfocus (?:should|must) (?:move to|land on|reach|be on) ([^,.;]{1,64}?), (?:the |an? )?(?:first |last )?(?:answer|option|choice) (?:to|in) ",text):
        return dict(name=clean(m[1]),role="control",region="",visible=True)
    if m:=find(r"\bfocus (?:should|must) (?:move to|land on|reach|be on) ([^,.;]{1,64}?) (?:in|inside|within) (?:the |that )?(?:same )?(group|panel|action panel)$",text):
        if not find(r"\b(?:"+ROLE+r")$",m[1]):
            return dict(name=clean(m[1]),role="control",region="group" if m[2].lower()=="group" else "panel",visible=True)

    for pattern in (
        r"(?:^|[.,;]\s*|\bthen\s+)"+TARGET+"(?:"+LOCATION+r")?\s+(?:should|must|will) "
            r"(?:(?:receive|get|have|gain|retain|keep) (?:the )?(?:initial )?"+FOCUS+r"|be focused)$",
        r"\b(?:(?:should|must|will) (?:move (?:the )?(?:keyboard )?focus to|focus(?: on)?|reach|land on|go to|"
            r"move to|be (?:on|at)|be placed on|end up on|shift to)|focus (?:moves|goes) to)\s+"+
            TARGET+"(?:"+LOCATION+r")?$",
        r"\b(?:should|must) (?:reach|focus|move focus to) (?:the )?(?:center |visible )?"
            r"(?P<role>button|link|tab) (?:named |labelled |labeled )?(?P<name>[^.;!?]{1,72})$",
        r"\b(?:first|last) (?P<role>link|button|menu item)[,:]\s*(?P<name>[^.,;!?]{1,72})$",
        r"\b(?:first|last) (?:\w+ ){0,2}(?P<role>card|menu item) (?P<name>[^.,;!?]{1,72}) "
            r"(?:should|must) (?:receive|have|get) "+FOCUS+"$",
        r"(?P<name>[^.,;!?]{1,64}?)\s*(?P<role>링크|버튼|입력란|탭|메뉴 항목)(?:으로|로|에|이|가)\s*(?:키보드 )?포커스",
    ):
        m=find(pattern,text)
        if not m:continue
        role=m["role"].lower()
        name=clean(clean(m["name"]))
        if role=="card":
            name=re.sub(r" (?:game|product|article|profile|project|course|tool)$","",name,flags=re.I)
            if " card "+m["name"] in text:name=m["name"].strip()

        where=m.groupdict().get("where","") or ""
        if role in KR:
            pieces=re.split(r"(?:누르면|누르고|클릭하면|열면|연 뒤|열고|[,.])\s*",name)
            name=pieces[-1]
            scope=find(r"^(헤더|푸터|메뉴|모달|본문)(?: 안의|의|에서)?\s+",name)
            if scope:where,name=scope[1],name[scope.end():]
            name=clean(name)
        if not 0<len(name)<=72 or not evidence.normalize(name) or GENERIC.intersection(evidence.normalize(name).split()):
            continue
        if find(r"\b(?:and|to reach|to focus|time[s]?|twice|once|goes to|focus on)\b|포커스|누르",name):continue
        region=scoped.area(where)
        return dict(name=name,role=KR.get(role,role),region=region,visible=bool(evidence.VISIBLE.search(text)))
    return None


def launcher(lead):
    lead=re.sub(r"^(?:on (?:a )?(?:mobile|desktop|phone)|in (?:the )?app)\s+(?=click\b|tap\b|open\b)","",lead,flags=re.I)
    lead=re.sub(r"^(?:when |after )?(?:the )?((?:mobile )?(?:navigation )?menu) opens\b",r"open \1",lead,flags=re.I)
    m=find(r"(?:^|[,.]\s*|\b(?:after|when|by)\s+)(?:open(?:ing)?|expand(?:ing)?|click(?:ing)?|tap(?:ping)?) "
           r"(?:on )?(?:the )?([^,.;]+)",lead)
    name=(m[1] if m else lead).strip()
    if not m:
        kr=find(r"^(.*?)(?:을|를)?\s*(?:열고|연 뒤|열면|클릭|누르면)",name)
        if kr:name=kr[1]
        elif not find(r"\b(?:button|link)\b",name):return None
    name=re.split(r"\s+(?:should|must|will|and|then|press|pressing|followed by|using)(?:\s+|$)",name,flags=re.I)[0]
    name=re.sub(r"\s+(?:on (?:a )?(?:mobile|desktop|phone)|with (?:the )?(?:navigation|menu) button|in (?:the )?(?:[\w-]+ ){0,2}group)$","",name,flags=re.I)
    loc=find(r"\b(?:in|on|inside|within|from) (?:the )?(header|footer|sidebar|main)\b|^(헤더|푸터|본문)(?:의|에서)",name)
    zone=scoped.area(loc[0]) if loc else ""
    if loc:name=name[:loc.start()]+" "+name[loc.end():]
    name=re.sub(r"\s+(?:in|on|inside|within) (?:the )?[\w -]+ (?:section|area)$","",name,flags=re.I)
    role=find(r"(?:\b(button|link)|\s*(버튼|링크))\s*(?:을|를)?$",name)
    kind=(role[1] or KR[role[2]]).lower() if role else ""
    name=(name[:role.start()] if role else name).strip(" ‘“’”\"'")
    if not m:name=re.sub(r"^(?:the |an? )","",name,flags=re.I)
    if not name or len(name)>72 or not evidence.normalize(name) or find(r"\b(?:first|last|each|any|one of|press|select a)\b",name):return None
    generic=bool(evidence.MENU.fullmatch(evidence.normalize(name)) or find(r"^(?:mobile |navigation |모바일 )?(?:navigation )?(?:drawer|hamburger menu|메뉴)$",name))
    return dict(name=name,role=kind,region=zone,menu=generic)


def reveal(goal):
    # Reverse order and first-person outcomes also describe a transition.
    if m:=find(r"^(.+?) (?:should|must) be visible (?:after|when) (?:I )?((?:open|click|expand)\w* .+)$",goal):
        goal=m[2].rstrip(".! ")+" should reveal "+m[1]
    if m:=find(r"^(.+?),\s*(?:I |we )?(?:should|must) see (.+)$",goal):
        goal=m[1]+" should reveal "+m[2]
    part=re.split(r"\b(?:should|must|will)\s+(?:open|reveal|show|display|bring up|expand)\s+",goal,flags=re.I)
    if len(part)==2:
        lead,post=part
    else:
        m=find(r"^(.+?)[.,;]\s*(.+?)\s+(?:should|must|will) (?:appear|open|be (?:shown|displayed|visible))\s*[.!]?$",goal)
        if not m:
            m=find(r"^(.+?(?:열면|클릭하면|누르면))\s*(.+?)(?:이|가)\s*(?:표시|나타|열려|보여)",goal)
            if not m:return None
        lead,post=m[1],m[2]
    opener=launcher(lead)
    if not opener:return None
    post=clean(post.strip().rstrip(".! "))
    item=find("^"+TARGET+"(?:"+LOCATION+")?$",post)
    if item and not find(r"\b(?:with|containing)\b",post):
        where=item.groupdict().get("where") or ""
        return opener,dict(test="reveal",name=clean(item["name"]),role=item["role"].lower(),
                           region=scoped.area(where) or ("menu" if opener["menu"] else ""))
    m=find(r"^(?:(.{1,40}?) )?(dialog|modal|popup|popover|menu|drawer|대화상자|모달|메뉴)(?: (?:with|containing) (.+))?$",post)
    if not m:return None
    region="menu" if m[2].lower() in ("menu","drawer","메뉴") else "dialog"
    target=dict(test="reveal",name="",role="",region=region)
    if m[1] and region=="dialog" and m[1].lower() not in ("new","modal","popup"):
        target["title"]=clean(m[1])

    if m[3]:
        detail=clean(m[3])
        sub=find("^"+TARGET+"$",detail)
        if sub:target.update(name=clean(sub["name"]),role=sub["role"].lower())
        elif find(r"^(?:[\w-]+ ){0,2}(?:options|choices)$",detail):target.update(role="choices",name=detail)
        else:return None
    return opener,target


def close_goal(goal,keys):
    # Only terminal Escape following an explicit open operation.
    if resilient.START_OPEN.search(goal) or not find(r"\b(?:close|dismiss|collapse|hide)\b|닫",goal):return None
    split=re.split(r"\besc(?:ape)?\b",goal,flags=re.I)
    if len(split)!=2 or find(KEY,split[1]) or len(keys)+2>discovery.MAX_STEPS:return None
    if find(r"\b(?:to reach|to move to|to focus|after reaching|close button|click outside|before pressing)\b",goal):return None
    # A named field label can disambiguate repeated action buttons. Never
    # synthesize an nth selector or use the first unrelated control on the page.
    field=find(r"\bclick (?:the )?(first )?([^.,;]{1,48}?) button for (?:the )?([^.,;]{1,56})[.,;]",split[0])
    if field and field[0].lower().startswith("click "):
        op=dict(name=clean(field[2]),role="button",region="",menu=False,field=clean(field[3]),first=bool(field[1]))
    else:
        op=launcher(split[0])
    if not op:return None
    returning=bool(find(r"\bfocus\b|포커스",goal))
    if returning and not (find(r"\b(?:return|restore|back)\b|돌아|복귀",goal) and
                          find(r"\b(?:opener|trigger|button)\b|버튼",goal)):return None
    region="menu" if op["menu"] else "dialog" if find(r"\b(?:modal|dialog|popup|picker)\b|대화상자|모달",goal) else None
    if not region:return None
    return dict(version=2,opener=op,keys=keys+["Escape"],
                expect=dict(test="return" if returning else "close",name="",role="",region=region))


def wrap_goal(goal):
    """Only explicit source, boundary, key order and destination are eligible."""
    if find(FORBID,re.sub(r"\bwrap\b","",goal,flags=re.I)):return None
    m=find(r"\bfocus (?:should|must) wrap to (?:the )?([^,.;]{1,64}) (?:inside|in|within) (?:the )?(?:[\w-]+ ){0,2}(menu|navigation panel|dialog|modal)\.?$",goal)
    origin=find(r"\b(?:from|to reach) (?:the )?([^,.;]+?)(?: on (?:the )?[^,.;]*(?:dialog|modal))?[,.;]",goal)
    keys=resilient.key_sequence(goal)
    if not m or not origin or not 1<=len(clean(origin[1]))<=72 or keys not in (["Shift+Tab"],["Tab"],["Shift+Tab","Tab"],["Tab","Shift+Tab"]):return None
    op=launcher(goal) if find(OPEN,goal.split(".")[0]) else None
    if not op and (len(keys)<2 or find(OPEN,goal)):return None
    if op and not op["menu"]:return None
    return dict(version=2,opener=op,keys=keys,expect=dict(test="focus",name=clean(m[1]),role="control",
        region="menu" if op else "dialog",visible=True,checkpoint=clean(origin[1])))


def compile_goal(goal):
    goal=path_memory.normalize_counts(goal.strip())
    goal=re.sub(r"(?i)(Escape|Esc|Tab|ArrowDown|ArrowUp|ArrowLeft|ArrowRight)(?=키|을|를|로)",r"\1 ",goal)
    if not goal or len(goal)>400 or evidence.ALTERNATIVE.search(goal) or evidence.NESTED.search(goal):return None
    if find(FORBID,goal) and not find(r"\bwrap\b",goal):return None
    if find(r"\b(?:click|tap|open|expand)\w*\b.{0,100}?(?:,|[.;]|\bthen\b|\band\b)\s*(?:(?:and )?then )?(?:click|tap|open|expand)\b",goal):return None
    if find(r"\b(?:tab|arrow(?:up|down|left|right))(?: key)?\s+(?:0|[7-9]|\d{2,})\s+times?\b",goal):return None
    if find(r"\b(?:enter|spacebar|double.click|hover|type into|drag|submit|reload|navigate to)\b",goal):return None
    if find(r"\bwrap\b",goal):return wrap_goal(goal)
    keys=resilient.key_sequence(goal)
    if find(r"(?:press|hit|누르).{0,10}\b(?:tab|arrow\w+)\b",goal) and not keys:return None
    if find(r"\besc(?:ape)?\b",goal):
        result=close_goal(goal,keys)
        if result and (m:=find(r"\bwith (?:the )?([^,.;]{1,48}) (?:link|button|item) focused",goal)):
            result["expect"]["checkpoint"]=clean(m[1])
        return result
    if find(r"\b(?:from|starting (?:at|on)) (?:the )?[^.,]*(?:button|link|input|text area|field|tab stop)\b",goal):
        return None
    focus=destination(goal) if find(r"\bfocus(?:ed)?\b|포커스|should (?:reach|land on)",goal) else None
    opener=None
    if focus:
        target=dict(test="focus",**focus)
        first_key=find(KEY,goal)
        prefix=goal[:first_key.start()] if first_key else goal
        if find(OPEN,prefix):
            opener=launcher(prefix)
            if not opener:return None
            if not target["region"]:
                if opener["menu"]:target["region"]="menu"
                elif find(r"\b(?:modal|dialog)\b|모달|대화상자",goal):target["region"]="dialog"
            if find(r"\b(?:first|last) (?:link|button|menu item)[,:]",goal):
                target["edge"]="first" if find(r"\bfirst\b",goal) else "last"
        elif not keys:
            return None
        if find(r"\b(?:before|after|while) (?:opening|closing)|\b(?:to reach|to focus) .{1,50}[.,] (?:then )?(?:press )?arrow",goal):
            return None
        if not opener and any(k not in ("Tab","Shift+Tab") for k in keys):return None
        if not opener and find(r"\b(?:click|open|expand|tap)\s+(?:the |a )?[^,.]+,?\s+then\b",goal):return None
    else:
        if keys or find(r"\bfocus\b|포커스",goal):return None
        parsed=reveal(goal)
        if not parsed:return None
        opener,target=parsed
    if len(keys)+int(bool(opener))>discovery.MAX_STEPS:return None
    if find(r"(?:press|hit|누르).{0,10}\b(?:tab|arrow\w+)\b",goal) and not keys:return None
    return dict(version=2,opener=opener,keys=keys,expect=target)


def opener_name(text):
    return evidence.normalize(text.replace("_"," "))


def match_opener(request,controls,*,recover=False):
    def compatible(c):
        if c["role"] not in ("link","button","menuitem","tab","radio","option") or not path_memory.available(c):return False
        if request["role"] and c["role"]!=request["role"]:return False
        if not c.get("binding") or c["scope"]["ambiguous"]:return False
        if (zone:=request["region"]) and not scoped.within(c,zone):
            if not (zone=="header" and scoped.within(c,"nav") and not scoped.within(c,"footer")):return False
        return True
    candidates=[c for c in controls if compatible(c)]
    name=opener_name(request["name"])
    exact=[c for c in candidates if opener_name(c["name"])==name]
    if request.get("field"):
        candidates=[c for c in exact if opener_name(c.get("field",""))==opener_name(request["field"])]
        if request.get("first") and candidates and candidates[0]["order"]!=1:return None
        return evidence.unique(candidates)
    if recover and not exact and not request["menu"]:
        exact=[c for c in candidates if c.get("disclosure") and opener_name(c["disclosure"])==name]
    if not exact and not request["menu"] and not request["role"]:
        short=re.sub(r" (dialog|modal|popup|대화상자|모달)$","",name)
        exact=[c for c in candidates if opener_name(c["name"])==short]
    if not exact and not request["menu"] and len(name.split())>1:
        exact=[c for c in candidates if opener_name(c["scope"].get("heading",""))==name]
    if not exact and request["menu"]:
        exact=[c for c in candidates if c["role"]=="button" and evidence.MENU.fullmatch(evidence.normalize(c["name"]))]
    return evidence.unique(exact)


def description(contract):
    t=contract["expect"]
    verb={"focus":"포커스","reveal":"새로 표시","close":"닫힘","return":"닫힘과 포커스 복귀"}[t["test"]]
    return " · ".join(filter(None,[verb,t.get("region"),t.get("name"),t.get("role")]))


class Compiled:
    def __init__(self,*args):
        super().__init__(*args)
        self.assertion=compile_goal(self.goal)
        if self.assertion and self.assertion["opener"] and self.assertion["opener"]["menu"] and getattr(getattr(self,"path",None),"mode",None)=="rebind":
            # One semantic pass can disambiguate a translated menu opener.
            # Do not use it for an arbitrary named click or duplicate controls.
            self.assertion=None
        if not self.assertion:return
        self.runner=discovery.ROOT/"audit/assertions.mjs"
        self.keyboard=not self.assertion["opener"]
        self.inspect_open=not self.keyboard
        self.binding=json.dumps(self.assertion,ensure_ascii=False,separators=(",",":"))
        self.description=description(self.assertion)
        self.expected=["key:"+k for k in self.assertion["keys"]]
        self.opener=None
        self.control=None

    def plan(self,address):
        if not self.assertion:return super().plan(address)
        kind={"focus":"focus-bound","reveal":"expanded","close":"collapsed","return":"focus-return"}[self.assertion["expect"]["test"]]
        self.rule=dict(kind=kind,target=self.binding,keys=self.assertion["keys"],button=False,finish="keys")
        return self.rule

    def initial(self,frames,rule):
        if not self.assertion:return super().initial(frames,rule)
        return False

    def traverse(self,address,frames,step,condition):
        if not self.assertion:return super().traverse(address,frames,step,condition)
        if frames[0]["boundary"]["busy"]:return False
        for key in self.expected:step(key)
        return True

    def openers(self,address,controls,skip):
        if not self.assertion:return super().openers(address,controls,skip)
        self.control=match_opener(self.assertion["opener"],controls,recover=hasattr(self,"path"))
        if getattr(self,"path",None) and self.path.opener and (
                not self.control or discovery.signature(self.control)!=self.path.opener):
            return []
        return [self.control] if self.control and discovery.signature(self.control) not in skip else []

    def direct(self,controls,skip):
        if not self.assertion:return super().direct(controls,skip)
        if len(controls)!=1:return "none"
        self.opener=discovery.signature(controls[0])
        return self.opener

    def advance(self,frames,skip):
        if not self.assertion:return super().advance(frames,skip)
        return None

    def can_probe(self,frames,rule):
        if not self.assertion:return super().can_probe(frames,rule)
        return len(frames)==2 and frames[-1]["action"]["sig"]==self.opener

    def prepare(self,address,frames,step,condition,rule):
        if not self.assertion:return super().prepare(address,frames,step,condition,rule)
        return self.can_probe(frames,rule)

    def verify(self,address,route,steps,kind,target):
        if not self.assertion:return super().verify(address,route,steps,kind,target)
        if target!=self.binding or kind!=self.rule["kind"]:return "target"
        actual=([self.opener] if self.assertion["opener"] else [])+self.expected
        if not actual or route!=actual or len(steps)!=len(actual)+1:return "operation"
        return "aligned"

    def review(self,address,raw):
        result=super().review(address,raw)
        if self.assertion:
            result["assertion"]=self.description
            if result["review"]["status"]=="aligned":
                result["review"]["reason"]="요청한 조작 확인 · "+self.description
        return result


class First(Compiled,scoped.First):
    pass


class Retry(Compiled,scoped.Retry):
    pass


class Policy:
    first=First
    retry=Retry

    @staticmethod
    def plan(goal,strategy,result,frames,events):
        if not strategy.assertion:return path_memory.diagnose(goal,strategy,result,frames,events)
        if result["reached"]:
            return path_memory.Plan("settle","동일한 조작과 검증 조건으로 화면이 안정된 후 다시 확인합니다.",wait=True)
        if frames and (frames[0]["boundary"]["busy"] or not frames[0]["controls"]):
            return path_memory.Plan("loading","화면을 기다린 뒤 지정한 대상만 다시 찾습니다.",wait=True)
        op=strategy.assertion.get("opener")
        if op and not op["menu"] and not result["route"] and frames:
            candidate=match_opener(op,frames[0]["controls"],recover=True)
            if candidate and candidate.get("disclosure"):
                return path_memory.Plan("rebind","열기 동사가 붙은 버튼의 이름과 팝업 속성을 첫 화면과 다시 대조합니다.",discovery.signature(candidate))
        if op and op["menu"] and not op["region"] and not result["route"] and frames:
            eligible=[c for c in frames[0]["controls"] if c["role"]=="button" and
                      path_memory.available(c) and c.get("binding")]
            if eligible and not any(evidence.MENU.fullmatch(opener_name(c["name"])) for c in eligible):
                return path_memory.Plan("rebind","메뉴 버튼 이름이 요청과 다른 언어인지 기존 영역 탐색으로 확인합니다.")
        return None


def run_agent(address,folder,sid,spec,check,progress):
    result=path_memory.run_agent(address,folder,sid,spec,check,progress,policy=Policy)
    result.update(scoped=True,compiled=True)
    return result
