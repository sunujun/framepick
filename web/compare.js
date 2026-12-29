import { closeChoice, enhanceChoices, syncChoice } from "./choices.js";
import {
  resultLabels, checksStable, candidateLabels, checksVeto, checksContest, checksLocality, checksMotion, checksTransition, motionLabels, checksJoint, checksStructure, checksPurpose, checksState as stateMode, checksOrigin as originMode, checksFocus, checksPixels, checksRefined, checksSemantic, checksRegion, checksSearch, checksSpatial, checksTask, focusLabel, hasPixelPanel, integratedReview,
  regionLabel, resolvedSearchTask, retried, reviewEvidence, roleLabel, scansText, searchLabel, taskLabel, validBox,
} from "./review-evidence.js";

const $ = (selector) => document.querySelector(selector);
const h = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[char],
  );
const icon = (name) =>
  `<svg class="ic" aria-hidden="true"><use href="/line.svg#${name}"></use></svg>`;
const endpoint = "/api/comparisons";
const isNumber = Number.isFinite;
const percent = (n) => (isNumber(n) ? `${Number(n.toFixed(1))}%` : "—");
const score = (n, threshold) => {
  if (!isNumber(n)) return "확인 불가";
  // Distinguish near-certain scores from a stricter class-specific cutoff.
  const digits = n >= 0.9999 || threshold >= 0.9999 ? 6 : 3;
  const rounded = (value) => Number((100 * value).toFixed(digits));
  const value = rounded(n);
  if (value === 100 && n < 1) return "99.999999% 초과";
  return n < threshold && value >= rounded(threshold)
    ? `${score(threshold)} 미만`
    : `${value}%`;
};
const time = (ms) =>
  !isNumber(ms)
    ? "—"
    : ms < 1000
      ? `${Math.round(ms)}ms`
      : `${(ms / 1000).toFixed(2)}초`;
const memory = (n) => (isNumber(n) ? `${(n / 1024).toFixed(2)} GiB` : "—");
const date = (when) => {
  const d = new Date(when);
  return Number.isNaN(d.getTime())
    ? ""
    : d.toLocaleString("ko-KR", {
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      });
};
const status = {
  running: "실행 중",
  complete: "완료",
  failed: "실패",
  pending: "대기",
  queued: "대기",
  loading: "준비 중",
};
const elements = {
  picker: $("#run"),
  category: $("#category"),
  model: $("#focus-model"),
  search: $(".search input"),
  screen: $("#screen"),
  info: $("#info"),
  operation: $("#operation"),
  filters: Array.from(document.querySelectorAll("[data-filter]")),
};
let run,
  requestedRun,
  request,
  timer,
  visible = [],
  selected,
  view = "all";
let trackingChecks = 0;
const timingInvalid = () => run?.params?.timing_valid === false;
const waitForTracking = () =>
  run?.status === "complete" &&
  !run.mlflow &&
  (!run.error || timingInvalid()) &&
  trackingChecks < 4;
const anotherRunning = () => !!run?.active_id && run.active_id !== run.id;
const shouldPoll = () =>
  run?.status === "running" || waitForTracking() || anotherRunning();
const sampleName = (s) => s.host || "화면 " + s.id;
const routingNames = {
  cascade: "동시 로드",
  consensus: "불일치 반영",
  lazy: "필요할 때 로드",
  queued: "모아서 재검토",
  windowed: "짧게 모아 재검토",
  mapped: "빠른 교체",
  compact: "4B 입력 축소",
  calibrated: "유형별 재검토",
  evidence: "근거 비교",
  fused: "통합 판정",
  banner: "배너 판정",
  search: "검색창 판정",
  surface: "검색창·작업 분리",
  pixel: "아이콘·입력 영역 탐지",
  detector: "학습형 영역 탐지",
  spatial: "영역 관계·선택 확대",
  refined: "영역 보정·판정 조정",
  semantic: "UI 의미·추가 확인",
  utility: "오류 예측·비용 고려",
  focus: "창 내부·변경 근거",
  results: "검색 결과 구분·목록 교정",
  stable: "검색·배너 경합과 유형 보호",
  veto: "후보별 제외·검색 결과 구분",
  contest: "다중 후보·입력란 변화",
  locality: "검색 영역·화면 변화",
  motion: "변화 기반 판정 유지",
  transition: "판정 유지·화면 변화",
  joint: "상태 재판정·근거 통합",
  structure: "모달 경계·반복 구조",
  purpose: "활성 점수·모달 작업",
  layers: "활성 상태·배너 탐지",
  origin: "요소 소속·첫 답 보호",
};
const isPriced = (m) => m.id === "utility" || checksFocus(m.id);
const isRoute = (m) => Object.hasOwn(routingNames, m.id);
const mappedModes = ["mapped", "compact", "calibrated", "evidence", "fused", "banner", "search", "surface", "pixel", "detector", "spatial", "refined", "semantic", "utility", "focus", "origin", "layers", "purpose", "structure", "joint", "transition", "motion", "locality", "contest", "veto", "stable", "results"];
const searchFilters = { openSearch: "active", inlineSearch: "inline", unknownSearch: "unknown" };
const taskFilters = { searchQuery: "query", searchResults: "results", searchUnresolved: "unknown" };
const pixelFilters = {
  pixelPanel: hasPixelPanel,
  pixelIcon: (p) => p?.pixel_icon === true,
  pixelField: (p) => p?.pixel_field === true,
};
const regionFilters = {
  regionSearch: (p) => p?.region_kind === "search",
  regionBanner: (p) => p?.region_kind === "banner",
  regionUsed: (p) => !!regionLabel(p) && p.region_used === true,
  regionIgnored: (p) => !!regionLabel(p) && p.region_used === false,
};
const spatialFilters = {
  fieldBox: (p) => validBox(p?.field_box),
  resultBox: (p) => validBox(p?.result_box),
  detail: (p) => p?.focus_reason === "detail" && p.review_view !== "interior",
  context: (p) => p?.focus_reason === "context" && p.review_view !== "interior",
  skip: (p) => p?.focus_reason === "skip",
};
const refinedFilters = {
  boxAdjusted: (p) => p?.box_adjusted === true,
  conflictChanged: (p) => !!p?.pre_conflict && !!(p.pre_guard ?? p.pre_retry ?? p.label) &&
    p.pre_conflict !== (p.pre_guard ?? p.pre_retry ?? p.label),
};
const focusFilters = {
  interior: (p) => p?.review_view === "interior",
  guardChanged: (p) => !!p?.pre_guard && !!p.pre_retry && p.pre_guard !== p.pre_retry,
  pricedSkip: (p) => !!p?.question_candidate && p.question_candidate !== "none" && p.retry_reason === "none",
};
const checksState = (m) => stateMode(m.id);
const checksOrigin = (m) => originMode(m.id);
const resultFilters = {
  ...Object.fromEntries(Object.keys(resultLabels).map((key) => ["result_" + key, (p) => p?.result_kind === key])),
  listChanged: (p) => p?.list_changed === true,
  listFixed: (p, truth) => p?.list_changed === true && p.before_list !== truth && p.label === truth,
  listLost: (p, truth) => p?.list_changed === true && p.before_list === truth && p.label !== truth,
};
const stableFilters = {
  rivalry: (p) => Number.isFinite(p?.rivalry_score),
  rivalryApplied: (p) => p?.rivalry_applied === true,
  taskProtected: (p) => p?.task_protected === true,
  ocrRetry: (p) => p?.ocr_attempts === 2,
  ocrRecovered: (p) => p?.ocr_recovered === true,
  ocrMissing: (p) => p?.banner_signal === "unavailable",
};
const vetoFilters = {
  anyExcluded: (p) => Array.isArray(p?.excluded) && p.excluded.length > 0,
  ...Object.fromEntries(Object.keys(candidateLabels).map((key) => [
    "exclude_" + key, (p) => Array.isArray(p?.excluded) && p.excluded.includes(key),
  ])),
};
const contestFilters = {
  inputCompared: (p) => validBox(p?.input_box),
  closeGuard: (p) => p?.close_guard === true,
  ranked: (p) => p?.candidate_scores != null,
};
const localityFilters = {
  vicinity: (p) => validBox(p?.vicinity_box),
  sceneRevised: (p) => p?.change_status === "paired" && p.scene_kind !== p.motion_kind,
};
const motionFilters = {
  motionDeferred: (p) => Number.isFinite(p?.gate_score) && p.gate_override === false,
  motionOpen: (p) => p?.motion_kind === "open",
  motionStay: (p) => p?.motion_kind === "stay",
  motionClose: (p) => p?.motion_kind === "close",
  motionBanner: (p) => p?.motion_kind === "banner",
  motionControl: (p) => p?.motion_kind === "control",
};
const transitionFilters = {
  gateScored: (p) => Number.isFinite(p?.gate_score),
  gateOverride: (p) => p?.gate_override === true,
  pairedFrames: (p) => p?.change_status === "paired",
  openedByChange: (p) => p?.opened_by_change === true,
  transitionBanner: (p) => p?.transition_banner_changed === true,
  transitionState: (p) => p?.transition_state_changed === true,
};
const jointFilters = {
  jointStateChanged: (p) => p?.joint_state_changed === true,
  relationChanged: (p) => p?.relation_changed === true,
  voteScored: (p) => Number.isFinite(p?.vote_score),
  voteChanged: (p) => p?.vote_changed === true,
};
const structureFilters = {
  structurePromoted: (p) => p?.structure_promoted === true,
  panelRecovered: (p) => validBox(p?.panel_box),
  finalChanged: (p) => p?.final_changed === true,
};
const purposeFilters = {
  statePromoted: (p) => p?.state_promoted === true,
  actionScored: (p) => Number.isFinite(p?.action_score),
  actionChanged: (p) => p?.action_applied === true,
};
const stateFilters = {
  stateChanged: (p) => p?.state_changed === true,
  stripSelected: (p) => p?.strip_selected === true,
  stripAdded: (p) => p?.state_before_banner === false && p?.is_banner === true,
  searchReleased: (p) => p?.state_before_search === "active" && p.search_state !== "active",
};
const originFilters = {
  ownerScored: (p) => Number.isFinite(p?.owner_score),
  ownerChanged: (p) => p?.owner_action === "results" || p?.owner_action === "query",
  protectCandidate: (p) => Number.isFinite(p?.protect_score),
  protectVeto: (p) => p?.protect_veto === true,
};
const semanticFilters = {
  retry: retried,
  retryChanged: (p) => p?.retry_status === "changed",
};
const hasCalibration = (m) => m.id === "calibrated" || m.id === "evidence";
const showsEvidence = (m) => m.id === "evidence" || integratedReview(m.id);
const canReviewHigh = (m) => hasCalibration(m) || integratedReview(m.id);
const shortBatch = (m) => m.id === "windowed" || mappedModes.includes(m.id);
const batchesReviews = (m) => m.id === "queued" || shortBatch(m);
const usesMapping = (m) =>
  mappedModes.includes(m.id) || m.params?.load_mode === "mmap";
const comparesMapping = () => run.models.some(usesMapping);
const switchesModels = (m) => m.id === "lazy" || batchesReviews(m);
const optionName = (m) =>
  m.id === "cascade" ? m.name + " (동시 로드)" : m.name;
const modelName = (m) =>
  isRoute(m)
    ? `Qwen 4B → 8B <span class="route-kind">${routingNames[m.id]}</span>`
    : h(m.name);

function safeURL(url, tracking = false) {
  if (!url) return "";
  try {
    const parsed = new URL(url, location.origin);
    if (parsed.username || parsed.password) return "";
    if (tracking) {
      return ["127.0.0.1", "localhost"].includes(parsed.hostname) &&
        ["http:", "https:"].includes(parsed.protocol)
        ? parsed.href
        : "";
    }
    return parsed.origin === location.origin &&
      parsed.pathname.startsWith(endpoint + "/")
      ? parsed.href
      : "";
  } catch {
    return "";
  }
}

function link(selector, href) {
  const a = $(selector);
  if (href) a.href = href;
  else a.removeAttribute("href");
  a.hidden = !href;
}

function warning(message = "") {
  $("#warning").hidden = !message;
  $("#warning").textContent = message;
}

function notice(message = "") {
  $("#notice").hidden = !message;
  $("#notice").textContent = message;
}

async function read(path, signal) {
  const response = await fetch(path, { signal, cache: "no-store" });
  if (!response.ok)
    throw new Error(
      response.status === 404
        ? "실험 기록을 찾을 수 없습니다."
        : "실험 기록을 읽지 못했습니다.",
    );
  return response.json();
}

// Keep a completed report in place while checking for new runs. The polling
// path only changes rows for which a new model response has arrived.
async function load(id, poll = false) {
  clearTimeout(timer);
  request?.abort();
  const current = (request = new AbortController());
  const timeout = setTimeout(() => current.abort(), 15000);
  if (!poll) $("#refresh").setAttribute("aria-busy", "true");
  try {
    if (poll && anotherRunning() && !waitForTracking() && id === run.id) {
      // Keep search, filters, the open image and its scroll position intact.
      const { active_id } = await read(endpoint + "/active", current.signal);
      if (current !== request) return;
      run.active_id = active_id;
      showOperations();
      reportWarning();
      return;
    }
    if (!poll) {
      // Preserve the intended experiment across a failed list or detail request.
      requestedRun = id;
      if (!run || id !== run.id) {
        resetReport();
        warning();
        notice("실험 결과를 확인하고 있습니다.");
      }
      const { runs } = await read(endpoint, current.signal);
      if (current !== request) return;
      if (!runs.length) {
        requestedRun = undefined;
        resetReport();
        $("#picker").hidden = true;
        warning();
        notice(
          "아직 비교한 실험이 없습니다. ‘새 비교’에서 라이브러리의 보드를 선택하세요.",
        );
        return;
      }
      if (!id) id = runs[0].id;
      closeChoice();
      elements.picker.replaceChildren(
        ...runs.map(
          (r) => new Option(`${r.title || r.id} · ${date(r.created)}`, r.id),
        ),
      );
      $("#picker").hidden = false;
      if (!runs.some((r) => r.id === id)) {
        requestedRun = undefined;
        resetReport();
        elements.picker.prepend(new Option("다른 실험 선택", ""));
        elements.picker.value = "";
        syncChoice(elements.picker);
        warning("이 실험은 현재 목록에 없습니다. 다른 기록을 선택하세요.");
        return;
      }
      requestedRun = id;
      elements.picker.value = id;
      syncChoice(elements.picker);
    }
    const data = await read(
      endpoint + "/" + encodeURIComponent(id),
      current.signal,
    );
    if (current !== request) return;
    if (
      data.id !== id ||
      !Array.isArray(data.models) ||
      !Array.isArray(data.samples)
    ) {
      throw new Error("실험 기록의 형식을 확인하세요.");
    }
    paint(data);
    if (!poll) history.replaceState(null, "", "?run=" + encodeURIComponent(id));
  } catch (err) {
    if (current !== request) return;
    const message =
      err instanceof TypeError || current.signal.aborted
        ? "로컬 서버에 연결할 수 없습니다."
        : err.message;
    notice();
    warning(
      message +
        (shouldPoll()
          ? " 마지막 결과를 표시합니다. 자동으로 다시 시도합니다."
          : " 새로고침을 눌러 다시 시도하세요."),
    );
  } finally {
    clearTimeout(timeout);
    if (current === request) {
      $("#refresh").removeAttribute("aria-busy");
      if (shouldPoll() && !document.hidden) {
        if (waitForTracking()) trackingChecks++;
        timer = setTimeout(() => load(run.id, true), 4500);
      }
    }
  }
}

