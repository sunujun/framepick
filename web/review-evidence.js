export const checksStable = (mode) => mode === "stable" || mode === "results";
export const checksVeto = (mode) => mode === "veto" || checksStable(mode);
export const checksContest = (mode) => mode === "contest" || checksVeto(mode);
export const checksLocality = (mode) => mode === "locality" || checksContest(mode);
export const checksMotion = (mode) => mode === "motion" || checksLocality(mode);
export const checksTransition = (mode) => mode === "transition" || checksMotion(mode);
export const checksJoint = (mode) => mode === "joint" || checksTransition(mode);
export const checksStructure = (mode) => mode === "structure" || checksJoint(mode);
export const checksPurpose = (mode) => mode === "purpose" || checksStructure(mode);
export const checksState = (mode) => mode === "layers" || checksPurpose(mode);
export const checksOrigin = (mode) => mode === "origin" || checksState(mode);
export const checksFocus = (mode) => mode === "focus" || checksOrigin(mode);
export const checksSemantic = (mode) => mode === "semantic" || mode === "utility" || checksFocus(mode);
export const checksRefined = (mode) => mode === "refined" || checksSemantic(mode);
export const checksSpatial = (mode) => mode === "spatial" || checksRefined(mode);
export const checksRegion = (mode) => mode === "detector" || checksSpatial(mode);
export const checksPixels = (mode) => mode === "pixel" || checksRegion(mode);
export const checksTask = (mode) => mode === "surface" || checksPixels(mode);
export const checksSearch = (mode) => mode === "search" || checksTask(mode);
export const scansText = (mode) => mode === "banner" || checksSearch(mode);
export const integratedReview = (mode) => mode === "fused" || scansText(mode);

export function searchLabel(state) {
  if (state === "active") return "열린 검색창";
  if (state === "inline") return "일반 입력란";
  if (state === "unknown") return "검색 미확인";
  return "";
}

// The model input still describes its pre-retry task. Display and filter by
// the final accepted action when the extra question actually changed it.
export function resolvedSearchTask(p) {
  if (p?.search_state === "active" && p.retry_status === "changed") {
    if (p.retry_action === "browse") return "results";
    if (p.retry_action === "enter_query") return "query";
  }
  return p?.search_task;
}

export function taskLabel(task) {
  if (task === "query") return "검색어 입력";
  if (task === "results") return "결과 탐색";
  if (task === "unknown") return "작업 미확인";
  return "";
}

const panelCues = {
  close: "닫기 표시",
  shade: "배경 가림 또는 영역 경계",
  dialog: "대화상자 경계",
  drawer: "측면 패널 경계",
};
export const hasPixelPanel = (p) => Object.hasOwn(panelCues, p?.pixel_cue);

