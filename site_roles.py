"""Static general-purpose interaction vocabulary; no domain names or tracking labels."""

import re
import unicodedata

import numpy as np

import site_controls as controls
import site_siglip
import site_workflows

SETS = [
    "option options settings setting preference preferences custom customize customise configuration configure controls adjustment adjust parameter parameters advanced default defaults mode modes toggle switch 설정 환경설정 옵션 맞춤 고급 변경 기본값",
    "select selected choose selection pick picker show hide display enable disable enabled disabled visible visibility view all only exclude include include hidden reset clear reset apply save restore 선택 표시 모두 제외 포함 적용 저장 초기화 숨기기",
    "filters filter search sort sorted sorting rank criteria type types region categories category topic topics channel channels status price brand language languages source target order format 정렬 선택 검색 필터 카테고리 구분 유형 채널 종류 범위 분류 조건",
    "dates date start end from to today time range times duration intervals interval hour day year period hours days daily monthly timezone timezones refresh 일정 날짜 시작 종료 시간 연도 기간 오늘",
    "size weight bold width height radius offset zoom margin padding spacing scale px alignment align orientation layout style shape font fonts preview direction grid columns rows spacing sizes 스타일 크기 높이 간격 글꼴 너비",
    "theme themes color colors colour colours background foreground fill light dark opacity alpha shadow border gradient contrast palette 색상 테마 배경 투명도",
    "version versions versioning install installer release build package download compiler source editor editor output output input preview language console wrap line lines run 실행 버전 설치 결과",
    "input number value values max min minimum maximum range speed level amount ratio units unit volume distance columns value speed tempo scale increment 단위 최대 최소 값",
    "buttons button generate create tool edit editing start component design customize random compare copy load upload export export import 변환 편집 생성 수정 입력",
    "information overview help guide tutorial documentation example examples contact introduction home content about support documentation news pricing privacy policy terms sign login accept cookies signup free learn more started docs 회원 가입 로그인 가이드 안내 소개 정보",
    "calculator convert conversion converter amount reverse swap calculate convert 변환 계산 계산기",
    "data graph charts chart table live trends activity rankings price rates report map statistics metrics show statistics option detail 통계 차트 지도",
]
T = [set(s.split()) for s in SETS]


def words(raw):
    tokens = re.findall(
        r"[^\W\d_]+", unicodedata.normalize("NFKC", " ".join(raw)).casefold()
    )
    words = set(tokens)
    dims = [len(words & v) for v in T]
    senses = [sum(l) for l in (dims[:2], dims[2:4], dims[4:7], dims[:9], dims)]
    return (
        dims
        + senses
        + [
            sum(bool(d) for d in dims[:9]),
            len(words),
            len(tokens),
            sum(d > 1 for d in dims[:9]),
            sum(dims[:9]) / (len(words) + 1),
        ]
    )


def features(ev):
    data = [
        controls.terms(ev.get(k))
        for k in ("fields", "actions", "heading", "samples", "layout")
    ]
    f, a, h, s, l = data
    out = []
    for items in (f, a, f + a, h + s + l[1:], f + a + h + s + l[1:]):
        out.extend(words(items))
    return np.log1p(np.asarray(out, dtype="f"))


K = len(controls.LABELS)
SIZE = (
    site_siglip.DIM
    + controls.DIM
    + len(features({}))
    + len(site_workflows.features({}, None, [], "기타", controls.LABELS))
)


def joint(*blocks):
    """Give each view one vote regardless of the number of fields."""
    return np.concatenate(
        [
            x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-6)
            for x in blocks
        ],
        axis=-1,
    )


def load(f):
    n = f["role_examples"].shape[0]
    if not 1 <= n <= 4096:
        raise ValueError("역할 학습 개수 오류")
    out = {}
    for key, shape in {
        "examples": (n, SIZE),
        "weights": (n, K),
        "mean": (K,),
        "cut": (K,),
        "mix": (K,),
    }.items():
        x = f["role_" + key]
        if (
            x.shape != shape
            or x.dtype.kind != "f"
            or not np.isfinite(x).all()
            or np.abs(x).max() > 100
        ):
            raise ValueError("역할 분류 계수 오류")
        out[key] = x
    if (
        (np.linalg.norm(out["examples"], axis=1) > 2.001).any()
        or np.min(out["mix"]) < 0
        or np.max(out["mix"]) > 1
        or np.min(out["cut"]) <= 0
        or np.max(out["cut"]) > 3
    ):
        raise ValueError("역할 분류 기준 오류")
    policy = f["policy"]
    size = f["compact"]
    if (
        policy.shape != (3,)
        or policy.dtype.kind != "f"
        or not np.isfinite(policy).all()
        or policy.min() < 0
        or policy.max() > 3
        or size.shape != ()
        or size.dtype.kind not in "iu"
        or int(size) not in (0, 768)
    ):
        raise ValueError("역할 적용 기준 오류")
    out.update(control_limits=out.pop("cut"), compact=int(size), policy=policy)
    return out


def predict(model, image, ctrl, ev, flow):
    x = joint(image, ctrl, features(ev), flow)
    kernel = np.exp(1.5 * (model["examples"] @ x - 4.0))
    return np.clip(kernel @ model["weights"] + model["mean"], 0.0, 1.0) * model["mix"]


def invariant(pred):
    """Prove that all possible Qwen labels give the same combined decision."""
    return pred.category in controls.LABELS and all(
        pred.combine(v) == pred.category for v in controls.LABELS
    )