function resetReport() {
  run = selected = undefined;
  trackingChecks = 0;
  $("#report").hidden = $("#review").hidden = true;
  $("#state").textContent = $("#scope").textContent = "";
  $("#repeat").hidden = $("#stop").hidden = $("#active").hidden = true;
  $("#board").disabled = false;
  link("#csv", "");
  link("#mlflow", "");
  notice();
}

function reportWarning() {
  warning(
    run.error ||
      (run.status === "failed"
        ? "실험이 중단되어 완료된 결과만 표시합니다."
        : timingInvalid()
          ? "잠자기 또는 시스템 시간 변경이 감지됐습니다. 속도 비교는 다시 실행하세요."
          : ""),
  );
}

function paint(next) {
  const changed = run?.id !== next.id;
  run = next;
  const running = run.status === "running";
  const total = run.models.length * run.count;
  const progress = run.models.reduce((n, m) => n + m.done, 0);
  const state = $("#state");
  const stateText =
    (status[run.status] || "기록됨") +
    (running ? ` · ${progress}/${total}` : "");
  state.dataset.status = run.status;
  if (state.textContent !== stateText) state.textContent = stateText;
  const scope = `화면 ${run.count}장 · ${run.models.some(isRoute) ? "비교 방식" : "모델"} ${run.models.length}개`;
  $("#scope").textContent = [
    scope === run.title ? "" : scope,
    run.params?.machine,
  ]
    .filter(Boolean)
    .join(" · ");
  $("#scope").title = run.protocol || "";
  $("#report").hidden = $("#review").hidden = false;
  notice();
  reportWarning();
  link("#mlflow", safeURL(run.mlflow, true));
  link("#csv", safeURL(run.csv));
  showOperations();
  renderMetrics();
  renderRouting();
  if (changed) {
    const labels = [...new Set(run.samples.map((s) => s.label))].sort((a, b) =>
      a.localeCompare(b, "ko"),
    );
    elements.category.replaceChildren(
      new Option("실제 유형", ""),
      ...labels.map((label) => new Option(label, label)),
    );
    elements.search.value = "";
    view = "all";
    elements.model.replaceChildren(
      new Option("모든 모델", ""),
      ...run.models.map((m) => new Option(optionName(m), m.id)),
    );
    syncChoice(elements.model);
    syncChoice(elements.category);
    createRows();
  }
  updateSamples();
  if (elements.screen.open) openScreen(selected);
  if (elements.info.open && elements.info.dataset.page !== "help")
    openInfo(elements.info.dataset.page);
}

function queueSummary(m) {
  const wait = (label, value) =>
    isNumber(value) ? `<span>${label} <b>${time(value)}</b></span>` : "";
  return `<div class="queue-wait">
      <span>재검토 평균 대기 <b>${time(m.wait_mean_ms)}</b></span>
      ${wait("P90", m.wait_p90_ms)}
      ${wait("최대", m.wait_max_ms)}
    </div>
    ${
      isNumber(m.reviewed_elapsed_mean_ms)
        ? `<div class="queue-elapsed"><span>재검토 평균 소요 <b>${time(m.reviewed_elapsed_mean_ms)}</b></span><span>처리 + 대기</span></div>`
        : ""
    }`;
}

function switchingTotals(m) {
  if (!shortBatch(m) || !comparesMapping()) return "";
  const stages = [
    ["4B 재시작", m.load4_total_ms],
    ["8B 시작", m.load8_total_ms],
    ["종료", m.unload_total_ms],
  ];
  if (!stages.some(([, value]) => isNumber(value))) return "";
  return `<div class="switch-stages">${stages
    .map(([label, value]) => `<span>${label} <b>${time(value)}</b></span>`)
    .join("")}</div>`;
}

