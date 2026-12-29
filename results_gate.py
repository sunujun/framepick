"""Learn the contents of an open search panel, separately from its presence.

Text lives only in layout(). Export bounded aggregate signals, never strings,
tokens, coordinates of individual text runs, host names or ground truth.
"""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata

KINDS = ("empty", "none", "popular", "results")
WEIGHTS = Path(__file__).parent / "models/results_gate.json"
CUES = {
    "miss": r"\bno (?:search )?(?:matching )?(?:results?|matches|items|products?|documents?|hits?)\b|\b0 (?:results?|matches|hits)\b|nothing found|(?:couldn.t|did not|could not|can.t) find|no .*? found for|검색\s*결과.{0,6}없|일치하는.{0,12}없|결과가 없습니다|該当.{0,8}ありません|没有找到|未找到|aucun résultat|keine (?:treffer|ergebnisse)|sin resultados",
    "history": r"no recent|recent search|no history|최근 검색|검색 기록|recently viewed",
    "terms": r"(?:top|popular|trend(?:ing)?|common|suggested|frequent|hot|related|recommended) (?:search|terms?|queries|keywords?|questions?)|people (?:also )?(?:ask|search)|try searching|you can ask|인기\s*검색|연관 검색|추천 검색|자주 찾|热门搜索|よく検索",
    "suggest": r"suggestions?|trending|popular|frequently|추천|인기",
    "money": r"[$£€¥₩]\s*\d|\d[.,]\d\d\b|\d\s*(?:원|usd|eur|gbp|cad|jpy)\b",
    "cards": r"products?|shop now|add to|quick (?:view|shop)|in stock|sold out|bestsellers?|best sell|you (?:may|might) (?:also )?like|recommend(?:ed|ations)|상품|제품",
    "docs": r"\b(?:api|guide|reference|docs?|tutorial|installation|overview|getting started|authentication|endpoint|sdk)\b|문서|가이드",
    "matches": r"(?:view|see|show) all|[1-9]\d* (?:results?|matches)|search results|결과 더보기|모두 보기",
    "instruction": r"start typ|type to search|enter (?:a|your)|to (?:select|navigate|close)|press|검색어를 입력|검색하려면",
    "failure": r"something went wrong|loading|try again|could not load|failed to|오류|잠시만",
    "query": r"search|ask (?:ai|a question)|검색|찾기|recherche|suche|buscar|検索|搜索",
}
PATTERNS = {k: re.compile(v) for k,v in CUES.items()}
SHAPE = ("size","short","detail","column","pitch","peers","grid","price_rows","doc_rows","mixed","buttons")
NAMES = ("ocr",) + tuple(CUES) + tuple(p+"_"+k for p in ("panel","center","side")
                                           for k in (*SHAPE,*CUES))


def _repeat(lines):
    """Peer titles share a left edge and type height. Compare gaps as well as count."""
    column = pitch = peers = grid = mixed = 0
    for x,y,h,words,cues in lines:
        stack = sorted(b for a,b,c,_,_ in lines if b>y+.012 and abs(a-x)<.022
                       and .68*h<=c<=1.48*h and b-y<.55)
        row = [e for a,b,c,_,e in lines if a>x+.08 and abs(b-y)<.012 and .7*h<=c<=1.45*h]
        column = max(column, len(stack))
        peers = max(peers, len(row))
        if row and stack:
            grid += 1
        if stack and any(y+.012<b<stack[0]-.006 and abs(x-a)<.055 and c<h*.93
                         for a,b,c,_,_ in lines):
            mixed += 1
        gaps = [b-a for a,b in zip([y]+stack, stack) if b-a>.019]
        pitch = max([pitch]+[sum(abs(g-f)<.007+.10*g for f in gaps) for g in gaps])
    return dict(size=len(lines)/18, short=sum(n<=3 for *_,n,_ in lines)/10,
                detail=sum(n>=6 for *_,n,_ in lines)/6, column=column/6, pitch=pitch/5,
                peers=peers/4, grid=grid/6, mixed=mixed/3,
                buttons=sum(n<=3 and w["terms"]==0 and w["money"]==0 for *_,n,w in lines)/8,
                price_rows=sum(w["money"] for *_,w in lines)/3,
                doc_rows=sum(w["docs"] for *_,w in lines)/5,
                **{k:float(any(w[k] for *_,w in lines)) for k in CUES})