export function validBox(box) {
  if (!Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return false;
  const [x, y, w, h] = box;
  return x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1.000001 && y + h <= 1.000001;
}

export function regionLabel(p) {
  if (p?.region_kind === "search") return "검색창";
  if (p?.region_kind === "banner") return "배너";
  return "";
}

export function focusLabel(reason) {
  if (reason === "detail") return "확대 재검토";
  if (reason === "context") return "원본 축소";
  if (reason === "skip") return "재검토 생략";
  return "";
}

const roles = {
  settings: "설정 선택지",
  results: "검색 결과",
  query: "검색어 입력",
  inline: "일반 입력란",
  background: "배경 콘텐츠",
};
const retryReasons = {
  error_risk: "4B 오답 가능성이 높음",
  low_support: "후보를 뒷받침하는 단서 부족",
  role_conflict: "요소 역할과 유형이 다름",
  weak_consensus: "모델 간 합의 부족",
};
const tasks = {
  browse: "항목 탐색",
  read_one: "단일 항목 읽기",
  enter_query: "검색어 입력",
  set_preferences: "설정 선택",
  discover: "서비스 탐색",
  sign_in: "로그인",
  edit: "편집",
  calculate: "계산",
  inspect_metrics: "지표 확인",
  schedule: "일정 관리",
  other: "기타",
};
const retryActions = {
  skip: "생략",
  kept: "기존 판정 유지",
  changed: "유형 변경",
  failed: "응답 실패 · 기존 판정 유지",
};
export const retried = (p) => Object.hasOwn(retryActions, p?.retry_status) && p.retry_status !== "skip";
export const roleLabel = (p) => Object.hasOwn(roles, p?.element_role) ? roles[p.element_role] : "";
const routeLabels = {
  protect: "필수 재검토",
  promote: "재검토 추가",
  keep: "재검토 유지",
  save: "재검토 제외",
  pass: "4B 판정 유지",
};
const observations = {
  article: "본문이 있는 문서", product: "단일 상품 정보", peers: "동등한 항목 여러 개",
  options: "설정 선택지", results: "검색 결과 항목", query: "검색어 입력란", hero: "소개 영역",
  editor: "편집 영역", metrics: "지표", schedule: "일정", credentials: "로그인 입력란",
  calculator: "계산 도구", uncertain: "단서 불충분",
};
function utilityDetails(p) {
  const kind = Object.hasOwn(routeLabels, p.route_kind) ? routeLabels[p.route_kind] : "미확인";
  const risk = Number.isFinite(p.error_risk) ? (100 * p.error_risk).toFixed(1) + "%" : "미확인";
  const gain = Number.isFinite(p.expected_gain)
    ? "<br>예상 정답률 변화 " + (p.expected_gain > 0 ? "+" : "") + (100 * p.expected_gain).toFixed(1) + "%p" : "";
  const cost = Number.isFinite(p.expected_seconds)
    ? " · 예상 시간 " + p.expected_seconds.toFixed(2) + "초" : "";
  const evidence = Object.hasOwn(observations, p.retry_evidence)
    ? "<br>추가 확인 단서 · " + observations[p.retry_evidence] : "";
  return `<p class="review-input"><strong>4B 오답 예측</strong> · ${risk}<br>${kind}${gain}${cost}${evidence}</p>`;
}
const guardLabels = {
  results: "검색 결과의 목록 근거 확인",
  interior: "창 내부의 행동을 반영",
  retain: "본문 단서에 따라 첫 판정 유지",
  inline: "일반 입력란으로 확인",
  abstain: "창 내부 단서 부족으로 첫 판정 유지",
  unchanged: "기존 판정 유지",
};
function focusDetails(p) {
  const verdict = Object.hasOwn(guardLabels, p.guard_action) ? guardLabels[p.guard_action] : "미확인";
  const estimate = (gain, time) => [Number.isFinite(gain) && (gain > 0 ? "+" : "") + (100 * gain).toFixed(2) + "%p",
    Number.isFinite(time) && time.toFixed(2) + "초"].filter(Boolean).join(" · ");
  const chance = Number.isFinite(p.retry_probability) ? (p.retry_probability * 100).toFixed(1) + "%" : "미확인";
  const budget = estimate(p.marginal_gain, p.marginal_seconds);
  const reason = Object.hasOwn(retryReasons, p.question_candidate) ? retryReasons[p.question_candidate] : "";
  const actual = p.question_seconds > 0 ? estimate(p.question_gain, p.question_seconds) : "";
  return `<p class="review-input"><strong>재검토 전 예상</strong> · 추가 질문 확률 ${chance}
    ${budget ? "<br>확률을 반영한 추가분 " + budget + " · 위 예상치에 포함" : ""}</p>
    ${p.reviewed ? '<p class="review-input"><strong>변경 근거 확인</strong> · ' + verdict + '</p>' : ""}
    ${actual ? '<p class="review-input"><strong>8B 응답 후 한 번 더 물을 경우</strong><br>예상 정답률 변화와 시간 ' + actual +
      (reason && p.retry_status === "skip" ? "<br>" + reason + " · 시간 대비 예상 개선 폭이 작아 생략" : "") + "</p>" : ""}`;
}

const probeLabels = {
  missing_results: "결과 목록 누락 가능성",
  ambiguous_results: "목록의 소속이 불분명함",
  search: "검색창", modal: "활성 모달",
  changed_page: "본문 판정 변경", risky_page: "오답 위험이 높은 본문", page: "일반 본문",
};

const stateLabels = { search: "열린 검색창", modal: "차단 창", inline: "일반 입력란", other: "본문" };

function layerDetails(p) {
  const labels = stateLabels;
  const state = p.initial_state ?? p.state_choice;
  if (!Object.hasOwn(labels, state)) return "";
  const scores = Object.entries(labels).map(([k, label]) => {
    const value = p["state_" + k];
    return label + " " + (Number.isFinite(value) ? (value * 100).toFixed(1) + "%" : "—");
  });
  const strip = p.strip_selected ? "채택" : p.strip_box ? "미채택" : "후보 없음";
  return `<p class="review-input"><strong>${p.initial_state ? "초기 활성 상태" : "활성 상태"}</strong> · ${labels[state]} · ${p.state_changed ? "판정 조정" : "유지"}
    <br>${scores.join(" · ")}</p>
    <p class="review-input"><strong>배너 전용 탐지</strong> · ${strip}
    ${Number.isFinite(p.strip_score) ? " · 점수 " + p.strip_score.toFixed(3) : ""}
    ${!p.cache_hit && Number.isFinite(p.strip_ms) ? " · " + p.strip_ms.toFixed(1) + "ms" : ""}
    <br>전용 탐지 결과와 기존 단서를 함께 판단합니다.</p>`;
}

function purposeDetails(p) {
  if (!Number.isFinite(p.route_search) || !Number.isFinite(p.route_modal)) return "";
  const why = p.state_promoted ? "8B 재검토 추가" : p.structure_promoted
    ? "구조 확인 전에는 생략" : p.reviewed ? "기존 재검토 유지" : "재검토 생략";
  const action = Number.isFinite(p.action_score)
    ? '<p class="review-input"><strong>모달 작업</strong> · 설정 점수 ' + p.action_score.toFixed(3)
      + ' · ' + (p.action_applied ? '설정으로 조정' : '기존 작업 유지') + '</p>' : "";
  return '<p class="review-input"><strong>재검토 전 활성 점수</strong> · ' + why +
    '<br>검색창 ' + p.route_search.toFixed(3) + ' · 다른 창 ' + p.route_modal.toFixed(3) + '</p>' + action;
}

export const motionLabels = {
  open: "검색창 열림", stay: "열린 상태 유지", close: "검색창 닫힘",
  banner: "배너 변화", control: "검색창 외 변화", unknown: "미확인",
};

export const candidateLabels = { search: "검색창", modal: "다른 창", banner: "일반 배너", page: "본문" };

export const resultLabels = {
  results: "실제 검색 결과", popular: "인기·추천 검색어", none: "검색 결과 없음",
  empty: "빈 검색창·안내", inactive: "검색 비활성",
};

function resultDetails(p, h) {
  const label = Object.hasOwn(resultLabels, p.result_kind) ? resultLabels[p.result_kind] : "평가 생략";
  const scores = Object.entries(resultLabels)
    .filter(([key]) => key !== "inactive" && Number.isFinite(p.kind_scores?.[key]))
    .sort(([a], [b]) => p.kind_scores[b] - p.kind_scores[a])
    .map(([key, name]) => name + " " + p.kind_scores[key].toFixed(3)).join(" · ");
  const risk = Number.isFinite(p.list_error_score) ? p.list_error_score.toFixed(3) : "평가 생략";
  return `<p class="review-input"><strong>검색창 내용</strong> · ${label}
    ${scores ? "<br>" + scores : ""}
    <br><strong>4B 목록 판정 오류 가능성</strong> · ${risk}
    <br>교정 전 ${h(p.before_list || "—")} → 최종 ${h(p.predicted || p.label || "—")} · ${p.list_changed ? "목록 판정 교정" : "판정 유지"}</p>`;
}

function stableDetails(p, h) {
  const rivalry = Number.isFinite(p.rivalry_score)
    ? "검색창 점수 " + p.rivalry_score.toFixed(3) + (p.rivalry_applied ? " · 반영" : " · 미반영")
    : "평가 생략";
  const protect = Number.isFinite(p.task_keep_score)
    ? "기존 유형 유지 점수 " + p.task_keep_score.toFixed(3) + (p.task_protected ? " · 기존 유형 보호" : " · 보호 미적용")
    : "평가 생략";
  const attempts = Number.isInteger(p.ocr_attempts) ? p.ocr_attempts : 0;
  const ocr = attempts === 0 ? "시도 안 함" : p.ocr_recovered ? "재시도 성공"
    : p.banner_signal === "unavailable" ? "판독 불가" : "판독 완료";
  return `<p class="review-input"><strong>검색창·배너 경합</strong> · ${rivalry}
    <br><strong>대표 유형 보호</strong> · ${protect}
    <br>보호 전 ${h(p.task_before_guard || "—")} → ${p.before_list ? "보호 직후" : "최종"} ${h(p.before_list || p.predicted || p.label || "—")}
    <br><strong>OCR</strong> · ${attempts}회 시도 · ${ocr}</p>`;
}

function vetoDetails(p) {
  if (p.change_status !== "paired") return "";
  const excluded = Array.isArray(p.excluded) ? p.excluded : [];
  const scores = Object.entries(candidateLabels)
    .filter(([key]) => Number.isFinite(p.exclusion_scores?.[key]))
    .map(([key, label]) => label + " " + p.exclusion_scores[key].toFixed(3)
      + (excluded.includes(key) ? " (제외)" : ""));
  const actual = Object.entries(candidateLabels).filter(([k]) => excluded.includes(k)).map(([, v]) => v);
  return `<p class="review-input"><strong>검색 결과 목록 점수</strong> · ${Number.isFinite(p.result_score) ? p.result_score.toFixed(3) : "—"}
    <br><strong>후보별 제외 점수</strong> · ${scores.join(" · ") || "비교 생략"}
    <br>실제 제외 · ${actual.join(", ") || "없음"}
    ${excluded.length === 2 && excluded.includes("banner") && excluded.includes("page")
      ? "<br>검색어 입력, 결과 목록, 일반 모달을 다시 비교했습니다." : ""}</p>`;
}

function contestDetails(p) {
  if (p.change_status !== "paired") return "";
  const labels = candidateLabels;
  const selected = Object.hasOwn(labels, p.gate_candidate) ? labels[p.gate_candidate] : "미확인";
  const scores = Object.entries(labels)
    .filter(([key]) => Number.isFinite(p.candidate_scores?.[key]))
    .sort(([a], [b]) => p.candidate_scores[b] - p.candidate_scores[a])
    .map(([key, label]) => label + " " + p.candidate_scores[key].toFixed(3));
  const field = validBox(p.input_box) && Number.isFinite(p.field_change) && Number.isFinite(p.field_stay)
    ? `내부 변화 ${(p.field_change * 100).toFixed(1)}% · 유지 점수 ${p.field_stay.toFixed(3)}`
    : "비교할 입력란 미확인";
  return `<p class="review-input"><strong>입력란 전후 비교</strong> · ${field}
    <br><strong>상태 후보 점수</strong> · ${scores.join(" · ") || "비교 생략"}
    <br>선택 후보 · ${selected}${p.close_guard ? " · 닫힘 감지로 검색창 제외" : ""}</p>`;
}

function localityDetails(p) {
  if (p.change_status !== "paired") return "";
  const label = (kind) => Object.hasOwn(motionLabels, kind) ? motionLabels[kind] : motionLabels.unknown;
  const ratio = (v) => Number.isFinite(v) ? (v * 100).toFixed(1) + "%" : "—";
  const score = (v) => Number.isFinite(v) ? v.toFixed(3) : "—";
  return `<p class="review-input"><strong>검색 영역 안팎</strong> · ${validBox(p.vicinity_box)
    ? "영역 안 " + ratio(p.vicinity_change) + " · 영역 밖 " + ratio(p.outside_change)
    : "검색 영역 미확인"}
    <br>검색창 유지 점수 · 전체 ${score(p.scene_stay)} · 영역 ${score(p.local_stay)} · 결합 ${score(p.motion_stay)}
    <br>전체 → 결합 · ${label(p.scene_kind)} → ${label(p.motion_kind)}</p>`;
}

function motionDetails(p) {
  if (p.change_status !== "paired") return "";
  const selected = Object.hasOwn(motionLabels, p.motion_kind) ? p.motion_kind : "unknown";
  const scores = Object.entries(motionLabels)
    .filter(([kind]) => kind !== "unknown" && Number.isFinite(p["motion_" + kind]))
    .map(([kind, label]) => label + " " + p["motion_" + kind].toFixed(3));
  return `<p class="review-input"><strong>전후 변화 유형</strong> · ${motionLabels[selected]}
    <br>${scores.join(" · ")}</p>`;
}

function transitionDetails(p, mode) {
  const labels = { ...stateLabels, page: "본문", banner: "일반 배너" };
  const name = (key) => Object.hasOwn(labels, key) ? labels[key] : "미확인";
  const surface = (r) => r?.is_banner ? "banner" : r?.state_choice;
  const before = surface(p.prior_surface);
  const after = surface(p);
  const retained = checksMotion(mode) ? "변경 보류 · 직전 상태 유지" : "직전 상태 유지";
  const gate = Number.isFinite(p.gate_score)
    ? `변경 점수 ${p.gate_score.toFixed(3)} · ${p.gate_override ? "후보 채택" : retained}`
    : "변경 점수 계산 생략";
  const paired = p.change_status === "paired" && Number.isFinite(p.change_ratio) && Number.isFinite(p.open_score);
  const timing = !p.cache_hit && Number.isFinite(p.change_ms) ? " · " + p.change_ms.toFixed(1) + "ms" : "";
  const verdict = p.opened_by_change ? "화면 변화로 열린 검색창 확인"
    : checksMotion(mode) ? (p.gate_override ? "상태 변경 승인" : "직전 상태 유지") : "기존 상태 유지";
  const delta = paired
    ? `변화 영역 ${(p.change_ratio * 100).toFixed(1)}% · ${checksMotion(mode) ? "기존 검색창 열림 점수" : "검색창 열림 점수"} ${p.open_score.toFixed(3)}${timing}
        <br>${verdict}`
    : p.change_status === "mismatch" ? "두 화면의 크기가 달라 비교 생략" : "이전 화면 없이 현재 화면만 사용";
  return `<p class="review-input"><strong>상태 유지 판단</strong> · ${name(before)}에서 ${name(p.gate_candidate)} 후보 확인
    <br>${gate} · 결과 ${name(p.surface_after_gate)}</p>
    <p class="review-input"><strong>조작 전후 비교</strong> · ${delta}
    <br>최종 상태 · ${name(after)}${p.transition_banner_changed ? " · 배너 판정 변경" : ""}</p>`;
}

function jointDetails(p, h) {
  const state = (key) => Object.hasOwn(stateLabels, key) ? stateLabels[key] : "미확인";
  const banner = (value) => value === true ? "있음" : value === false ? "없음" : "미확인";
  const scores = [["검색창", p.joint_search], ["다른 창", p.joint_modal], ["배너", p.joint_banner]]
    .filter(([, value]) => Number.isFinite(value))
    .map(([label, value]) => label + " " + value.toFixed(3)).join(" · ");
  const vote = Number.isFinite(p.vote_score) && p.vote_candidate
    ? `후보 ${h(p.vote_candidate)} · 점수 ${p.vote_score.toFixed(3)}<br>${p.vote_changed ? "유형 변경" : "직전 판정 유지"}`
    : "후보 비교 생략";
  return `<p class="review-input"><strong>활성 상태 재판정</strong> · ${state(p.initial_state)} → ${state(p.state_choice)}
    <br>배너 ${banner(p.initial_banner)} → ${banner(p.is_banner)}
    ${scores ? "<br>" + scores : ""}</p>
    <p class="review-input"><strong>근거 통합</strong> · ${vote}</p>`;
}

function structureDetails(p, h, mode) {
  const trigger = p.structure_reason === "panel" ? "모달 경계" : p.structure_reason === "repeat" ? "반복 항목" : "";
  const timing = !p.cache_hit && Number.isFinite(p.structure_ms)
    ? " · 동시 분석 " + p.structure_ms.toFixed(1) + "ms" : "";
  const panel = validBox(p.panel_box) && Number.isFinite(p.panel_score)
    ? "<br>모달 경계 후보 " + p.panel_score.toFixed(3) + " · 위치 단서로 사용" : "";
  const repeat = Number.isFinite(p.repeat_score) ? "<br>반복 구조 점수 " + p.repeat_score.toFixed(3) : "";
  const verdict = Number.isFinite(p.final_score) && p.final_candidate
    ? `<p class="review-input"><strong>${checksJoint(mode) ? "구조 판정 후보" : "최종 후보"}</strong> · ${h(p.final_candidate)} · 점수 ${p.final_score.toFixed(3)}
        <br>${p.final_changed ? (checksJoint(mode) ? "구조로 유형 변경" : "최종 판정 변경") : "직전 판정 유지"}</p>` : "";
  return `<p class="review-input"><strong>화면 구조</strong>${timing}${panel}${repeat}
    ${trigger ? "<br>" + trigger + " 단서로 8B 재검토 추가" : ""}</p>${verdict}`;
}

function originDetails(p) {
  const percent = (v) => (100 * v).toFixed(1) + "%";
  const action = p.owner_action === "results" ? "결과 탐색으로 변경"
    : p.owner_action === "query" ? "검색어 입력으로 변경" : "유형 유지";
  const owner = Number.isFinite(p.owner_score)
    ? `<p class="review-input"><strong>검색창 소속 확률</strong> · ${percent(p.owner_score)}<br>목록이 열린 검색창 안에 있는지 확인 · ${action}</p>` : "";
  const protect = Number.isFinite(p.protect_score)
    ? `<p class="review-input"><strong>첫 답 보호</strong> · ${p.protect_veto ? (p.final_changed || p.vote_changed || (p.before_transition && p.before_transition !== (p.predicted ?? p.label)) || (p.before_joint && p.before_joint !== p.before_vote) ? "이 단계에서 4B 판정 유지" : "4B 판정 유지") : "변경 허용"}
      <br>두 답 중 하나만 맞을 때 첫 답이 맞을 확률 ${percent(p.protect_score)}</p>` : "";
  const reason = Object.hasOwn(probeLabels, p.probe_bucket) && p.question_seconds > 0
    ? `<p class="review-input"><strong>추가 질문 효과를 추정한 사례</strong> · ${probeLabels[p.probe_bucket]}</p>` : "";
  return owner + protect + reason;
}

function semanticDetails(p) {
  const score = Number.isFinite(p.element_score) ? " · 역할 점수 " + p.element_score : "";
  const reason = Object.hasOwn(retryReasons, p.retry_reason) ? retryReasons[p.retry_reason] : "";
  const action = Object.hasOwn(retryActions, p.retry_status) ? retryActions[p.retry_status] : "미확인";
  const gap = Number.isFinite(p.gap_score) ? "<br>후보 부족 점수 " + p.gap_score : "";
  const task = Object.hasOwn(tasks, p.retry_action) ? "<br>확인한 작업 · " + tasks[p.retry_action] : "";
  const elapsed = (ms) => !p.cache_hit && Number.isFinite(ms)
    ? " · " + (ms > 0 && ms < 1 ? "1ms 미만" : Math.round(ms) + "ms") : "";
  return `<p class="review-input"><strong>요소 역할</strong> · ${roleLabel(p) || "미확인"}${score}${elapsed(p.element_ms)}</p>
    <p class="review-input"><strong>8B 추가 확인</strong> · ${action}${retried(p) ? elapsed(p.retry_ms) : ""}
    ${reason ? "<br>" + reason : ""}${gap}${task}</p>`;
}

function spatialDetails(p) {
  const field = validBox(p.field_box);
  const result = validBox(p.result_box);
  const scope = p.search_state === "active" ? [
    field ? "입력란 위치 확인" : "입력란 위치 미확인",
    result ? "결과 위치 확인" : "결과 위치 미확인",
  ].join(" · ") : "";
  const scores = [
    Number.isFinite(p.field_score) && "입력란 점수 " + p.field_score,
    Number.isFinite(p.relation_score) && "관계 점수 " + p.relation_score,
  ].filter(Boolean).join(" · ");
  return `<p class="review-input"><strong>선택 확대</strong> · ${focusLabel(p.focus_reason)}
    ${scope ? "<br>" + scope : ""}${scores ? "<br>" + scores : ""}</p>`;
}

const choices = {
  first: "4B 선택",
  review: "8B 선택",
  foreground: "전면 작업 선택",
  background: "배경 작업 선택",
  keep: "조정 전 판정 유지",
  agree: "판정 일치",
  skip: "조정 생략",
};

function conflictDetails(p) {
  if (!Object.hasOwn(choices, p.conflict_choice)) return "";
  const score = Number.isFinite(p.conflict_score) ? " · 후보 점수 " + p.conflict_score : "";
  return `<p class="review-input"><strong>판정 조정</strong> · ${choices[p.conflict_choice]}${score}</p>`;
}

function regionDetails(p) {
  const name = regionLabel(p);
  const status = p.region_used ? "채택" : "미채택";
  const score = Number.isFinite(p.region_score) ? " · 탐지 점수 " + p.region_score : "";
  const result = name ? name + " 후보 · " + status + score : "후보 없음";
  const time = !p.cache_hit && Number.isFinite(p.region_ms)
    ? `<br>영역 탐지 ${p.region_ms}ms · 문자·이미지 분석에 포함` : "";
  let position = "";
  if (name && validBox(p.region_box)) {
    const [x, y, w, h] = p.region_box.map((v) => Number((v * 100).toFixed(1)) + "%");
    position = `<br>왼쪽 ${x} · 위 ${y} · 너비 ${w} · 높이 ${h}`;
  }
  return `<p class="review-input"><strong>학습형 영역 탐지</strong> · ${result}${position}${time}</p>`;
}

function pixelDetails(p) {
  const signs = [p.pixel_icon && "돋보기", p.pixel_field && "입력란 윤곽"].filter(Boolean);
  const panel = hasPixelPanel(p)
    ? "글자 없이 열린 창 확인 · " + panelCues[p.pixel_cue]
    : p.region_used && p.region_kind === "search"
      ? "아이콘·입력란 단서 부족 · 학습형 탐지로 보완"
      : "이미지만으로 열린 창 미확인";
  const timing = !p.cache_hit && Number.isFinite(p.pixel_ms)
    ? `<br>이미지 탐지 ${p.pixel_ms}ms · 전체 분석 시간에 포함` : "";
  return `<p class="review-input"><strong>이미지 단서</strong> · ${signs.join(" · ") || "돋보기·입력란 윤곽 미확인"}
    <br>${panel}${timing}</p>`;
}

function surfaceDetails(p) {
  if (p.search_state !== "active") return "";
  const shapes = { bar: "가로 검색창", side: "측면 패널", dialog: "대화상자", expanded: "확장 영역" };
  const hints = {
    items: "여러 항목이 보입니다.",
    terms: "검색어 목록이 보입니다.",
    empty: "표시된 결과 항목을 찾지 못했습니다.",
    unclear: "항목과 검색어를 구분할 단서가 부족합니다.",
  };
  const shape = Object.hasOwn(shapes, p.surface_kind) ? shapes[p.surface_kind] : "";
  const hint = Object.hasOwn(hints, p.task_signal) ? hints[p.task_signal] : "";
  const task = taskLabel(resolvedSearchTask(p));
  return `<p class="review-input">${shape ? "검색창 형태 · " + shape + "<br>" : ""}
    ${hint ? "작업 단서 · " + hint + "<br>" : ""}
    ${task ? `검색 작업 · <strong>${task}</strong>` : ""}</p>`;
}

function searchDetails(p) {
  const state = searchLabel(p.search_state);
  if (!state) return "";
  const hints = {
    drawer: "검색 패널이 보입니다.",
    suggestions: "추천·최근 검색 등 목록 단서가 보입니다.",
    dismiss: "검색창을 닫는 단서가 보입니다.",
    field: "화면 안에 입력란이 보입니다.",
    none: "검색창 상태를 판단할 단서가 부족합니다.",
    unavailable: "글자를 판독하지 못했습니다.",
  };
  // An image-only panel can share the same signal code as an OCR observation.
  const hint = !hasPixelPanel(p) && Object.hasOwn(hints, p.search_signal) ? hints[p.search_signal] : "";
  return `<p class="review-input"><strong>${state}</strong>${hint ? " · " + hint : ""}</p>`;
}

function scanDetails(p) {
  const labels = {
    notice: "안내 문구",
    consent: "동의 요청",
    offer: "제안·홍보 문구",
    none: "배너 문구 없음",
    unavailable: "판독 불가",
  };
  const ms = (n) => n > 0 && n < 1 ? "1ms 미만" : Math.round(n) + "ms";
  const signal = Object.hasOwn(labels, p.banner_signal) ? labels[p.banner_signal] : "";
  const scope = Number.isFinite(p.pixel_ms) ? "문자·이미지 분석" : "전체";
  const total = Number.isFinite(p.scan_ms) ? `${scope} ${ms(p.scan_ms)}` : "";
  const overlap = Number.isFinite(p.scan_overlap_ms)
    ? `그중 4B와 동시 처리 ${ms(p.scan_overlap_ms)}` : "";
  const timing = p.cache_hit ? "" : [total, overlap].filter(Boolean).join(" · ");
  const guard = p.wait_guard
    ? "<p>대기 목표 시간을 넘길 것으로 예상해 이 묶음의 재검토를 앞당겼습니다.</p>"
    : "";
  if (!signal && !timing) return guard;
  return `<p class="review-input"><strong>기기 내 OCR</strong>${signal ? " · " + signal : ""}${timing ? "<br>" + timing : ""}</p>${guard}`;
}

function layerLabel(layer) {
  if (layer === "page") return "본문";
  if (layer === "banner") return "배너";
  if (layer === "modal") return "모달";
  return "";
}

function reviewInput(p) {
  if (!p.reviewed) return "";
  let view;
  if (p.review_view === "interior") view = "배경을 제외한 창 내부만";
  if (p.review_view === "compact") view = "축소한 원본";
  if (p.review_view === "focus") {
    if (p.focus_reason === "detail") view = "축소한 원본과 선택한 영역의 확대 이미지";
    else view = p.region_used && regionLabel(p)
      ? `축소한 원본과 확대한 ${regionLabel(p)} 영역을 합친 이미지`
      : "축소한 원본과 창 후보를 합친 이미지";
  }
  if (p.review_view === "trim") view = "배너를 제외하고 축소한 본문";
  const edge = Number.isInteger(p.review_edge) && p.review_edge > 0
    ? ` · 긴 변 ${p.review_edge}px` : "";
  return view ? `<p class="review-input">8B 입력 · ${view}${edge}</p>` : "";
}

function visualCandidate(layer) {
  if (layer === "banner") return "화면 구조 · 배너 후보";
  if (layer === "panel") return "화면 구조 · 창 후보";
  return "";
}

// A reviewer can disagree with the final answer. Never infer its vote from it.
export function reviewEvidence(p, h, mode) {
  const fused = integratedReview(mode);
  const final = p.predicted ?? p.label;
  const row = (name, label, cue, layer) => {
    const area = fused && layerLabel(layer);
    return `<dt>${name}</dt><dd><strong>${h(label || "확인 불가")}</strong>${area ? " · " + area : ""}${cue ? `<br>${h(cue)}` : ""}</dd>`;
  };
  const flags = [p.disputed && "4B·8B 불일치", p.is_banner && "배너 판정"].filter(Boolean);
  let cue4 = p.cue4;
  if (!fused) {
    if (p.evidence4_failed) cue4 = "근거 확인 실패";
    else if (cue4) cue4 = "별도 관찰 · " + cue4;
  }
  const candidate = fused && visualCandidate(p.visual_layer);
  // The raw routed reason is shared with the older cost-only policy.
  // For a structural addition it would ascribe a review to the wrong trigger.
  const reason = p.structure_reason === "repeat" ? "반복 항목이 보여 소개 화면을 다시 확인합니다."
    : p.structure_reason === "panel" ? "추가로 찾은 창의 경계를 확인합니다." : p.review_reason;
  return `${flags.length ? `<p class="disputed">${flags.join(" · ")}</p>` : ""}
    ${candidate ? `<p class="review-input">${candidate}</p>` : ""}
    ${checksSearch(mode) ? searchDetails(p) : ""}
    ${checksRegion(mode) && p.region_kind ? regionDetails(p) : ""}
    ${checksRefined(mode) && p.box_adjusted === true ? '<p class="review-input">영역 경계 보정 적용</p>' : ""}
    ${checksSpatial(mode) && p.review_view !== "interior" && p.focus_reason ? spatialDetails(p) : ""}
    ${checksPixels(mode) ? pixelDetails(p) : ""}
    ${checksTask(mode) ? surfaceDetails(p) : ""}
    ${scansText(mode) ? scanDetails(p) : ""}
    ${checksRefined(mode) ? conflictDetails(p) : ""}
    ${mode === "utility" || checksFocus(mode) ? utilityDetails(p) : ""}
    ${checksFocus(mode) ? focusDetails(p) : ""}
    ${checksPurpose(mode) ? purposeDetails(p) : ""}
    ${checksState(mode) ? layerDetails(p) : ""}
    ${checksStructure(mode) ? structureDetails(p, h, mode) : ""}
    ${checksJoint(mode) ? jointDetails(p.prior_surface ? { ...p, ...p.prior_surface } : p, h) : ""}
    ${mode === "results" ? resultDetails(p, h) : ""}
    ${checksStable(mode) ? stableDetails(p, h) : ""}
    ${checksVeto(mode) ? vetoDetails(p) : ""}
    ${checksContest(mode) ? contestDetails(p) : ""}
    ${checksLocality(mode) ? localityDetails(p) : ""}
    ${checksMotion(mode) ? motionDetails(p) : ""}
    ${checksTransition(mode) ? transitionDetails(p, mode) : ""}
    ${checksOrigin(mode) ? originDetails(p) : ""}
    ${checksSemantic(mode) ? semanticDetails(p) : ""}
    <dl class="review-evidence">
    ${row("4B", p.first, cue4, p.layer4)}
    ${p.reviewed ? row("8B", p.review_error ? "재검토 실패" : p.reviewer, p.review_error || p.cue8, p.layer8) : ""}
    ${p.modal_active ? row(p.retry_status === "changed" ? "추가 확인 전 모달" : "모달", p.foreground) + row("배경", p.background) : ""}
    ${checksRefined(mode) && p.pre_conflict ? row("조정 전", p.pre_conflict) : ""}
    ${checksFocus(mode) && p.pre_guard ? row("확인 전", p.pre_guard) : ""}
    ${p.action_applied ? row("작업 조정 전", p.before_action) : ""}
    ${checksState(mode) && p.state_before_label ? row("상태 판단 전", p.state_before_label) : ""}
    ${checksOrigin(mode) && Number.isFinite(p.owner_score) ? row("소속 확인 전", p.before_owner) : ""}
    ${checksOrigin(mode) && Number.isFinite(p.protect_score) ? row("변경 후보", p.before_protect) : ""}
    ${checksSemantic(mode) && p.pre_retry ? row(checksFocus(mode) ? "확인 후" : "조정 후", p.pre_retry) : ""}
    ${checksSemantic(mode) && retried(p) ? row("추가 응답", p.retry_status === "failed" ? "확인 실패" : p.retry_label) : ""}
    ${checksStructure(mode) && p.prior_verdict ? row(checksJoint(mode) ? "구조 판정 전" : "최종 판정 전", p.prior_verdict) : ""}
    ${checksJoint(mode) && p.before_joint ? row("재판정 전", p.before_joint) : ""}
    ${checksJoint(mode) && p.before_vote ? row("근거 통합 전", p.before_vote) : ""}
    ${checksTransition(mode) && p.before_transition ? row("유지 판단 전", p.before_transition) : ""}
    ${row("최종", final, p.decision)}
  </dl>
  ${fused && p.reviewed && (reason || p.high_review)
    ? `<p><strong>${p.high_review ? "추가 재검토" : "재검토 사유"}</strong>${reason ? " · " + h(reason) : ""}</p>`
    : ""}
  ${fused ? reviewInput(p) : ""}
  ${p.modal_active && !validBox(p.panel_box) && !validBox(p.interior_box) && !p.modal_box && !(p.region_used && validBox(p.region_box))
    ? '<p class="layer-warning">모달의 위치를 찾지 못했습니다. 하단 배너처럼 본문을 계속 쓸 수 있는 화면인지 원본을 확인하세요.</p>' : ""}`;
}