function routingSummary(m) {
  const assisted = m.id === "consensus";
  const prefix = m.id === "cascade" ? "" : m.id + "-";
  const count = m.done
    ? `${m.reviewed} / ${m.done}장`
    : run.status === "failed"
      ? "미실행"
      : "대기";
  let rule = `4B 선택 점수 ${score(m.threshold)} 미만 또는 확인 불가`;
  if (assisted) rule = "화면 분류기·SigLIP의 판단에 따라 기준 조정";
  if (m.id === "calibrated") rule = `${score(m.threshold)} 이상도 유형에 따라 재검토`;
  if (m.id === "evidence") rule = "유형별 점수와 모달 단서로 선별";
  if (m.id === "fused") rule = `첫 판정에서 유형과 단서 확인 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "banner") rule = `기기 내 OCR과 화면 형태 확인 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "search") rule = `열린 검색창과 일반 입력란 구분 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "surface") rule = `검색창 형태와 검색 작업 구분 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "pixel") rule = `글자와 별개로 이미지 단서 확인 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "detector") rule = `검색창·배너 위치 예측 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "spatial") rule = `영역 간 위치를 보고 확대 여부 선택 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "refined") rule = `영역 경계 보정과 후보 비교 · 기본 기준 ${score(m.threshold)}`;
  if (m.id === "results") rule = "실제 결과와 추천 검색어를 구분하고 4B 목록 판정 오류 가능성을 확인";
  if (m.id === "stable") rule = "검색창과 배너가 경합할 때 두 후보를 비교하고 기존 대표 유형을 유지할지 판단";
  if (m.id === "veto") rule = "검색 결과 목록과 다른 창을 구분하고 후보별 제외 근거를 확인";
  if (m.id === "contest") rule = "조작 전후의 입력란과 네 가지 상태 후보를 비교해 변경 여부를 판단";
  if (m.id === "locality") rule = "검색 영역 안팎의 변화와 전체 화면 단서를 결합해 검색창 유지 여부를 판단";
  if (m.id === "motion") rule = "검색창과 배너의 변화 유형을 구분해 기존 상태를 유지할지 결정";
  if (m.id === "transition") rule = "상태 후보가 다를 때 변경 여부를 판단하고 조작 전후의 화면으로 검색창 열림을 확인";
  if (m.id === "joint") rule = "검색창과 배너를 함께 확인하고 활성 영역에 맞춰 4B·8B의 근거를 비교";
  if (m.id === "structure") rule = "모달 경계와 반복 항목으로 재검토 대상을 추가하고 8B 단서로 최종 판정";
  if (m.id === "purpose") rule = "활성 점수로 재검토 대상을 추가하고 창 안의 설정 작업을 확인";
  if (m.id === "layers") rule = "활성 상태 분류와 전용 배너 객체 탐지 · 오탐 후보 재학습";
  if (m.id === "origin") rule = "검색 결과의 소속 확인 · 첫 답을 변경할 위험과 추가 질문 효과 추정";
  if (m.id === "focus") rule = "창 내부 분석과 판정 변경 근거 확인 · 추가 질문의 예상 효과 반영";
  if (m.id === "utility") rule = "4B 오답 가능성과 재검토 시간으로 선별";
  if (m.id === "semantic") rule = `화면 요소의 역할 확인과 후보 보완 · 기본 기준 ${score(m.threshold)}`;
  const metric = (key) => (m.done && isNumber(m[key]) ? m[key] + "건" : "—");
  // The preliminary zoom choice can be superseded by the isolated input.
  // Share the filters so a count always opens exactly the screens it describes.
  const viewCount = (kind) => {
    if (!checksFocus(m.id) || !m.done) return metric(kind + "_count");
    return run.samples.filter((s) => spatialFilters[kind](s.predictions?.[m.id])).length + "건";
  };
  const countTasks = (kind) => {
    if (!checksSemantic(m.id) || !m.done) return m["search_" + kind + "_count"];
    return run.samples.filter((s) => {
      const p = s.predictions?.[m.id];
      return p?.search_state === "active" && resolvedSearchTask(p) === kind;
    }).length;
  };
  const queries = countTasks("query"), results = countTasks("results");
  const unresolved = m.search_active_count - queries - results;
  const ratio = (value, total) =>
    isNumber(value) && total > 0
      ? `${percent(value)} <span>(${h(m.routed_errors)}/${h(total)})</span>`
      : "—";
  return `<section class="route-summary" data-route="${m.id}" aria-label="${h(m.name)} 재검토 요약">
    <div>
      <strong>${routingNames[m.id]} · 8B 재검토 <span id="${prefix}review-count">${h(count)}</span></strong>
      <span id="${prefix}review-rule">${rule}</span>
    </div>
    <div>
      <span>판정 변경 <b id="${prefix}changed-count">${metric("changed")}</b></span>
      <span>오답 → 정답 <b id="${prefix}fixed-count">${metric("fixed")}</b></span>
      <span>정답 → 오답 <b id="${prefix}regressed-count">${metric("regressed")}</b></span>
      ${m.review_failed ? `<span id="${prefix}review-failures" class="miss">재검토 실패 ${metric("review_failed")}</span>` : ""}
    </div>
    ${
      isNumber(m.routed_errors)
        ? `<div class="route-rates">
      <span title="재검토한 화면 중 4B가 틀렸던 비율">오답 탐지 정밀도 <b>${ratio(m.error_precision, m.reviewed)}</b></span>
      <span title="4B가 틀린 화면 중 8B가 다시 확인한 비율">오답 탐지 재현율 <b>${ratio(m.error_recall, m.first_errors)}</b></span>
    </div>`
        : ""
    }
    ${
      switchesModels(m)
        ? `<div class="switch-cost">
      <span>모델 교체 합계 <b>${time(m.switch_total_ms)}</b></span>
      <span>4B 재시작 <b>${isNumber(m.reload4_count) ? m.reload4_count + "회" : "—"}</b></span>
      <span>8B 시작 <b>${isNumber(m.load8_count) ? m.load8_count + "회" : "—"}</b></span>
    </div>`
        : ""
    }
    ${switchingTotals(m)}
    ${batchesReviews(m) ? queueSummary(m) : ""}
    ${
      canReviewHigh(m)
        ? `<div class="high-reviews">
      <span>추가 재검토 <b>${metric("high_reviewed")}</b></span>
      <span>4B 오답 <b>${metric("high_errors")}</b></span>
      <span>${showsEvidence(m) ? "바로잡은 답" : "8B가 바로잡은 답"} <b>${metric("high_fixed")}</b></span>
      <span>새 오답 <b>${metric("high_regressed")}</b></span>
    </div>`
        : ""
    }
    ${
      showsEvidence(m) && isNumber(m.disputed)
        ? `<div class="evidence-counts">
      <span>4B·8B 불일치 <b>${metric("disputed")}</b></span>
      <span>4B 유지 <b>${metric("disputed_kept")}</b></span>
      <span>8B 정답 <b>${metric("disputed_8b_correct")}</b></span>
      <span>최종 정답 <b>${metric("disputed_correct")}</b></span>
    </div>
    <div class="evidence-counts">
      <span>예측한 활성 모달 <b>${metric("modal_confirmed")}</b></span>
      <span>그중 유형 정답 <b>${metric("modal_correct")}</b></span>
      ${isNumber(m.banner_count) ? `<span>배너 <b>${metric("banner_count")}</b></span>` : ""}
      ${m.evidence4_errors ? `<span class="miss">4B 근거 확인 실패 ${metric("evidence4_errors")}</span>` : ""}
    </div>`
        : ""
    }
    ${checksSearch(m.id) ? `<div class="evidence-counts">
      ${Object.values(searchFilters).map((state) =>
        `<span>${searchLabel(state)} <b>${metric("search_" + state + "_count")}</b></span>`
      ).join("")}
    </div>` : ""}
    ${checksTask(m.id) ? `<div class="evidence-counts">
      <span>검색어 입력 <b>${isNumber(queries) && m.done ? queries + "건" : "—"}</b></span>
      <span>결과 탐색 <b>${isNumber(results) && m.done ? results + "건" : "—"}</b></span>
      ${m.done && unresolved > 0 ? `<span>작업 미확인 <b>${unresolved}건</b></span>` : ""}
    </div>` : ""}
    ${checksPixels(m.id) ? `<div class="evidence-counts">
      <span>이미지로 확인한 열린 창 <b>${metric("pixel_active_count")}</b></span>
      <span>돋보기 <b>${metric("pixel_icon_count")}</b></span>
      <span>입력란 윤곽 <b>${metric("pixel_field_count")}</b></span>
      <span>이미지 탐지 합계 <b>${time(m.pixel_total_ms)}</b></span>
    </div>` : ""}
    ${checksRegion(m.id) ? `<div class="evidence-counts">
      <span>검색창 후보 <b>${metric("region_search_count")}</b></span>
      <span>배너 후보 <b>${metric("region_banner_count")}</b></span>
      <span>후보 채택 <b>${metric("region_used_count")}</b></span>
      <span>영역 탐지 합계 <b>${time(m.region_total_ms)}</b></span>
    </div>` : ""}
    ${checksSpatial(m.id) ? `<div class="evidence-counts">
      <span>입력란 위치 <b>${metric("field_count")}</b></span>
      <span>결과 위치 <b>${metric("result_count")}</b></span>
      <span>확대 재검토 <b>${viewCount("detail")}</b></span>
      <span>원본 축소 <b>${viewCount("context")}</b></span>
    </div>` : ""}
    ${checksRefined(m.id) ? `<div class="evidence-counts">
      <span>경계 보정 <b>${metric("adjusted_count")}</b></span>
      <span>후보 비교 <b>${metric("conflict_count")}</b></span>
      <span>유형 조정 <b>${metric("conflict_changed")}</b></span>
      <span title="조정 전 오답이 정답이 된 화면">조정으로 바로잡은 답 <b>${metric("conflict_fixed")}</b></span>
      <span title="조정 전 정답이 오답이 된 화면">조정으로 생긴 오답 <b>${metric("conflict_lost")}</b></span>
    </div>` : ""}
    ${m.id === "results" ? `<div class="evidence-counts">
      ${Object.entries(resultLabels).map(([key, label]) =>
        `<span>${label} <b>${metric("result_" + key + "_count")}</b></span>`).join("")}
      <span>목록 판정 교정 <b>${metric("list_changed_count")}</b></span>
      <span>교정으로 오답 수정 <b>${metric("list_fixed_count")}</b></span>
      <span>교정으로 정답 손실 <b>${metric("list_lost_count")}</b></span></div>` : ""}
    ${checksStable(m.id) ? `<div class="evidence-counts">
      <span>검색창·배너 경합 <b>${metric("rivalry_count")}</b></span>
      <span>경합 판정 반영 <b>${metric("rivalry_applied_count")}</b></span>
      <span>기존 유형 보호 <b>${metric("task_protected_count")}</b></span>
      <span>OCR 재시도 <b>${metric("ocr_retry_count")}</b></span>
      <span>재시도 성공 <b>${metric("ocr_recovered_count")}</b></span>
      <span>OCR 판독 불가 <b>${metric("ocr_missing_count")}</b></span></div>` : ""}
    ${checksVeto(m.id) ? `<div class="evidence-counts">
      <span>검색 결과 목록 평균 점수 <b>${m.done && isNumber(m.result_score_mean) ? m.result_score_mean.toFixed(3) : "—"}</b></span>
      <span>후보를 제외한 화면 <b>${metric("exclusion_count")}</b></span>
      ${Object.entries(candidateLabels).map(([key, label]) =>
        `<span>${label} 제외 <b>${metric("excluded_" + key + "_count")}</b></span>`).join("")}</div>` : ""}
    ${checksContest(m.id) ? `<div class="evidence-counts">
      <span>입력란 전후 비교 <b>${metric("input_count")}</b></span>
      <span>상태 후보 비교 <b>${metric("ranked_count")}</b></span>
      <span>닫힘 감지로 검색창 제외 <b>${metric("close_guard_count")}</b></span></div>` : ""}
    ${checksLocality(m.id) ? `<div class="evidence-counts">
      <span>검색 영역 확인 <b>${metric("vicinity_count")}</b></span>
      <span>결합 후 변화 유형 변경 <b>${metric("scene_revisions")}</b></span></div>` : ""}
    ${checksMotion(m.id) ? `<div class="evidence-counts">
      <span>변경 보류 <b>${metric("motion_deferred")}</b></span>
      ${Object.entries(motionLabels).map(([kind, label]) =>
        `<span>${label} <b>${metric("motion_" + kind + "_count")}</b></span>`).join("")}
    </div>` : ""}
    ${checksTransition(m.id) ? `<div class="evidence-counts">
      <span>상태 유지 판단 <b>${metric("gate_scored")}</b></span>
      <span>다른 상태 채택 <b>${metric("gate_overrides")}</b></span>
      <span>조작 전후 비교 <b>${metric("paired_frames")}</b></span>
      <span>화면 변화로 검색창 확인 <b>${metric("opened_by_change")}</b></span>
      <span>유지 판단·화면 비교로 바로잡은 답 <b>${metric("transition_fixes")}</b></span>
      <span>유지 판단·화면 비교로 생긴 오답 <b>${metric("transition_losses")}</b></span>
      <span>화면 비교 합계 <b>${time(m.transition_ms)}</b></span>
    </div>` : ""}
    ${checksJoint(m.id) ? `<div class="evidence-counts">
      <span>활성 상태 재판정으로 변경 <b>${metric("joint_state_changes")}</b></span>
      <span>검색창·배너 관계 조정 <b>${metric("relation_changes")}</b></span>
      <span>근거 통합 후보 평가 <b>${m.done ? run.samples.filter((s) => jointFilters.voteScored(s.predictions?.[m.id])).length + "건" : "—"}</b></span>
      <span>근거 통합으로 유형 변경 <b>${metric("vote_changes")}</b></span>
      <span>재판정·통합으로 바로잡은 답 <b>${metric("joint_fixes")}</b></span>
      <span>재판정·통합으로 생긴 오답 <b>${metric("joint_losses")}</b></span>
    </div>` : ""}
    ${checksStructure(m.id) ? `<div class="evidence-counts">
      <span>모달 경계 후보 <b>${metric("panel_recovered")}</b></span>
      <span>구조로 재검토 추가 <b>${metric("structure_promotions")}</b></span>
      <span>그중 반복 항목 <b>${metric("repeat_promotions")}</b></span>
      <span>${checksJoint(m.id) ? "구조 후보 평가" : "최종 후보 평가"} <b>${metric("verdict_evaluated")}</b></span>
      <span>${checksJoint(m.id) ? "구조로 유형 변경" : "최종 판정 변경"} <b>${metric("verdict_changes")}</b></span>
      <span>${checksJoint(m.id) ? "구조 판정" : "최종 단계"}에서 바로잡은 답 <b>${metric("verdict_fixes")}</b></span>
      <span>${checksJoint(m.id) ? "구조 판정" : "최종 단계"}에서 생긴 오답 <b>${metric("verdict_losses")}</b></span>
      <span title="4B와 동시에 처리한 시간을 포함합니다.">구조 분석 합계 <b>${time(m.structure_total_ms)}</b></span>
    </div>` : ""}
    ${checksPurpose(m.id) ? `<div class="evidence-counts">
      <span>활성 점수로 추가 <b>${metric("state_promotions")}</b></span>
      <span>모달 작업 확인 <b>${metric("action_evaluated")}</b></span>
      <span>작업 조정 <b>${metric("action_changes")}</b></span>
    </div>` : ""}
    ${checksState(m) ? `<div class="evidence-counts">
      <span>상태 조정 <b>${metric("state_changes")}</b></span>
      <span>배너 영역 채택 <b>${metric("banner_objects_used")}</b></span>
      <span>새로 찾은 배너 <b>${metric("banner_added")}</b></span>
      <span>해제한 배너 <b>${metric("banner_removed")}</b></span>
    </div>` : ""}
    ${checksOrigin(m) ? `<div class="evidence-counts">
      <span>소속 확인 <b>${metric("owner_scored")}</b></span>
      <span>소속 확인 후 변경 <b>${metric("ownership_changes")}</b></span>
      <span>첫 답 보호 <b>${metric("protected_first")}</b></span>
      <span>지킨 정답 <b>${metric("protection_wins")}</b></span>
      <span>놓친 정답 후보 <b>${metric("protection_losses")}</b></span>
    </div>` : ""}
    ${checksFocus(m.id) ? `<div class="evidence-counts">
      <span>창 내부 분석 <b>${metric("interior_count")}</b></span>
      <span>근거 확인으로 바로잡은 답 <b>${metric("guard_fixed")}</b></span>
      <span>근거 확인으로 생긴 오답 <b>${metric("guard_lost")}</b></span>
      <span>비용으로 질문 생략 <b>${metric("repriced_skips")}</b></span>
    </div>` : ""}
    ${isPriced(m) ? `<div class="evidence-counts">
      <span>재검토 추가 <b>${metric("promoted_count")}</b></span>
      <span>재검토 제외 <b>${metric("saved_count")}</b></span>
      <span>4B 평균 오답 예측 <b>${isNumber(m.error_risk_mean) ? (100 * m.error_risk_mean).toFixed(1) + "%" : "—"}</b></span>
      <span title="오답 예측값과 실제 오답 여부의 평균 제곱 오차입니다. 낮을수록 더 정확합니다.">브라이어 점수 <b>${isNumber(m.error_brier) ? m.error_brier.toFixed(3) : "—"}</b></span>
    </div>` : ""}
    ${checksSemantic(m.id) ? `<div class="evidence-counts">
      <span>요소 분류 합계 <b>${time(m.element_total_ms)}</b></span>
      <span>8B 추가 확인 <b>${metric("retry_count")}</b></span>
      <span>추가 확인으로 변경 <b>${metric("retry_changed")}</b></span>
      <span>추가 확인으로 바로잡은 답 <b>${metric("retry_fixed")}</b></span>
      <span>추가 확인으로 생긴 오답 <b>${metric("retry_lost")}</b></span>
      <span>추가 확인 실패 <b>${metric("retry_failed")}</b></span>
      <span>추가 확인 합계 <b>${time(m.retry_total_ms)}</b></span>
    </div>` : ""}
    ${
      isNumber(m.batch_wall_ms) && m.done === run.count
        ? `<div class="batch-total"><span>전체 ${h(run.count)}장 <b>${time(m.batch_wall_ms)}</b></span><span>초기 준비 포함</span></div>`
        : ""
    }
  </section>`;
}

function renderRouting() {
  const routes = run.models.filter(isRoute);
  const target = $("#routing");
  target.hidden = $('[data-filter="reviewed"]').hidden = !routes.length;
  $('[data-filter="high"]').hidden = !routes.some(canReviewHigh);
  $('[data-filter="disputed"]').hidden = $('[data-filter="modal"]').hidden =
    !routes.some(showsEvidence);
  $('[data-filter="banner"]').hidden = !routes.some((m) => integratedReview(m.id));
  for (const id of Object.keys(searchFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksSearch(m.id));
  for (const id of Object.keys(taskFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksTask(m.id));
  for (const id of Object.keys(pixelFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksPixels(m.id));
  for (const id of Object.keys(regionFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksRegion(m.id));
  for (const id of Object.keys(spatialFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksSpatial(m.id));
  for (const id of Object.keys(refinedFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksRefined(m.id));
  for (const id of ["promote", "save"])
    $(`[data-filter="${id}"]`).hidden = !routes.some(isPriced);
  for (const id of Object.keys(focusFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksFocus(m.id));
  for (const id of Object.keys(stateFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some(checksState);
  for (const id of Object.keys(purposeFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksPurpose(m.id));
  for (const id of Object.keys(structureFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksStructure(m.id));
  for (const id of Object.keys(jointFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksJoint(m.id));
  for (const id of Object.keys(transitionFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksTransition(m.id));
  for (const id of Object.keys(resultFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => m.id === "results");
  for (const id of Object.keys(stableFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksStable(m.id));
  for (const id of Object.keys(vetoFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksVeto(m.id));
  for (const id of Object.keys(contestFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksContest(m.id));
  for (const id of Object.keys(localityFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksLocality(m.id));
  for (const id of Object.keys(motionFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksMotion(m.id));
  for (const id of Object.keys(originFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some(checksOrigin);
  for (const id of Object.keys(semanticFilters))
    $(`[data-filter="${id}"]`).hidden = !routes.some((m) => checksSemantic(m.id));
  $("#wait-note").hidden = !routes.some(batchesReviews);
  target.dataset.count = routes.length;
  const content = routes.map(routingSummary).join("");
  if (target.innerHTML !== content) target.innerHTML = content;
}

function renderMetrics() {
  const mapped = comparesMapping();
  $(".metrics").classList.toggle("has-rss", mapped);
  $("#memory-title").textContent = mapped ? "최대 물리 점유량" : "최대 메모리";
  $("#rss-title").hidden = $("#rss-note").hidden = !mapped;
  const allComplete = run.models.every(
    (m) => m.done === run.count && !m.failed,
  );
  function best(key, format) {
    if (mapped && key === "peak_mib") return;
    if (timingInvalid() && key.endsWith("_ms")) return;
    if (!allComplete || !run.models.every((m) => isNumber(m[key]))) return;
    const values = run.models.map((m) => m[key]);
    // Don't announce a winner for an invisible difference after rounding.
    if (new Set(values.map(format)).size > 1)
      return format((key === "macro_f1" ? Math.max : Math.min)(...values));
  }
  const columns = [
    ["macro_f1", percent, "Macro F1"],
    ["median_ms", time, "중앙값"],
    ["mean_ms", time, "평균"],
    ["p90_ms", time, "P90"],
    ["peak_mib", memory, $("#memory-title").textContent],
  ];
  if (mapped) columns.push(["peak_rss_mib", memory, "최대 RSS"]);
  const leaders = Object.fromEntries(
    columns.map(([key, format]) => [key, best(key, format)]),
  );
  const rows = run.models.map((m) => {
    const tracking = safeURL(m.mlflow, true);
    const header = tracking
      ? `<a href="${h(tracking)}" target="_blank" rel="noreferrer" title="MLflow에서 ${h(m.name)} 열기"><span>${modelName(m)}</span>${icon("ArrowUpRight")}</a>`
      : modelName(m);
    const phase =
      run.status === "failed" && !m.done
        ? "미실행"
        : status[m.status] || "대기";
    const queueActive =
      batchesReviews(m) &&
      m.status === "running" &&
      isNumber(m.first_done) &&
      isNumber(m.waiting);
    const progress = queueActive
      ? `<small class="queue-progress" role="status">4B 1차 판정 ${m.first_done}/${h(run.count)}<br>8B 재검토 대기 ${m.waiting}장</small>`
      : m.done === run.count
        ? ""
        : `<small>${h(phase)} · ${h(m.done)}/${h(run.count)}</small>`;
    return `<tr>
      <th scope="row">${header}${progress}</th>
      <td class="accuracy"><span class="measure">
        <b>${percent(m.accuracy)}</b>
        <span class="track" aria-hidden="true"><i style="width:${isNumber(m.accuracy) ? m.accuracy : 0}%"></i></span>
        <small>${m.done ? `${h(m.correct)}/${h(m.done)}` : "—"}</small></span>
      </td>
      ${columns.map(([key, format, title]) => `<td data-title="${title}" class="${isNumber(m[key]) && leaders[key] === format(m[key]) ? "best" : ""}">${format(m[key])}</td>`).join("")}
      <td data-title="실패" class="${m.failed ? "miss" : ""}">${h(m.failed)}건</td>
    </tr>`;
  });
  const focused = document.activeElement.closest("#summary tr")?.rowIndex;
  $("#summary").innerHTML = rows.join("");
  if (focused)
    $("#summary")
      .rows[focused - 1]?.querySelector("a")
      ?.focus({ preventScroll: true });
}

function verdict(sample, model) {
  const p = sample.predictions?.[model.id];
  if (!p) return run.status === "failed" ? "unfinished" : "pending";
  if (p.error || !p.label) return "failed";
  return p.label === sample.label ? "match" : "miss";
}

function answer(s, m) {
  const kind = verdict(s, m);
  const p = s.predictions?.[m.id];
  const text = {
    pending: "대기",
    unfinished: "미실행",
    failed: "실패",
    match: "일치",
    miss: "오분류",
  }[kind];
  const marker = {
    pending: "Minus",
    unfinished: "Minus",
    failed: "CircleAlert",
    match: "Check",
    miss: "X",
  }[kind];
  const label =
    p?.label && !p.error
      ? `<span class="sr">${text} </span>${h(p.label)}`
      : text;
  return `<span class="answer ${kind}">${icon(marker)}${label}</span>`;
}

function createRows() {
  $("#review").style.setProperty("--models", run.models.length);
  $("#review").classList.toggle("many-models", run.models.length > 6);
  $("#headings").innerHTML =
    `<span>사이트</span><span>실제 유형</span>${run.models.map((m) => `<span>${modelName(m)}</span>`).join("")}`;
  const frag = document.createDocumentFragment();
  for (const s of run.samples) {
    const row = document.createElement("button");
    row.className = "sample-grid";
    row.setAttribute("aria-haspopup", "dialog");
    const src = safeURL(s.image);
    row.innerHTML = `<span class="site"><span class="thumb">${
      src
        ? `<img width="84" height="48" loading="lazy" decoding="async" alt="" src="${h(src)}" />`
        : icon("Image")
    }</span>
      <b>${h(sampleName(s))}</b></span>
      <span class="truth"><span>실제 유형 </span>${h(s.label)}</span>
      ${run.models.map((m) => `<span class="model"><span>${modelName(m)} </span><span></span></span>`).join("")}
      ${icon("ChevronRight")}`;
    row.onclick = () => openScreen(s.id);
    frag.append(row);
  }
  $("#samples").replaceChildren(frag);
}

function updateSamples() {
  const list = $("#samples").children;
  run.samples.forEach((s, idx) => {
    list[idx].querySelectorAll(".model").forEach((cell, j) => {
      const m = run.models[j];
      const p = s.predictions?.[m.id];
      const marks = [];
      if (p?.disputed) marks.push("4B·8B 불일치");
      else if (p?.reviewed) marks.push(p.high_review ? "8B 추가 재검토" : "8B 재검토");
      const search = checksSearch(m.id) && searchLabel(p?.search_state);
      if (checksTask(m.id) && p?.search_state === "active")
        marks.push(taskLabel(resolvedSearchTask(p)) || search);
      else if (search && p.search_state !== "unknown") marks.push(search);
      if (checksPixels(m.id) && hasPixelPanel(p)) marks.push("이미지로 확인");
      if (checksRegion(m.id) && regionLabel(p))
        marks.push(regionLabel(p) + " 후보 " + (p.region_used ? "채택" : "미채택"));
      if (p?.review_view === "interior") marks.push("창 내부 분석");
      else if (checksSpatial(m.id) && p?.reviewed && focusLabel(p.focus_reason))
        marks.push(focusLabel(p.focus_reason));
      if (checksRefined(m.id) && refinedFilters.conflictChanged(p)) marks.push("유형 조정");
      if (isPriced(m) && p?.route_kind === "promote") marks.push("재검토 추가");
      if (isPriced(m) && p?.route_kind === "save") marks.push("재검토 제외");
      if (checksOrigin(m) && originFilters.ownerChanged(p)) marks.push("소속 확인 후 변경");
      if (checksOrigin(m) && originFilters.protectVeto(p)) marks.push(p.final_changed || p.vote_changed || (p.before_transition && p.before_transition !== p.label) || (p.before_joint && p.before_joint !== p.before_vote) ? "첫 답 보호 후 변경" : "첫 답 보호");
      if (checksStructure(m.id) && p?.structure_promoted) marks.push("구조로 재검토 추가");
      if (checksStructure(m.id) && p?.final_changed) marks.push(checksJoint(m.id) ? "구조로 유형 변경" : "최종 판정 변경");
      if (checksJoint(m.id) && p?.joint_state_changed) marks.push("활성 상태 재판정으로 변경");
      if (checksJoint(m.id) && p?.relation_changed) marks.push("검색창·배너 관계 조정");
      if (checksJoint(m.id) && p?.vote_changed) marks.push("근거 통합으로 유형 변경");
      if (checksMotion(m.id) && motionFilters.motionDeferred(p)) marks.push("변경 보류");
      if (checksMotion(m.id) && p?.change_status === "paired" && Object.hasOwn(motionLabels, p.motion_kind))
        marks.push("전후 변화 · " + motionLabels[p.motion_kind]);
      if (checksTransition(m.id) && p?.gate_override) marks.push("다른 상태 채택");
      if (checksTransition(m.id) && p?.opened_by_change) marks.push("화면 변화로 검색창 확인");
      if (checksTransition(m.id) && p?.transition_banner_changed) marks.push("배너 판정 변경");
      if (checksSemantic(m.id) && roleLabel(p)) marks.push("요소 · " + roleLabel(p));
      if (checksSemantic(m.id) && retried(p))
        marks.push(p.retry_status === "changed" ? "추가 확인으로 변경" : p.retry_status === "failed" ? "추가 확인 실패" : "추가 확인");
      if (p?.is_banner) marks.push("배너");
      else if (p?.modal_active && p.search_state !== "active") marks.push("활성 모달");
      const key = verdict(s, m) + p?.label + marks.join();
      if (cell.dataset.key !== key) {
        cell.dataset.key = key;
        cell.lastElementChild.innerHTML =
          answer(s, m) +
          marks.map((mark) => `<small class="review-mark">${mark}</small>`).join("");
      }
    });
  });
  filterRows();
}

function filterRows() {
  const text = elements.search.value.trim().toLowerCase();
  const type = elements.category.value;
  const byModel = ["wrong", "failed"].includes(view);
  $("#model-filter").hidden = !byModel;
  if (!byModel && elements.model.value) {
    elements.model.value = "";
    syncChoice(elements.model);
  }
  const models = run.models.filter(
    (m) => !elements.model.value || m.id === elements.model.value,
  );
  const counts = Object.fromEntries(elements.filters.map((f) => [f.dataset.filter, 0]));
  const withEvidence = run.models.filter(showsEvidence);
  const searchModels = run.models.filter((m) => checksSearch(m.id));
  const taskModels = searchModels.filter((m) => checksTask(m.id));
  const states = Object.entries(searchFilters);
  const tasks = Object.entries(taskFilters);
  const pixels = Object.entries(pixelFilters);
  const pixelModels = taskModels.filter((m) => checksPixels(m.id));
  const regions = Object.entries(regionFilters);
  const regionModels = pixelModels.filter((m) => checksRegion(m.id));
  const spatial = Object.entries(spatialFilters);
  const spatialModels = regionModels.filter((m) => checksSpatial(m.id));
  const refined = Object.entries(refinedFilters);
  const semantic = Object.entries(semanticFilters);
  const focus = Object.entries(focusFilters);
  const origin = Object.entries(originFilters);
  const focusModels = run.models.filter((m) => checksFocus(m.id));
  const refinedModels = spatialModels.filter((m) => checksRefined(m.id));
  const semanticModels = refinedModels.filter((m) => checksSemantic(m.id));
  const list = $("#samples").children;
  visible = [];
  run.samples.forEach((s, i) => {
    const base =
      (!type || s.label === type) &&
      (sampleName(s) + " " + s.id).toLowerCase().includes(text);
    const results = models.map((m) => verdict(s, m));
    const group = {
      all: true,
      wrong: results.includes("miss"),
      reviewed: run.models.some(
        (m) => isRoute(m) && s.predictions?.[m.id]?.reviewed,
      ),
      promote: semanticModels.some((m) => isPriced(m) && s.predictions?.[m.id]?.route_kind === "promote"),
      save: semanticModels.some((m) => isPriced(m) && s.predictions?.[m.id]?.route_kind === "save"),
      high: run.models.some((m) => canReviewHigh(m) && s.predictions?.[m.id]?.high_review),
      disputed: withEvidence.some((m) => s.predictions?.[m.id]?.disputed),
      modal: withEvidence.some((m) => s.predictions?.[m.id]?.modal_active),
      banner: withEvidence.some((m) => s.predictions?.[m.id]?.is_banner),
      different:
        new Set(
          run.models.map((m) => s.predictions?.[m.id]?.label).filter(Boolean),
        ).size > 1,
      failed: results.includes("failed"),
    };
    for (const [id, state] of states)
      group[id] = searchModels.some((m) => s.predictions?.[m.id]?.search_state === state);
    for (const [id, task] of tasks)
      group[id] = taskModels.some((m) => {
        const panel = s.predictions?.[m.id];
        return panel?.search_state === "active" && resolvedSearchTask(panel) === task;
      });
    for (const [id, test] of pixels)
      group[id] = pixelModels.some((m) => test(s.predictions?.[m.id]));
    for (const [id, test] of regions)
      group[id] = regionModels.some((m) => test(s.predictions?.[m.id]));
    for (const [id, test] of spatial)
      group[id] = spatialModels.some((m) => test(s.predictions?.[m.id]));
    for (const [id, test] of refined)
      group[id] = refinedModels.some((m) => test(s.predictions?.[m.id]));
    for (const [id, test] of focus)
      group[id] = focusModels.some((m) => test(s.predictions?.[m.id]));
    for (const [id, test] of origin)
      group[id] = semanticModels.some((m) => checksOrigin(m) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(stateFilters))
      group[id] = focusModels.some((m) => checksState(m) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(purposeFilters))
      group[id] = focusModels.some((m) => checksPurpose(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(structureFilters))
      group[id] = focusModels.some((m) => checksStructure(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(jointFilters))
      group[id] = focusModels.some((m) => checksJoint(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(transitionFilters))
      group[id] = focusModels.some((m) => checksTransition(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(motionFilters))
      group[id] = focusModels.some((m) => checksMotion(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(localityFilters))
      group[id] = focusModels.some((m) => checksLocality(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(contestFilters))
      group[id] = focusModels.some((m) => checksContest(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(vetoFilters))
      group[id] = focusModels.some((m) => checksVeto(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(stableFilters))
      group[id] = focusModels.some((m) => checksStable(m.id) && test(s.predictions?.[m.id]));
    for (const [id, test] of Object.entries(resultFilters))
      group[id] = test(s.predictions?.results, s.label);
    for (const [id, test] of semantic)
      group[id] = semanticModels.some((m) => test(s.predictions?.[m.id]));
    if (base)
      for (const name of Object.keys(counts))
        counts[name] += Number(group[name]);
    list[i].hidden = !base || !group[view];
    if (!list[i].hidden) visible.push(s);
  });
  for (const filter of elements.filters) {
    filter.setAttribute("aria-pressed", String(filter.dataset.filter === view));
    filter.querySelector("span").textContent = counts[filter.dataset.filter];
  }
  $("#no-results").hidden = visible.length > 0;
  $("#headings").hidden = !visible.length;
  const textCount = `화면 ${visible.length}장`;
  if ($("#live").textContent !== textCount) $("#live").textContent = textCount;
}

function switching(p) {
  if (!isNumber(p.switch_ms)) return "";
  if (!p.switch_ms) return "<br>모델 교체 없음";
  const steps = [
    p.load4_ms > 0 && `4B 재시작 ${time(p.load4_ms)}`,
    p.load8_ms > 0 && `8B 시작 ${time(p.load8_ms)}`,
    p.unload_ms > 0 && `종료 합계 ${time(p.unload_ms)}`,
  ].filter(Boolean);
  return `<br>모델 교체 ${time(p.switch_ms)} 포함<br>${steps.join(" · ")}`;
}

function reviewTiming(p, m) {
  if (!batchesReviews(m) || !p.reviewed || !isNumber(p.wait_ms)) return "";
  const grouped = shortBatch(m) && isNumber(p.review_batch_end);
  return `${grouped ? `<br>4B가 총 ${p.review_batch_end}장을 판정한 뒤 재검토` : ""}
    <br>별도 대기 ${time(p.wait_ms)} · 처리 시간에서 제외
    ${isNumber(p.ms) ? `<br><strong>처리 + 대기 ${time(p.ms + p.wait_ms)}</strong>` : ""}`;
}

function routingDetail(p, m) {
  const threshold = p.effective_threshold ?? m.threshold;
  const reason = integratedReview(m.id) ? "" : p.modal_trigger
    ? "<br><strong>추가 재검토</strong> · 점수 기준을 통과했지만 모달로 보이는 창에서 4B가 작업 단서를 찾았습니다."
    : p.high_review
      ? `<br><strong>추가 재검토</strong> · ${score(m.threshold)} 이상이지만 ‘${h(p.first)}’ 기준에는 못 미쳤습니다.`
      : "";
  const signals =
    m.id !== "consensus"
      ? ""
      : isNumber(p.signal_ms)
        ? `<br>화면 분류기 ${h(p.classifier || "확인 불가")} · SigLIP ${h(p.siglip || "확인 불가")}<br>보조 분석 ${time(p.signal_ms)}`
        : "<br>보조 분석 생략";
  let result = "4B 판정 확정 · 재검토 생략";
  if (showsEvidence(m)) {
    result = p.reviewed ? `8B 재검토 · ${time(p.review_ms)}` : "재검토 생략";
  } else if (p.review_error) {
    result = `<span class="miss">8B 재검토 실패 · ${h(p.review_error)} · ${time(p.review_ms)}</span>${p.first ? " · 4B 판정 유지" : ""}`;
  } else if (p.reviewed) {
    result = `8B 재검토 · ${h(p.label || "실패")} · ${time(p.review_ms)}`;
  }
  return `<p class="routing-detail">${integratedReview(m.id) ? "4B 유형·단서" : "4B 첫 판정"} · ${h(p.first || p.first_error || "실패")} · ${time(p.first_ms)}<br>
    선택 점수 ${score(p.confidence, threshold)} (기준 ${score(threshold)})${reason}${signals}<br>
    ${m.id === "evidence" && isNumber(p.evidence4_ms) ? `4B 근거 확인 · ${time(p.evidence4_ms)}<br>` : ""}
    ${result}${switchesModels(m) ? switching(p) : ""}
    ${reviewTiming(p, m)}</p>`;
}

const isolated = (p) => p?.review_view === "interior" && validBox(p.interior_box);
function hasPreview({ id, p }) {
  if (p?.review_view === "interior") return isolated(p);
  if (checksSpatial(id)) return p?.focus_reason === "detail" && validBox(p.modal_box);
  if (usesRegionFocus(id, p)) return true;
  if (!validBox(p?.modal_box)) return false;
  // A fused reviewer may inspect a candidate and decide it is only a banner.
  return p.modal_active || (integratedReview(id) && p.reviewed && p.review_view === "focus");
}

function hasRegion({ id, p }) {
  return checksRegion(id) && !!regionLabel(p) && validBox(p.region_box);
}

function usesRegionFocus(id, p) {
  return id === "detector" && hasRegion({ id, p }) && p.region_used && p.reviewed && p.review_view === "focus";
}

function initialLayer(source) {
  if (checksContest(source?.id) && validBox(source.p?.input_box)) return "input";
  if (checksLocality(source?.id) && validBox(source.p?.vicinity_box)) return "vicinity";
  if (isolated(source?.p)) return "modal";
  if (checksStructure(source?.id) && validBox(source.p?.panel_box)) return "panel";
  if (source?.p?.strip_selected && validBox(source.p.strip_box)) return "strip";
  if (source && hasRegion(source)) return "region";
  if (checksSpatial(source?.id)) {
    if (validBox(source.p?.field_box)) return "field";
    if (validBox(source.p?.result_box)) return "result";
    if (validBox(source.p?.strip_box)) return "strip";
  }
  return "original";
}

function alignPreview(id) {
  const host = $("#predictions");
  const entry = host.querySelector(`[data-strategy="${id}"]`);
  if (!entry) return;
  host.querySelector(".preview-source")?.classList.remove("preview-source");
  entry.classList.add("preview-source");
  if (entry !== host.firstElementChild) host.prepend(entry);
}

// Derive previews in memory from the same source. Each strategy owns its box.
function addLayerPreview(shot, predictions) {
  const img = shot.querySelector("img");
  if (!img) return;
  const sources = run.models.filter(showsEvidence)
    .map(({ id }) => ({ id, p: predictions?.[id] })).filter((s) => hasPreview(s) || initialLayer(s) !== "original");
  const key = JSON.stringify(sources.map(({ id, p }) => [id, p.modal_box, p.interior_box, p.modal_active, p.review_view,
    p.search_state, p.input_box, p.vicinity_box, p.panel_box, p.panel_score, p.strip_box, p.strip_selected, p.region_kind, p.region_box, p.region_used, p.pre_box, p.box_adjusted, p.field_box, p.result_box, p.focus_reason]));
  const previous = shot.querySelector(".layer-controls");
  if (previous?.dataset.key === key) {
    alignPreview(previous.dataset.activeMethod);
    return;
  }
  const imageLink = img.closest("a");
  let source = sources.find((s) => s.id === previous?.dataset.activeMethod) ||
    sources.find((s) => s.id === "results") ||
    sources.find((s) => s.id === "stable") ||
    sources.find((s) => s.id === "veto") ||
    sources.find((s) => s.id === "contest") ||
    sources.find((s) => s.id === "locality") ||
    sources.find((s) => s.id === "motion") ||
    sources.find((s) => s.id === "transition") ||
    sources.find((s) => s.id === "joint") ||
    sources.find((s) => s.id === "structure") ||
    sources.find((s) => s.id === "purpose") ||
    sources.find((s) => s.id === "layers") ||
    sources.find((s) => s.id === "origin") ||
    sources.find((s) => s.id === "focus") ||
    sources.find((s) => s.id === "utility") ||
    sources.find((s) => s.id === "semantic") ||
    sources.find((s) => s.id === "refined") ||
    sources.find((s) => s.id === "spatial") || sources.find(hasRegion) || sources[0];
  let layer = previous?.dataset.activeLayer || initialLayer(source);
  if (previous) {
    previous.remove();
    shot.querySelector("canvas").remove();
    shot.querySelector("small").remove();
    imageLink.hidden = false;
  }
  if (!source) return;
  const methods = sources.length === 1
    ? `<small>${routingNames[source.id]} · 영역 미리보기</small>`
    : `<div class="layer-picker layer-methods" role="group" aria-label="미리보기 판정 방식">
      ${sources.map(({ id }) => `<button type="button" data-method="${id}">${routingNames[id]}</button>`).join("")}
    </div>`;
  shot.insertAdjacentHTML("afterbegin", `
    <div class="layer-controls">
    ${methods}
    <div class="layer-picker" role="group" aria-label="화면 영역">
      <button type="button" data-layer="original" aria-pressed="true">원본</button>
      <button type="button" data-layer="region" aria-pressed="false" hidden>탐지 영역</button>
      <button type="button" data-layer="panel" aria-pressed="false" hidden>모달 경계 후보</button>
      <button type="button" data-layer="input" aria-pressed="false" hidden>비교한 입력란</button>
      <button type="button" data-layer="vicinity" aria-pressed="false" hidden>검색 영역</button>
      <button type="button" data-layer="strip" aria-pressed="false" hidden>배너 후보</button>
      <button type="button" data-layer="pre" aria-pressed="false" hidden>보정 전</button>
      <button type="button" data-layer="field" aria-pressed="false" hidden>입력란</button>
      <button type="button" data-layer="result" aria-pressed="false" hidden>결과</button>
      <button type="button" data-layer="modal" aria-pressed="false">모달</button>
      <button type="button" data-layer="background" aria-pressed="false">배경</button>
    </div>
    </div>`);
  const controls = shot.querySelector(".layer-controls");
  controls.dataset.key = key;
  const canvas = document.createElement("canvas");
  const note = document.createElement("small");
  note.setAttribute("role", "status");
  canvas.hidden = note.hidden = true;
  shot.append(canvas, note);
  const buttons = controls.querySelectorAll("button");
  function draw() {
    if (!controls.isConnected) return;
    const { id, p } = source;
    const fused = integratedReview(id);
    const showRegion = hasRegion(source);
    const showModal = hasPreview(source);
    const regionFocus = usesRegionFocus(id, p);
    const detail = !isolated(p) && checksSpatial(id) && p.focus_reason === "detail";
    const adjusted = checksRefined(id) && p.box_adjusted && validBox(p.pre_box);
    controls.querySelector("[data-layer=region]").textContent = adjusted ? "보정 후" : "탐지 영역";
    for (const name of ["field", "result", "pre", "strip", "panel", "vicinity", "input"]) {
      const available = name === "pre" ? adjusted : checksSpatial(id) && validBox(p[name + "_box"]);
      controls.querySelector('[data-layer="' + name + '"]').hidden = !available;
      if (layer === name && !available) layer = initialLayer(source);
    }
    if (!showRegion && layer === "region") layer = "original";
    if (!showModal && ["modal", "background"].includes(layer)) layer = showRegion ? "region" : "original";
    // Only the original evidence reviewer sees a separate masked background.
    if (fused && layer === "background") layer = "modal";
    controls.dataset.activeMethod = id;
    controls.dataset.activeLayer = layer;
    alignPreview(id);
    const searchPanel = checksSearch(id) && p.search_state === "active";
    controls.querySelector("[data-layer=modal]").textContent = isolated(p) ? "창 내부" : regionFocus || detail
      ? "영역 확대" : searchPanel ? "검색창" : p.modal_active ? "모달" : "창 후보";
    controls.querySelector("[data-layer=modal]").hidden = !showModal;
    controls.querySelector("[data-layer=region]").hidden = !showRegion;
    controls.querySelector("[data-layer=background]").hidden = fused;
    for (const b of buttons) {
      b.disabled = !img.naturalWidth;
      const active = b.dataset.method === id || b.dataset.layer === layer;
      b.setAttribute("aria-pressed", String(active));
    }
    const original = layer === "original";
    imageLink.hidden = !original;
    canvas.hidden = original;
    if (original || !img.naturalWidth) {
      canvas.width = canvas.height = 0;
      note.hidden = true;
      return;
    }
    note.hidden = false;
    const { naturalWidth: W, naturalHeight: H } = img;
    const annotation = layer === "input" || layer === "vicinity" || layer === "panel" || layer === "strip" || layer === "field" || layer === "result" || layer === "pre";
    const [x, y, w, h] = annotation ? p[layer + "_box"] :
      layer === "region" || regionFocus ? p.region_box : isolated(p) ? p.interior_box : p.modal_box;
    const left = Math.round(x * W), top = Math.round(y * H);
    const width = Math.max(1, Math.round((x + w) * W) - left);
    const height = Math.max(1, Math.round((y + h) * H) - top);
    const modal = layer === "modal";
    canvas.width = modal ? width : W;
    canvas.height = modal ? height : H;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(img, modal ? -left : 0, modal ? -top : 0);
    if (layer === "region" || annotation) {
      const label = layer === "pre" ? regionLabel(p) + " 후보 · 보정 전"
        : layer === "input" ? "비교한 입력란"
        : layer === "vicinity" ? "검색 영역"
        : layer === "panel" ? "모달 경계 후보"
        : layer === "strip" ? (p.strip_selected ? "배너 후보 · 채택" : "배너 후보 · 미채택")
        : annotation ? (layer === "field" ? "입력란 위치" : "결과 위치")
        : regionLabel(p) + " 후보 · " + (p.region_used ? "채택" : "미채택");
      const stroke = Math.max(2, Math.round(W / 300));
      ctx.lineWidth = stroke * 2;
      ctx.strokeStyle = "#fff";
      ctx.strokeRect(left, top, width, height);
      ctx.lineWidth = stroke;
      ctx.strokeStyle = layer === "pre" ? "#242539"
        : layer === "input" ? "#00776d"
        : layer === "vicinity" ? "#5640cb"
        : layer === "panel" ? "#734510"
        : layer === "strip" ? (p.strip_selected ? "#00776d" : "#734510")
        : annotation ? (layer === "field" ? "#00776d" : "#bd3652")
        : p.region_used ? "#5640cb" : "#734510";
      if (layer === "panel" || (layer === "strip" && !p.strip_selected) || (!annotation && !p.region_used)) ctx.setLineDash([stroke * 3, stroke * 2]);
      ctx.strokeRect(left, top, width, height);
      canvas.setAttribute("aria-label", routingNames[id] + " · " + label);
      note.textContent = layer === "pre" ? label + " · 탐지기가 처음 찾은 위치입니다."
        : layer === "input" ? label + (Number.isFinite(p.field_change) ? " · 내부 변화 " + (p.field_change * 100).toFixed(1) + "%" : "")
        : layer === "vicinity" ? label + " · 조작 전후의 변화를 비교한 영역입니다."
        : layer === "panel" ? label + " · 점선 · 8B에 이 영역만 잘라 보내지 않았습니다."
        : layer === "strip" ? label + (p.strip_selected ? " · 실선" : " · 점선") + (Number.isFinite(p.strip_score) ? " · 점수 " + p.strip_score.toFixed(3) : "")
        : annotation ? label + " · " + (isolated(p) ? "창 내부 분석" : focusLabel(p.focus_reason))
        : label + (p.region_used ? " · 실선" : " · 점선");
      return;
    }
    if (!modal) {
      ctx.fillStyle = "#808080";
      ctx.fillRect(left, top, width, height);
    }
    const target = isolated(p) ? "8B 창 내부" : detail ? "8B 확대 영역" : regionFocus ? regionLabel(p) + " 확대" : searchPanel ? "검색창 후보" : p.modal_active ? "모달 후보" : "창 후보";
    canvas.setAttribute("aria-label", routingNames[id] + " · " + (modal ? target : "모달 후보를 가린 화면"));
    if (isolated(p)) {
      note.textContent = "8B가 배경을 제외하고 본 창 내부입니다.";
      return;
    }
    if (detail) {
      note.textContent = "8B가 축소한 원본과 함께 본 영역입니다.";
      return;
    }
    if (regionFocus) {
      note.textContent = `채택한 ${regionLabel(p)} 영역을 확대했습니다. 8B는 원본과 함께 봅니다.`;
      return;
    }
    note.textContent = routingNames[id] + " · " + (modal
      ? `원본에서 ${target} 영역을 잘라 표시합니다.`
      : "모달로 추정한 영역을 회색으로 가렸습니다.");
  }
  controls.onclick = (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    if (button.dataset.method) {
      source = sources.find((s) => s.id === button.dataset.method);
      if (initialLayer(source) !== "original") layer = initialLayer(source);
    } else layer = button.dataset.layer;
    draw();
  };
  draw();
  if (!img.naturalWidth) img.addEventListener("load", draw, { once: true });
}

function openScreen(id) {
  const index = visible.findIndex((s) => s.id === id);
  if (index < 0) return elements.screen.close();
  const s = visible[index];
  const image = safeURL(s.image);
  if (selected !== id || !elements.screen.open) {
    selected = id;
    $("#host").textContent = sampleName(s);
    $("#shot").innerHTML = image
      ? `<a href="${h(image)}" target="_blank" rel="noreferrer" title="입력 이미지 열기">
        <img src="${h(image)}" alt="${h(sampleName(s))} 스크린샷" />
        <span>${icon("Expand")}입력 이미지 열기</span>
      </a>`
      : "<p>저장된 이미지가 없습니다.</p>";
    $("#truth").innerHTML =
      `<h3>실제 유형 · ${h(s.label)}</h3><p>${h(s.note)}</p>`;
    elements.screen.scrollTop = 0;
  }
  $("#position").textContent = `${index + 1} / ${visible.length}`;
  $("#prev").disabled = $("#next").disabled = visible.length === 1;
  const mapped = comparesMapping();
  $("#predictions").innerHTML = run.models
    .map((m) => {
      const p = s.predictions?.[m.id];
      return `<div data-strategy="${h(m.id)}"><div><b>${modelName(m)}</b>${answer(s, m)}</div>
      ${showsEvidence(m) && p ? reviewEvidence(p, h, m.id) : ""}${
        p
          ? p.error
            ? `<p class="miss">${h(p.error)}</p>`
            : `<small>처리 ${time(p.ms)}${
                mapped
                  ? `<br>최대 물리 점유량 ${memory(p.peak_mib)}<br>최대 RSS ${memory(p.peak_rss_mib)}`
                  : ` · 최대 ${memory(p.peak_mib)}`
              }</small>`
          : ""
      }${isRoute(m) && p ? routingDetail(p, m) : ""}
      ${isNumber(p?.ready_ms) ? `<small>이 방식 실행 후 ${time(p.ready_ms)}에 결과 확인</small>` : ""}</div>`;
    })
    .join("");
  addLayerPreview($("#shot"), s.predictions);
  if (!elements.screen.open) elements.screen.showModal();
}

function step(delta) {
  const i = visible.findIndex((s) => s.id === selected);
  if (visible.length)
    openScreen(visible[(i + delta + visible.length) % visible.length].id);
}

function classTable() {
  const labels = [...new Set(run.samples.map((s) => s.label))];
  return `<p>유형마다 F1 점수와 정답 수를 표시합니다. F1은 정밀도와 재현율의 조화평균입니다. 실제 유형을 선택하면 해당 화면만 볼 수 있습니다.</p>
    <div class="table-wrap"><table>
      <thead><tr><th>실제 유형</th>${run.models.map((m) => `<th>${modelName(m)}</th>`).join("")}</tr></thead>
      <tbody>${labels
        .map(
          (label) => `<tr>
        <th scope="row"><button class="sub" data-label="${h(label)}">${h(label)} ${icon("ChevronRight")}</button></th>
        ${run.models
          .map((m) => {
            const c = m.classes?.find((item) => item.label === label);
            return c?.support
              ? `<td>${percent(c.f1)}<small>${h(c.correct)} / ${h(c.support)}</small></td>`
              : "<td>—</td>";
          })
          .join("")}
      </tr>`,
        )
        .join("")}</tbody>
    </table></div>`;
}

function queueCriteria() {
  const models = run.models.filter(batchesReviews);
  if (!models.length) return "";
  const results = models.find((m) => m.id === "results");
  const adaptive = models.filter((m) => scansText(m.id) && m.id !== "results");
  const adaptiveNames = adaptive.map((m) => "‘" + routingNames[m.id] + "’").join(", ");
  const fixed = models.filter((m) => shortBatch(m) && !scansText(m.id));
  const windowed = fixed[0];
  const shortNames = fixed
    .map((m) => "‘" + routingNames[m.id] + "’")
    .join(", ");
  const limit = windowed?.params?.window_max_reviews ?? 4;
  const seconds = (windowed?.params?.window_target_ms ?? 12000) / 1000;
  const bannerLimit = adaptive[0]?.params?.window_max_reviews ?? 3;
  const bannerSeconds = (adaptive[0]?.params?.window_target_ms ?? 8000) / 1000;
  const rows = [
    ["평균 대기", "wait_mean_ms"],
    ["P90 대기", "wait_p90_ms"],
    ["최대 대기", "wait_max_ms"],
    ["평균 처리", "reviewed_mean_ms"],
    ["평균 처리 + 대기", "reviewed_elapsed_mean_ms"],
    ["평균 결과 시점", "reviewed_ready_mean_ms"],
    ["8B 시작 횟수", "load8_count"],
    ["4B 재시작 합계", "load4_total_ms"],
    ["8B 시작 합계", "load8_total_ms"],
    ["종료 합계", "unload_total_ms"],
    ["모델 교체 합계", "switch_total_ms"],
  ].filter(([, key]) => models.some((m) => isNumber(m[key])));
  return `<h3>재검토 대기와 모델 교체</h3>
    ${models.some((m) => m.id === "queued") ? "<p>‘모아서 재검토’는 4B로 모든 화면을 분류한 뒤 대기 중인 화면이 있을 때만 8B를 한 번 시작합니다.</p>" : ""}
    ${
      windowed
        ? `<p>${shortNames}에서는 대기 중인 화면이 ${h(limit)}장이 되거나, 가장 오래 기다린 화면의 대기가 ${seconds}초에 이르거나, 입력이 끝나면 먼저 들어온 화면부터 8B로 다시 분류합니다. 세 조건 중 하나만 충족하면 됩니다.</p>
    <p>진행 중인 4B 판정을 마친 뒤 조건을 확인합니다. 같은 묶음에서도 앞선 화면부터 처리하므로 대기가 ${seconds}초를 넘을 수 있습니다. 묶음이 작아지면 8B를 더 자주 시작할 수 있습니다.</p>`
        : ""
    }
    ${adaptive.length ? `<p>${adaptiveNames}${checksTask(adaptive.at(-1).id) ? "는" : "은"} 대기 중인 화면이 ${h(bannerLimit)}장이 되거나 가장 오래 기다린 화면의 대기가 ${bannerSeconds}초에 이르거나 입력이 끝나면 재검토합니다. 다음 4B 판정을 기다리면 목표 시간을 넘길 것으로 예상되거나 직전 묶음에서 8B 판정이 8초 이상 걸렸다면 재검토를 앞당깁니다. 먼저 들어온 화면을 처리하는 동안 실제 대기는 ${bannerSeconds}초를 넘을 수 있습니다.</p>` : ""}
    ${results ? `<p>‘검색 결과 구분·목록 교정’은 최대 ${h(results.params?.window_max_reviews ?? 3)}장씩 재검토하며 대기 목표는 ${h((results.params?.window_target_ms ?? 5000) / 1000)}초입니다. 진행 중인 판정을 마친 뒤 대기열을 확인하기 때문에 실제 대기 시간은 더 길어질 수 있습니다.</p>` : ""}
    <p>묶음마다 첫 재검토에 8B로 교체하는 시간, 마지막 재검토에 8B 종료 시간을 포함합니다. 다음 화면에서 4B를 다시 시작하면 그 화면에 재시작 시간을 포함합니다.</p>
    <p>4B 판정 후 자신의 재검토 차례까지 기다린 시간은 처리 시간의 평균·중앙값·P90에서 제외합니다. 아래 대기와 처리 시간은 8B로 보낸 화면만 집계합니다. 8B 시작 횟수와 모델 교체 합계는 실험 전체 기준입니다.</p>
    ${models.some((m) => isNumber(m.reviewed_ready_mean_ms)) ? "<p>평균 결과 시점은 각 방식의 실행 시작부터 재검토한 화면의 최종 판정이 나올 때까지 걸린 시간의 평균입니다. 모델 준비와 해당 화면보다 앞서 처리한 시간도 포함합니다.</p>" : ""}
    ${
      rows.length
        ? `<div class="table-wrap"><table aria-label="재검토 대기와 모델 교체">
      <thead><tr><th scope="col">측정 항목</th>${models.map((m) => `<th scope="col">${routingNames[m.id]}</th>`).join("")}</tr></thead>
      <tbody>${rows.map(([label, key]) => `<tr><th scope="row">${label}</th>${models.map((m) => `<td>${key === "load8_count" && isNumber(m[key]) ? m[key] + "회" : time(m[key])}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div>`
        : ""
    }`;
}

function calibrationCriteria(model) {
  // Show the saved thresholds for this run, even after a new calibration.
  const params = model.params || {};
  const sampleCount = isNumber(params.calibration_samples)
    ? ` ${params.calibration_samples}장`
    : "";
  const limits = String(params.calibration_limits || "")
    .split(",")
    .map((item) => item.trim().split("="))
    .filter(([label, value]) => label && Number(value) > model.threshold && Number(value) <= 1)
    .map(([label, value]) => `${h(label)} ${score(Number(value))}`)
    .join(" · ");
  return `<p>‘${routingNames[model.id]}’는 이전 화면${sampleCount}에서 4B가 높은 점수를 주고도 자주 틀린 유형의 기준을 높였습니다. 이번 화면의 정답은 채점할 때만 사용합니다.</p>
    ${limits ? `<p><strong>유형별 기준</strong> · ${limits}</p>` : ""}
    <p>기본 기준(${score(model.threshold)}) 미만이거나 점수를 읽지 못한 화면은 모두 재검토합니다. ‘추가 재검토’는 기본 기준 이상인데도 8B가 다시 본 화면입니다. 유형별 기준보다 점수가 낮은 화면이 여기에 해당합니다. 전체 재검토 수에 포함됩니다.</p>`;
}

function fusedCriteria(model) {
  const name = routingNames[model.id];
  const params = model.params || {};
  const pixels = (n) => Number.isInteger(n) && n > 0;
  const sizes = [
    pixels(params.first_edge) && `4B 첫 판정 긴 변 최대 ${params.first_edge}px`,
    pixels(params.review_edge) && `8B 원본 축소 긴 변 최대 ${params.review_edge}px`,
    pixels(params.focus_width) && pixels(params.focus_height) &&
      `창 후보 결합 ${params.focus_width} × ${params.focus_height}px`,
  ].filter(Boolean);
  const bannerView = checksSpatial(model.id)
    ? "배너가 있어도 원본 전체를 유지하고 필요할 때만 확대 영역을 추가합니다."
    : model.id === "detector"
    ? "탐지한 영역을 채택한 경우에는 검색창과 배너 모두 원본과 해당 영역의 확대 이미지를 함께 보냅니다."
    : "배너가 뚜렷하면 해당 영역을 빼고 본문만 줄여서 보냅니다.";
  return `<p>‘${name}’에서 4B가 유형과 단서를 한 번에 판단합니다. 본문·배너·모달을 구분하고, 기본 기준(${score(model.threshold)})을 넘겨도 단서에 따라 다시 봅니다. 8B에는 축소한 원본이나 원본과 창 후보를 함께 담은 이미지를 보냅니다. ${bannerView}</p>
    ${sizes.length ? `<p><strong>${name} 입력</strong> · ${sizes.join(" · ")}</p>` : ""}
    <p>4B에 보내는 질문과 입력 크기에 따라 첫 판정 및 점수가 다를 수 있습니다. ‘배너’ 필터는 어느 한 방식에서라도 최종적으로 배너를 확인한 화면을 보여 줍니다.</p>`;
}

function searchCriteria() {
  const methods = run.models.filter((m) => checksSearch(m.id));
  if (!methods.length) return "";
  const search = methods.find((m) => m.id === "search");
  const tasks = methods.filter((m) => checksTask(m.id));
  const taskNames = tasks.map((m) => "‘" + routingNames[m.id] + "’").join(", ");
  const pixel = tasks.some((m) => checksPixels(m.id));
  const detector = tasks.some((m) => m.id === "detector");
  const spatial = tasks.some((m) => checksSpatial(m.id));
  const refined = tasks.some((m) => checksRefined(m.id));
  const policy = search?.params?.policy;
  let rule = "";
  if (policy === "qwen-search-surface-v1")
    rule = "이 실행은 열린 검색을 모두 ‘기타’로 분류했습니다.";
  if (policy === "qwen-search-surface-v2")
    rule = "8B가 ‘목록’으로 판단하고 검색창이나 추천 영역에서 여러 항목을 확인해야 ‘목록’으로 분류합니다. 그 외의 열린 검색은 ‘기타’입니다.";
  return `<p>추천 목록이나 닫기 버튼 등 화면에 보이는 단서로 열린 검색창과 일반 입력란을 구분합니다. 실제 입력 포커스는 확인할 수 없습니다. ‘검색 미확인’에는 열린 검색창이나 입력란을 확인할 단서가 부족한 화면이 포함됩니다. ${methods.length > 1 ? (methods.length === 2 ? "두 방식 중 한쪽에서만" : "어느 한 방식에서만") + " 해당 상태를 감지해도 필터에 포함합니다." : ""}</p>
    ${search ? `<p>‘검색창 판정’에서 열린 검색창은 8B가 다시 봅니다. ${rule}</p>` : ""}
    ${tasks.length ? `<p>${taskNames}는 검색창 형태와 창 안의 작업을 따로 판단합니다. 탐색할 항목이 보이면 ‘목록’, 검색어만 보이거나 비어 있으면 ‘기타’입니다. 단서가 부족하면 8B가 창 안에서 여러 항목을 확인하고 ‘목록’으로 답한 경우에만 ‘목록’을 선택합니다.</p>
      <p>‘검색어 입력’, ‘결과 탐색’, ‘작업 미확인’ 필터는 각 방식에서 열린 검색창으로 판단한 화면만 대상으로 합니다. 8B 응답이 없으면 작업 미확인으로 표시합니다. 같은 작업으로 판단한 화면은 한 장으로 셉니다.</p>` : ""}
    ${pixel ? `<p>‘이미지 탐지’는 글자를 읽지 않고도 열린 창을 확인한 화면입니다. 돋보기나 입력란 윤곽에 닫기 표시나 배경 경계가 함께 있어야 합니다. ‘돋보기’와 ‘입력란 윤곽’은 창이 열리지 않은 화면도 포함하며 서로 겹칠 수 있습니다.</p>
      <p>이미지 탐지 시간은 문자·이미지 분석 시간에 포함됩니다. 4B와 동시에 처리한 구간도 있어 탐지 시간만큼 전체 처리가 길어지는 것은 아닙니다.</p>` : ""}
    ${spatial ? `<p>선택 확대 방식에서 입력란 위치와 결과 위치는 열린 검색창 안에서 발견한 영역입니다. 검색창·배너 후보를 채택해도 확대하지 않을 수 있습니다. 재검토할 때 ‘확대 재검토’는 축소한 원본과 선택한 영역의 확대 이미지를 합쳐서(긴 변 768px), ‘원본 축소’는 전체 화면만 줄여서(긴 변 최대 576px) 보냅니다. ‘재검토 생략’은 4B 판정을 유지합니다.</p>` : ""}
    ${refined ? `<p>경계 보정은 오탐이 잦은 후보를 학습에 더 많이 반영합니다. ‘경계 보정’ 필터에서 화면을 열고 ‘보정 전’과 ‘보정 후’를 번갈아 선택해 경계 변화를 확인하세요.</p>
      <p>‘조정 전’은 영역 단서와 모델의 응답을 종합한 유형입니다. ‘유형 조정’은 조정 모델이 이 유형을 바꾼 화면만 보여 줍니다. 오답에서 다른 오답으로 바뀐 경우는 유형 조정 횟수에만 포함됩니다.</p>
      <p>후보 점수는 판정 조정 모델이 선택한 후보에 매긴 값입니다. 정답 확률과는 다릅니다. 검색창과 배너, 전면 작업과 배경 작업은 조정 전 관찰을 보여 줍니다.</p>` : ""}
    ${tasks.some((m) => m.id === "results") ? `<p>‘실제 검색 결과’는 바로 선택할 수 있는 상품이나 문서입니다. 추천 검색어와 검색 결과가 없다는 안내, 글자를 입력하기 전의 빈 검색창을 각각 구분합니다. 목록 교정의 효과는 같은 실행에서 교정 직전과 직후의 대표 유형을 기준으로 집계합니다.</p>` : ""}
    ${tasks.some((m) => checksStable(m.id)) ? `<p>‘검색창·배너 경합’의 검색창 점수는 두 후보 중 검색창일 가능성을 나타냅니다. ‘대표 유형 보호’는 화면의 전면 상태를 바꾼 뒤에도 기존 대표 유형을 유지할지 판단합니다. OCR을 다시 실행해 정상 응답을 받은 화면은 ‘재시도 성공’으로 표시합니다. 읽을 글자가 없다는 응답도 포함합니다.</p>` : ""}
    ${tasks.some((m) => checksVeto(m.id)) ? `<p>‘검색 결과 목록 점수’는 일반 모달과 검색 결과 목록 중 어느 쪽에 가까운지 보여 줍니다. 점수가 높아도 검색창이 열려 있다는 뜻은 아닙니다. ‘후보별 제외 점수’는 네 가지 후보마다 따로 계산합니다. 실제로 제외한 후보에는 ‘제외’라고 표시합니다. 한 화면에서 여러 후보를 제외할 수 있습니다.</p>` : ""}
    ${tasks.some((m) => checksContest(m.id)) ? `<p>‘입력란 전후 비교’는 조작 전후 같은 위치의 입력란에서 변한 픽셀의 비율을 보여 줍니다. ‘상태 후보 점수’에는 제외한 후보도 표시합니다. ‘후보별 제외·검색 결과 구분’에서 검색창과 일반 모달만 남으면 두 점수에 창 안의 작업을 반영합니다. ‘변경 점수’는 선택한 후보와 유효한 기존 상태의 점수 합에서 후보가 차지하는 비율입니다.</p>` : ""}
    ${tasks.some((m) => checksMotion(m.id)) ? `<p>‘변화 기반 판정 유지’는 조작 전후의 이미지에서 검색창과 배너의 변화 유형을 따로 추정합니다. ‘변경 보류’는 변경 점수를 계산한 뒤에도 직전 상태를 유지한 화면입니다. ‘기존 검색창 열림 점수’는 이전 방식과의 비교를 위해 함께 표시합니다.</p>` : ""}
    ${tasks.some((m) => checksTransition(m.id)) ? `<p>‘상태 유지 판단’은 직전 판정과 다른 상태가 후보에 올라 변경 점수를 계산한 경우입니다. ‘조작 전후 비교’는 같은 크기의 이전 화면이 있는 경우입니다. ‘화면 변화로 검색창 확인’은 이 변화와 현재 화면의 검색 단서로 열린 검색창을 새로 찾은 경우만 셉니다. 두 단계에서 모두 변경이 일어날 수 있습니다.</p>` : ""}
    ${tasks.some((m) => checksJoint(m.id)) ? `<p>‘활성 상태 재판정으로 변경’과 ‘검색창·배너 관계 조정’에는 같은 화면이 포함될 수 있습니다. ‘근거 통합 후보 평가’에는 직전 판정을 유지한 화면도 포함합니다. ‘근거 통합으로 유형 변경’은 재판정 이후 여러 후보를 비교해 유형을 바꾼 경우만 셉니다. 단계별로 ‘바로잡은 답’과 ‘생긴 오답’은 해당 단계 직전과 직후의 유형을 정답과 비교합니다.</p>` : ""}
    ${tasks.some((m) => checksStructure(m.id)) ? `<p>‘모달 경계 후보’는 창의 윤곽을 원본 위에 점선으로 표시합니다. ‘구조로 재검토 추가’는 기존 단계에서 생략한 화면 중 창의 경계나 반복되는 항목을 찾아 8B로 보낸 경우입니다. ‘구조로 유형 변경’은 구조 판정 단계에서 직전 유형을 바꾼 화면만 셉니다.</p>` : ""}
    ${tasks.some(checksOrigin) ? `<p>‘소속 확인’은 결과 목록이 검색창 안에 속할 확률을 추정한 화면입니다. ‘첫 답 변경 후보’에서는 변경 후보와 4B의 답을 비교합니다. ‘첫 답 보호’는 변경을 막은 경우만 표시합니다. 지킨 정답과 놓친 정답 후보는 기준 정답과 대조해 따로 셉니다.</p>` : ""}
    ${tasks.some((m) => checksFocus(m.id)) ? `<p>‘창 내부 분석’은 8B가 배경을 제외하고 본 화면입니다. ‘근거 확인 후 변경’은 판정 조정 이후 변경 조건을 확인한 결과입니다. ‘비용으로 질문 생략’은 추가 질문 후보 중 예상 개선 폭이 처리 시간에 비해 작은 경우입니다.</p>` : ""}
    ${tasks.some(isPriced) ? `<p>‘오류 예측·비용 고려’는 4B가 틀릴 가능성과 8B 재검토에 걸릴 시간을 함께 고려합니다. 비용은 기기에서 분석하는 데 걸릴 시간을 뜻합니다.</p>
      <p>‘재검토 추가’와 ‘재검토 제외’는 같은 4B 결과에 기존 기준을 적용했을 때와 비교합니다. 8B에 한 번 더 묻는 ‘추가 확인’에서는 눈에 보이는 단서 하나를 고르고, 이 단서에 맞춰 작업과 유형을 결정합니다.</p>
      <p>브라이어 점수는 예측한 오답 가능성과 4B가 실제로 틀렸는지의 차이를 제곱해 평균한 값입니다. 0에 가까울수록 오답 가능성을 더 정확히 예측했습니다.</p>` : ""}
    ${tasks.some((m) => checksSemantic(m.id)) ? `<p>요소 역할은 화면의 요소가 검색어 입력, 검색 결과, 일반 입력란, 설정 선택지, 배경 콘텐츠 중 어느 역할을 하는지 살펴봅니다. 후보 부족 점수가 높을수록 현재 후보만으로 판정하기 어렵다고 봅니다. 두 점수 모두 대표 유형의 정답 확률과 다릅니다.</p>
      <p>‘추가 확인’은 기존 후보만으로 판정하기 어려워 8B에 다시 질문한 화면입니다. ‘확인 후 변경’은 그 답을 반영해 조정 후 유형이 달라진 화면입니다. ‘유형 조정’과 각 단계의 정답 수는 분리해 셉니다. 모델 비교는 캐시를 읽지 않습니다.</p>` : ""}
    ${detector || spatial ? `<p>검색창·배너 후보는 모델이 예측한 위치입니다. ‘후보 채택’은 실제 판정에 쓴 영역이고 ‘후보 미채택’은 위치를 찾았지만 쓰지 않은 영역입니다. 후보가 없으면 두 필터 모두에서 제외합니다. 여러 방식이 같은 화면을 고르면 한 장으로 셉니다.</p>
      ${detector ? "<p>‘학습형 영역 탐지’의 배너는 기존 재검토 기준을 따릅니다. 이 방식에서 채택한 검색창이나 배너를 재검토할 때 8B는 원본과 확대 영역을 합친 이미지(긴 변 768px)를 봅니다.</p>" : ""}
      <p>탐지 점수는 영역을 고를 때 쓰는 값입니다. 4B의 유형 선택 점수와 별개입니다. 영역 탐지 시간도 문자·이미지 분석 시간에 포함됩니다.</p>` : ""}`;
}

function criteria() {
  const mapped = comparesMapping();
  const mappingNames = run.models
    .filter((m) => mappedModes.includes(m.id))
    .map((m) => "‘" + routingNames[m.id] + "’")
    .join(", ");
  const compact = run.models.find((m) => m.id === "compact");
  const tokens = (value, fallback) =>
    (isNumber(value) ? value : fallback).toLocaleString("ko-KR");
  const mib = (n) => (isNumber(n) ? n.toFixed(1) + " MiB" : "—");
  const resident = run.models.some((m) => m.id === "cascade");
  const lazy = run.models.some((m) => m.id === "lazy");
  const calibrated = run.models.find(hasCalibration);
  const evidence = run.models.some((m) => m.id === "evidence");
  const ocr = run.models.filter((m) => scansText(m.id)).map((m) => "‘" + routingNames[m.id] + "’").join(", ");
  const fused = run.models.find((m) => integratedReview(m.id));
  const token = run.models.find(
    (m) => m.id === "cascade" || (switchesModels(m) && !canReviewHigh(m)),
  );
  const assisted = run.models.some((m) => m.id === "consensus");
  return `<h3>스크린샷의 대표 유형 분류</h3>
    <p>초기 예열 후 동일한 스크린샷을 같은 순서로 분류합니다. 첫 판정에는 긴 변이 최대 ${h(run.params?.max_edge || 864)}px인 이미지와 질문을 사용합니다. 사이트 주소와 정답은 모델에 전달하지 않습니다.</p>
    ${
      compact
        ? `<p>‘4B 입력 축소’에서는 4B가 이미지 토큰을 최대 ${tokens(compact.params?.first_image_max_tokens, 320)}개까지 사용합니다. 재검토할 때 8B는 같은 이미지에 최대 ${tokens(compact.params?.review_image_max_tokens, 1024)}개까지 사용합니다. 실제 사용량은 화면마다 다릅니다. 작은 글씨가 많은 화면에서 첫 판정이나 재검토 여부가 달라졌는지 확인하세요.</p>`
        : ""
    }
    ${
      token || assisted || calibrated || fused
        ? `<h3>Qwen 4B → 8B 재검토</h3>
    <p>선택 점수는 4B가 화면 유형 이름의 첫 토큰에 부여한 확률입니다. 정답을 맞힐 가능성과는 다릅니다. 점수가 기준 미만이거나 확인할 수 없으면 8B가 화면을 다시 분류합니다. 8B의 응답을 읽지 못하면 4B의 판정을 유지합니다.</p>
    ${token ? `<p>기본 방식은 모든 화면에 같은 기준(${score(token.threshold)})을 적용합니다.</p>` : ""}
    ${calibrated ? calibrationCriteria(calibrated) : ""}
    ${evidence ? `<p>‘근거 비교’는 유형별 기준을 통과한 화면도 모달 후보가 있고 4B가 그 안에서 작업 단서를 찾으면 추가로 재검토합니다. 모달 후보가 있으면 8B는 원본과 함께 후보 영역과 이를 가린 배경도 봅니다. 활성 모달을 확인하면 그 안의 작업을 우선합니다.</p>
    <p>4B는 첫 판정 뒤 필요한 화면만 긴 변 최대 576px로 줄여 단서를 따로 확인합니다. 8B는 모달 후보가 있을 때 1,024 × 624px로 묶은 세 가지 보기를 사용합니다. 추가 단서 확인은 처리 시간에 포함되며 재검토 대기는 그 뒤부터 잽니다.</p>` : ""}
    ${fused ? fusedCriteria(fused) : ""}
    ${ocr ? `<p>${ocr}에서는 기기 내 OCR과 화면 형태를 함께 사용합니다. OCR에서 안내·동의·홍보 문구를 찾았는지, 단서가 없었는지, 판독할 수 없었는지 화면별로 확인할 수 있습니다. 분석 시간에는 4B 추론과 겹친 시간이 포함됩니다. 전체 시간에 동시 처리 시간을 더하면 같은 구간이 두 번 집계됩니다.</p>` : ""}
    ${searchCriteria()}
    ${evidence || fused ? `<p>활성 모달 수는 모델이 창이 있다고 판단한 횟수입니다. 그중 최종 유형을 맞힌 건수를 따로 표시합니다. 위치를 확인한 경우에만 영역을 전환할 수 있습니다.</p>
    <p>‘4B·8B 불일치’는 첫 판정과 8B의 독립 판정이 다르다는 뜻입니다. 최종 답은 4B와 같을 수도 있습니다. ‘모델 간 차이’는 각 방식의 최종 답끼리 비교합니다. 필터에서는 여러 방식이 같은 화면을 골라도 한 장으로 셉니다.</p>` : ""}
    ${
      assisted
        ? `<p>불일치 반영 방식은 기준을 바꾸면 재검토 여부가 달라질 수 있는 화면에서만 보조 분석을 진행합니다. 기존 화면 분류기와 SigLIP이 모두 4B와 같은 유형을 고르면 기준을 낮춥니다. 둘이 4B와 다른 한 유형을 가리키면 기준을 높입니다. 두 결과가 갈리면 4B와 같은 유형을 고른 쪽의 1·2위 점수 차가 충분할 때만 기준을 낮춥니다.</p>
    <p>기존 화면 분류기는 같은 이미지에서 macOS Vision으로 글자와 배치를 읽습니다. SigLIP은 이미지와 유형별 설명 사이의 유사도를 표준화해 가장 높은 유형을 고릅니다. 화면별 결과에서 보조 분석 여부와 적용한 기준을 볼 수 있습니다.</p>`
        : ""
    }
    <p>판정 변경은 각 방식의 4B 첫 판정과 최종 결과를 비교합니다. 오답 탐지 정밀도는 재검토한 화면 중 4B가 틀렸던 비율이고, 재현율은 4B가 틀린 화면 중 8B가 다시 확인한 비율입니다. 분모가 0이면 ‘—’로 표시합니다.</p>
    <p>재검토한 화면은 두 모델을 차례로 호출한 시간을 모두 포함합니다.</p>
    ${resident || assisted ? `<p>${resident ? "동시 로드" : "불일치 반영"}${resident && assisted ? "와 불일치 반영" : ""} 방식은 4B와 8B를 메모리에 함께 올리고 두 모델 서버의 동시 점유량을 합산해 최댓값을 표시합니다.${assisted ? " 불일치 반영 방식은 보조 분석 시간과 보조 프로세스 및 Vision 하위 프로세스의 메모리도 포함합니다." : ""}</p>` : ""}
    ${lazy ? `<p>‘필요할 때 로드’는 재검토할 때마다 4B를 종료한 뒤 8B를 시작하고, 다음 화면을 처리할 때 4B를 다시 시작합니다. 재검토가 없는 화면에도 앞선 재검토로 인한 4B 재시작 시간이 포함될 수 있습니다.</p>` : ""}
    ${run.models.some(switchesModels) ? `<p>모델을 교체하는 방식은 한 번에 한 모델만 메모리에 둡니다. 첫 4B 로딩과 초기 예열 이후 교체에 걸린 시간과 그때의 메모리를 화면별로 측정합니다. 교체 합계에는 모델 시작과 종료가 포함됩니다. 아래 초기 로딩은 첫 4B 시작 시간입니다.</p>` : ""}
    ${queueCriteria()}`
        : ""
    }
    <h3>정확도와 Macro F1</h3>
    <p>정확도는 처리한 화면 중 정답을 맞힌 비율(%)입니다. 실패는 오답으로 처리하며 대기 중인 화면은 제외합니다. Macro F1은 정답 표본이 있는 각 유형의 F1 점수를 같은 비중으로 평균한 값입니다. 표에서는 백분율로 표시합니다.</p>
    <h3>분석 시간과 메모리</h3>
    <p>준비된 이미지를 분류하고 답을 해석할 때까지 걸린 시간입니다. 사전 해시 검증, 초기 로딩과 예열을 제외하고 정상 응답만 집계합니다. P90은 응답 90%가 이 시간 안에 끝났다는 뜻입니다.</p>
    <p>모델 서버의 물리 점유량${mapped ? "과 RSS를 같은 시점에" : "을"} ${h(run.params?.sample_interval_ms || 25)}ms마다 확인하고, 각 지표의 최댓값을 표시합니다. 1 GiB는 1,024 MiB입니다.</p>
    ${
      mapped
        ? `<p>${mappingNames || "빠른 교체"} 방식은 모델 파일을 메모리에 매핑해 읽습니다(--load-mode mmap). ‘짧게 모아 재검토’는 매핑을 사용하지 않습니다(--load-mode none). 모두 한 번에 한 모델씩 실행합니다.</p>
    <p>메모리 매핑을 쓸 때는 이전 서버가 종료되면 다음 가중치와 이미지 처리 파일을 미리 읽도록 요청합니다. 문맥 용량은 4,096토큰에서 2,048토큰으로 줄이고, 한 번에 연산할 수 있는 토큰 수는 512개에서 1,024개로 늘렸습니다. 메모리 자동 조정은 끕니다.</p>
    <p>macOS의 물리 점유량에는 매핑한 파일이 일부 빠질 수 있습니다. RSS는 측정 시점에 실제로 RAM에 올라온 페이지의 크기로, 공유 페이지도 포함할 수 있습니다. 두 지표는 서로 겹치므로 더하지 않습니다. 각 지표의 최대 시점도 다를 수 있습니다.</p>`
        : ""
    }
    ${assisted ? "<p>불일치 반영의 초기 로딩에는 Qwen 서버 준비 시간과 보조 모델 예열 시간이 포함됩니다. 방식별 속도는 화면당 평균과 P90으로 비교하세요.</p>" : ""}
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">모델</th><th scope="col">초기 로딩</th><th scope="col">실패 포함 평균</th><th scope="col">${mapped ? "최대 물리 점유량" : "최대 메모리"}</th>${mapped ? '<th scope="col">최대 RSS</th>' : ""}</tr></thead>
      <tbody>${run.models
        .map(
          (m) => `<tr><th scope="row">${modelName(m)}</th>
        <td>${time(m.load_ms)}</td><td>${time(m.mean_all_ms)}</td><td>${mib(m.peak_mib)}</td>${mapped ? `<td>${mib(m.peak_rss_mib)}</td>` : ""}
      </tr>`,
        )
        .join("")}</tbody>
    </table></div>
    ${
      run.models.some((m) => isNumber(m.batch_wall_ms))
        ? `<h3>전체 처리 시간 · ${h(run.count)}장</h3>
    <p>첫 모델을 시작한 순간부터 마지막 모델이 종료될 때까지 잰 시간입니다. 초기 로딩과 예열, 화면 처리, 모델 교체, 진행 기록 저장을 포함합니다. 대기 중에 처리한 다른 화면의 시간을 중복해서 더하지 않습니다.</p>
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">모델</th><th scope="col">초기 준비와 예열</th><th scope="col">전체 처리</th></tr></thead>
      <tbody>${run.models.map((m) => `<tr><th scope="row">${modelName(m)}</th><td>${time(m.prepare_ms)}</td><td>${time(m.batch_wall_ms)}</td></tr>`).join("")}</tbody>
    </table></div>`
        : ""
    }
    <p class="protocol">${h(
      [
        run.params?.machine,
        run.params?.os,
        run.params?.runtime,
        run.params?.protocol,
        run.id,
      ]
        .filter(Boolean)
        .join(" · "),
    )}</p>`;
}

function openInfo(page) {
  const titles = {
    classes: "유형별 점수",
    criteria: "측정 기준",
    help: "비교 실험 실행 방법",
  };
  const body = $("#info-body");
  $("#info-title").textContent = titles[page];
  elements.info.dataset.page = page;
  const content =
    page === "help"
      ? $("#instructions").innerHTML
      : page === "criteria"
        ? criteria()
        : classTable();
  const focus = document.activeElement?.dataset.label;
  const x = $(".table-wrap")?.scrollLeft;
  body.innerHTML = content;
  if (x && $(".table-wrap")) $(".table-wrap").scrollLeft = x;
  if (!elements.info.open) {
    elements.info.showModal();
    elements.info.scrollTop = 0;
  } else if (focus) {
    Array.from(body.querySelectorAll("[data-label]"))
      .find((b) => b.dataset.label === focus)
      ?.focus({ preventScroll: true });
  }
}

function resetFilters(label = "") {
  elements.search.value = "";
  elements.category.value = label;
  view = "all";
  syncChoice(elements.category);
  filterRows();
}

for (const el of document.querySelectorAll("[data-icon]"))
  el.outerHTML = icon(el.dataset.icon);
function applyFilter() {
  filterRows();
  if ($("#review").getBoundingClientRect().top < 0)
    $("#review").scrollIntoView();
}
for (const button of elements.filters)
  button.onclick = () => {
    view = button.dataset.filter;
    applyFilter();
  };
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.querySelector(".close").onclick = () => dialog.close();
  dialog.onclick = (event) => {
    if (event.target !== dialog || dialog.ariaBusy === "true") return;
    const r = dialog.getBoundingClientRect();
    if (
      event.clientX < r.left ||
      event.clientX > r.right ||
      event.clientY < r.top ||
      event.clientY > r.bottom
    )
      dialog.close();
  };
}
for (const page of ["criteria", "classes", "help"])
  $("#" + page).onclick = () => openInfo(page);
$("#info-body").onclick = (event) => {
  const button = event.target.closest("[data-label]");
  if (button) {
    elements.info.close();
    resetFilters(button.dataset.label);
    $("#review").scrollIntoView({ block: "start" });
    $("#category-button").focus({ preventScroll: true });
  }
};
document.addEventListener(
  "error",
  (event) => {
    if (event.target.matches?.(".thumb img"))
      event.target.parentElement.innerHTML = icon("Image");
    if (event.target.matches?.("#shot img"))
      $("#shot").innerHTML = "<p>스크린샷을 불러오지 못했습니다.</p>";
  },
  true,
);
$("#reset").onclick = () => resetFilters();
$("#prev").onclick = () => step(-1);
$("#next").onclick = () => step(1);
elements.screen.onkeydown = (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (["ArrowLeft", "ArrowRight"].includes(event.key)) {
    event.preventDefault();
    step(event.key === "ArrowLeft" ? -1 : 1);
  }
};
elements.category.onchange = elements.model.onchange = applyFilter;
elements.search.oninput = applyFilter;
elements.picker.onchange = () => load(elements.picker.value);
$("#refresh").onclick = () => load(requestedRun);
document.addEventListener("visibilitychange", () => {
  clearTimeout(timer);
  if (!document.hidden && shouldPoll())
    load(run.id, true);
});
let stopping,
  boards = [],
  sourceRequest;
const boardPicker = $("#source-board");
const boardUrl = endpoint + "/sources/boards";
const action = elements.operation;
const confirmButton = action.querySelector("[type=submit]");

function showOperations() {
  const another = anotherRunning();
  $("#active").hidden = !another;
  $("#board").disabled = !!another || run.status === "running";
  if (another) $("#active").href = "?run=" + encodeURIComponent(run.active_id);
  $("#repeat").hidden =
    !!another ||
    !["complete", "failed"].includes(run.status) ||
    !run.available_models?.length;
  $("#stop").hidden =
    run.status !== "running" || !run.can_stop || stopping === run.id;
  if (run.status === "running" && stopping === run.id)
    $("#state").textContent = "중단 중";
  if (
    action.open &&
    !action.ariaBusy &&
    action.dataset.mode !== "board" &&
    (action.dataset.run !== run.id || $("#" + action.dataset.mode).hidden)
  )
    action.close();
}

function chosenModels() {
  return Array.from(
    action.querySelectorAll("input:checked"),
    (box) => box.value,
  );
}

function estimate() {
  const ids = chosenModels();
  for (const method of Object.keys(routingNames))
    $("#" + method + "-hint").hidden = !ids.includes(method);
  const fresh = action.dataset.mode === "board";
  const board = boards.find((item) => String(item.id) === boardPicker.value);
  const count = fresh ? board?.verified : run.count;
  const valid = count > 0 && count <= 1000;
  if (fresh) {
    $("#library").hidden = valid;
    $("#board-state").textContent = valid
      ? "전체 " + board.total + "장 중 확인한 " + count + "장을 비교합니다."
      : count > 1000
        ? "확인한 화면이 1,000장 이하인 보드를 선택하세요."
        : "이 보드에서 확인한 화면이 없습니다.";
  }
  const matching = ids.map((id) => run?.models.find((m) => m.id === id));
  confirmButton.disabled =
    ids.length < 2 || !valid || !$("#reload-boards").hidden;
  const estimateMs = matching.reduce(
    (total, m) => total + (m?.mean_all_ms || 0) * count,
    0,
  );
  const duration =
    estimateMs >= 60000
      ? Math.ceil(estimateMs / 60000) + "분"
      : Math.ceil(estimateMs / 1000) + "초";
  $("#estimate").textContent = !valid
    ? ""
    : ids.length < 2
      ? "설치된 모델을 두 개 이상 선택하세요."
      : !timingInvalid() &&
          matching.every((m) => m?.done && !m.failed && m.mean_all_ms)
        ? "예상 소요 시간은 약 " +
          duration +
          "입니다. 이전 평균 기준이며 초기 모델 준비 시간은 제외했습니다."
        : "선택한 방식을 순서대로 실행합니다. 처리 시간은 모델과 화면 수에 따라 달라집니다.";
}

function models(list, previous) {
  for (const m of list) {
    const row = document.createElement("label");
    const box = document.createElement("input");
    box.type = "checkbox";
    box.value = m.id;
    box.checked = previous
      ? m.ready && previous.includes(m.id)
      : m.ready &&
        (action.dataset.mode === "board"
          ? !isRoute(m) && chosenModels().length < 2
          : run.models.some((existing) => existing.id === m.id));
    box.disabled = !m.ready;
    if (isRoute(m)) row.className = "routing-choice";
    row.append(box, optionName(m));
    if (m.id === "compact") row.append(" · 실험");
    if (isRoute(m)) box.setAttribute("aria-describedby", m.id + "-hint");
    if (!m.ready && (m.id === "cascade" || switchesModels(m)))
      row.append(" · Qwen 4B와 8B 설치 필요");
    else if (m.id === "consensus" && !m.ready) row.append(" · 준비 필요");
    else if (!m.ready) row.append(" · 설치 필요");
    $("#models").append(row);
  }
  action.querySelector("fieldset").hidden = false;
  $("#install").hidden = list.every((m) => m.ready);
  const missing = list.filter((m) => !m.ready && !isRoute(m)).map((m) => m.id);
  $("#install pre").hidden = $("#install .install-models").hidden =
    !missing.length;
  $("#install pre").textContent =
    "./framepick compare --prepare --models " + missing.join(" ");
  $("#install .install-consensus").hidden = !list.some(
    (m) => m.id === "consensus" && !m.ready,
  );
  estimate();
}

async function sourceBoards(reload = false) {
  const previous = reload ? chosenModels() : null;
  const currentBoard = reload ? boardPicker.value : null;
  confirmButton.disabled = true;
  $("#models").replaceChildren();
  $("#request-error").textContent = $("#estimate").textContent = "";
  $("#reload-boards").hidden =
    $("#install").hidden =
    action.querySelector("fieldset").hidden =
      true;
  boards = [];
  $("#board-picker").hidden =
    $("#library").hidden =
    $("#in-progress").hidden =
      true;
  $("#board-state").textContent = "보드를 확인하고 있습니다.";
  const current = (sourceRequest = new AbortController());
  const timeout = setTimeout(() => current.abort(), 15000);
  try {
    const data = await read(boardUrl, current.signal);
    if (sourceRequest !== current || !action.open) return;
    if (data.active_id) {
      $("#board-state").textContent = "다른 비교가 실행 중입니다.";
      $("#in-progress").href = "?run=" + encodeURIComponent(data.active_id);
      $("#in-progress").hidden = false;
      return;
    }
    boards = data.boards;
    if (!boards.length) {
      $("#board-state").textContent =
        "라이브러리에서 보드를 만들고 화면을 추가하세요.";
      $("#library").hidden = false;
      return;
    }
    boardPicker.replaceChildren(
      ...boards.map((b) => new Option(b.title + " (" + b.verified + ")", b.id)),
    );
    const usable = boards.find((b) => b.verified > 0 && b.verified <= 1000);
    if (currentBoard && boards.some((b) => String(b.id) === currentBoard))
      boardPicker.value = currentBoard;
    else if (usable) boardPicker.value = String(usable.id);
    syncChoice(boardPicker);
    $("#board-picker").hidden = false;
    models(data.available_models, previous);
  } catch {
    if (sourceRequest === current)
      $("#board-state").textContent =
        "보드를 불러오지 못했습니다. 창을 닫고 다시 시도하세요.";
  } finally {
    clearTimeout(timeout);
  }
}

function configure(mode) {
  action.dataset.mode = mode;
  action.dataset.run = run?.id || "";
  const fresh = mode === "board",
    stop = mode === "stop";
  $("#operation-title").textContent = fresh
    ? "보드로 새 비교 시작"
    : stop
      ? "실행을 중단할까요?"
      : "같은 화면으로 다시 비교";
  $("#description").textContent = fresh
    ? "‘분류 · 보드’에서 확인한 화면만 사용합니다. 유형과 이미지 사본은 원본을 지워도 이 Mac의 비교 기록에 남습니다."
    : stop
      ? "이 실험의 남은 분석을 중지합니다. 이미 처리한 화면의 결과는 그대로 남습니다."
      : "기존 이미지 " +
        run.count +
        "장과 정답을 그대로 사용해 새 실험을 만듭니다. 결과는 이 Mac과 로컬 MLflow에 저장됩니다.";
  action.querySelector("fieldset").hidden = true;
  $("#install").hidden = true;
  $("#install").open = false;
  $("#reload-boards").hidden = true;
  $("#board-settings").hidden = !fresh;
  $("#request-error").textContent = $("#estimate").textContent = "";
  confirmButton.disabled = !stop;
  confirmButton.textContent = stop ? "실행 중단" : "비교 시작";
  $("#models").replaceChildren();
  if (fresh) sourceBoards();
  else if (!stop) models(run.available_models);
  action.showModal();
}

$("#reload-boards").onclick = () => sourceBoards(true);
$("#board").onclick = () => configure("board");
boardPicker.onchange = estimate;
action.onclose = () => {
  sourceRequest?.abort();
  sourceRequest = null;
  closeChoice();
};
$("#repeat").onclick = () => configure("repeat");
$("#stop").onclick = () => configure("stop");
$("#models").onchange = estimate;
$("#cancel").onclick = () => action.close();
action.oncancel = (event) => {
  if (action.ariaBusy === "true") event.preventDefault();
};
action.querySelector("form").onsubmit = async (event) => {
  event.preventDefault();
  const { mode, run: id } = action.dataset;
  const fresh = mode === "board",
    stop = mode === "stop";
  if (
    action.ariaBusy === "true" ||
    (!fresh && run?.id !== id) ||
    confirmButton.disabled
  )
    return;
  const url = fresh
    ? boardUrl + "/" + encodeURIComponent(boardPicker.value)
    : endpoint + "/" + encodeURIComponent(id) + "/" + mode;
  const body = stop ? {} : { models: chosenModels() };
  if (fresh) {
    const { verified, version } = boards[boardPicker.selectedIndex];
    Object.assign(body, { verified, version });
  }
  const before = confirmButton.textContent;
  action.ariaBusy = "true";
  action.querySelector("fieldset").disabled = true;
  for (const b of action.querySelectorAll("button")) b.disabled = true;
  confirmButton.textContent = stop ? "중단 중…" : "준비 중…";
  if (fresh)
    $("#estimate").textContent =
      "비교할 이미지 사본을 준비하고 있습니다. 큰 보드는 몇 분이 걸릴 수 있습니다.";
  $("#request-error").textContent = "";
  try {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Framepick": "local" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(fresh ? 300000 : 60000),
    });
    const data = await response.json();
    if (!response.ok || (!stop && !data.id)) {
      if (fresh && response.status === 409) $("#reload-boards").hidden = false;
      $("#request-error").textContent =
        typeof data.detail === "string"
          ? data.detail
          : "요청을 완료하지 못했습니다.";
      return;
    }
    action.close();
    if (stop) stopping = id;
    load(stop ? id : data.id, stop);
  } catch {
    $("#request-error").textContent =
      "로컬 서버 응답을 확인하지 못했습니다. 창을 닫고 실험 목록을 새로고침하세요.";
  } finally {
    action.removeAttribute("aria-busy");
    action.querySelector("fieldset").disabled = false;
    for (const b of action.querySelectorAll("button")) b.disabled = false;
    confirmButton.textContent = before;
    if (action.open && fresh) estimate();
  }
};

enhanceChoices(document);
load(new URLSearchParams(location.search).get("run"));