def layout(regions):
    if not regions:
        return [0.]*len(NAMES)
    lines=[]
    for r in regions[:256]:
        t=" ".join(unicodedata.normalize("NFKC",r["text"]).casefold().split())[:240]
        if len(t)<2 or r.get("confidence",1)<.22:
            continue
        cues={k:int(bool(p.search(t))) for k,p in PATTERNS.items()}
        lines.append((r["x"],r["y"]+r["h"]/2,r["h"],len(t.split()),cues))
    # When a query was typed and the placeholder disappeared, keep an independent
    # centre and drawer view. Do not let navigation dominate the aligned rows.
    anchor=next((l for l in sorted(lines,key=lambda l:l[1]) if l[-1]["query"]
                 and l[1]<.48 and l[3]<=8 and not l[-1]["terms"]),None)
    x,y=(anchor[0],anchor[1]) if anchor else (.24,.1)
    zones={"panel":(max(.01,x-.09),min(1.,x+.54),y+.013,min(.96,y+.72)),
           "center":(.16,.77,.12,.87),"side":(.62,.99,.095,.93)}
    values=dict(ocr=1.,**{k:float(any(w[k] for *_,w in lines)) for k in CUES})
    for key,(left,right,top,bottom) in zones.items():
        area=[l for l in lines if left<=l[0]<=right and top<=l[1]<=bottom][:72]
        values.update({key+"_"+k:v for k,v in _repeat(area).items()})
    return [round(min(1.,values[k]),6) for k in NAMES]


@lru_cache(maxsize=1)
def load():
    raw=WEIGHTS.read_bytes()
    model=json.loads(raw)
    if model["names"]!=list(NAMES) or model["version"]!=1:
        raise ValueError("검색 결과 분류 모델 버전을 확인하세요.")
    return model,hashlib.sha256(Path(__file__).read_bytes()+b"\0"+raw).hexdigest()


def signature():
    return load()[1]


def error_inputs(row,scores):
    # Only first-pass information and panel semantics. No downstream votes,
    # state overrides, reference tasks or evidence computed by the reviewer.
    first=row.get("first")=="목록"
    confidence=float(row.get("confidence") or 0.)
    support=scores["results"]
    return {"list":float(first),"confidence":confidence,
            "conflicts":1-support if first else support,
            "confident_conflict":confidence*(1-support if first else support),
            "proposed_list":support,"strong_negative":scores["none"]+scores["popular"],
            "first_"+str(row.get("first")):1.,"overlay_"+str(row.get("overlay4")):1.,
            "page_"+str(row.get("page4")):1.,"layer_"+str(row.get("layer4")):1.}


def content_inputs(vec):
    x=dict(zip(NAMES,vec,strict=True))
    # Popular terms can coexist with real products. A heading and a dense
    # column of short phrases is different from repeated price/title pairs.
    cue=max(x["terms"],.65*x["suggest"])
    for key in ("panel","center","side"):
        def local(k):
            return x[key+"_"+k]
        listing=max(local("price_rows"),local("doc_rows")*local("detail"),
                    local("mixed"),local("grid")*local("cards"))
        terms=max(local("terms"),.6*local("suggest"),.35*cue)
        x[key+"_items_with_terms"]=terms*listing
        x[key+"_short_terms_only"]=terms*local("short")*(1-listing)
        x[key+"_terms_no_price"]=terms*(1-local("price_rows"))
        x[key+"_item_sequence"]=max(local("pitch"),local("column"))*listing
        x[key+"_prose_pairs"]=local("detail")*local("column")
    return x


def logits(x,m):
    return [sum(f*w.get(k,0.) for k,f in x.items())+bias
            for w,bias in zip(m["weights"],m["bias"],strict=True)]


def classify(vec,model):
    z=logits(content_inputs(vec),model)
    values=[math.exp(v-max(z)) for v in z]
    return {k:round(v/sum(values),7) for k,v in zip(KINDS,values,strict=True)}


def error_score(row,scores,model):
    logit,=logits(error_inputs(row,scores),model)
    return round(1/(1+math.exp(-logit)),7)


def decide(row,vec):
    if (row.get("search_state")!="active" or not row.get("first") or row.get("error")
            or row.get("first_error")):
        return "inactive",None,None,None
    if not vec[0]:
        return ("results" if row.get("search_task")=="results" else "empty"),None,None,None
    model=load()[0]
    scores=classify(vec,model["kind"])
    kind=max(scores,key=scores.get)
    risk=error_score(row,scores,model["error"])
    proposal="목록" if kind=="results" else "기타"
    # For a competing override, require support for disagreeing with the
    # initial Qwen category. If they agree, do not reverse a confident review
    # on weak OCR alone. Never rewrite the answer to an explicit second probe.
    contradicts=(row["first"]=="목록")!=(proposal=="목록")
    support=scores["results"] if proposal=="목록" else 1-scores["results"]
    if (row.get("retry_status")=="changed" or row.get("review_error")
        or row.get("predicted") not in ("기타","목록")
        or support<model["min_support"] or (risk if contradicts else 1-risk)<model["min_vote"]):
        proposal=None
    return kind,scores,risk,proposal
