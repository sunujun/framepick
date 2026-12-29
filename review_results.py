"""Search contents use the same OCR pass and the same two Qwen responses as stable."""
import hashlib
from pathlib import Path

import results_gate as gate
import review_stable as prior
import stable_ocr

price, review, cache_key, supported = prior.price, prior.review, prior.cache_key, prior.supported
observe, OBSERVED = prior.observe, prior.OBSERVED
EXTRA = ("list_features","result_kind","kind_scores","list_error_score","before_list",
         "list_changed","before_list_detail")
FIELDS = prior.FIELDS + EXTRA
TARGET_MS = 5000
DETAIL = ("decision","search_task","foreground")


def settings():
    return {**prior.settings(),"policy":"qwen-results-v1",
            "trigger":"Search result semantics, predicted Qwen list errors and projected queue delay",
            "window_target_ms":TARGET_MS,
            "results_sha256":hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            "results_gate_sha256":gate.signature()}


def flush(count,age,recent,last_review):
    """Account for the next 4B image and service of earlier requests ahead of a new one."""
    if count>=3 or age>=TARGET_MS:
        return True,False
    next_screen=max(recent[-3:],default=0.)
    early=(age+next_screen>=TARGET_MS or count*last_review>=TARGET_MS
           or (count>1 and age+max(last_review,next_screen)>=TARGET_MS))
    return early,early


def primary(raw,query,observe=lambda pid:None,*,ocr=True):
    reader=stable_ocr.Reader()
    features=gate.layout(None)
    def capture(data,watch):
        regions=reader(data,watch)
        features[:]=gate.layout(regions)
        return regions
    first=prior.prior.primary(raw,query,observe,ocr=capture if ocr else False)
    return dict(first,ocr_attempts=reader.attempts,ocr_recovered=reader.recovered,list_features=features)


def resolve(row,list_features):
    vec=gate.layout(None) if list_features is None else list_features
    before=row["predicted"]
    saved={k:row[k] for k in DETAIL}
    kind,scores,risk,proposal=gate.decide(row,vec)
    if proposal and proposal!=before:
        row.update(predicted=proposal,foreground=proposal,
                   search_task="results" if proposal=="목록" else "query",
                   decision="검색 영역 안에 개별 항목이 반복되는지와 표시 문구, 첫 판정의 오류 가능성을 함께 확인했습니다.")
    return dict(row,list_features=vec,result_kind=kind,kind_scores=scores,list_error_score=risk,
                before_list=before,list_changed=row["predicted"]!=before,before_list_detail=saved)


def adjust(row,observation,*,ocr_attempts=0,ocr_recovered=False,list_features=None):
    return resolve(prior.adjust(row,observation,ocr_attempts=ocr_attempts,
                                ocr_recovered=ocr_recovered),list_features)


def finish(first,review):
    return resolve(prior.finish(first,review),first.get("list_features"))


def validate(row,classes):
    err=ValueError("검색 결과 분류와 목록 교정 기록이 일치하지 않습니다.")
    if any(k not in row for k in FIELDS):
        raise err
    saved,vec=row["before_list_detail"],row["list_features"]
    if (not isinstance(saved,dict) or set(saved)!=set(DETAIL) or type(row["list_changed"]) is not bool
        or not isinstance(vec,list) or len(vec)!=len(gate.NAMES)
        or any(type(x) not in (int,float) or not 0<=x<=1 for x in vec)):
        raise err
    original={k:v for k,v in row.items() if k not in EXTRA}
    original.update(saved,predicted=row["before_list"])
    reviewed=prior.validate(original,classes)
    if resolve(original,vec)!=row:
        raise err
    return reviewed
