import { enhanceChoices, closeChoice } from "./choices.js";

const path = "/api/sites";
const pending = (r) => r?.status === "running" || r?.status === "queued";
const finished = (r) => r?.status === "done" && r.result;
const device = (r) => (r.device === "mobile" ? "모바일" : "데스크톱");
const size = (r) => (r.device === "mobile" ? "390 × 844" : "1280 × 800");
const displayStatus = (s) =>
  ({
    queued: "대기",
    running: "검사 중",
    done: "완료",
    failed: "실패",
    canceled: "취소",
  })[s] || "상태 확인 중";
const stamp = new Intl.DateTimeFormat("ko-KR", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const date = (v) =>
  Number.isFinite(Date.parse(v)) ? stamp.format(new Date(v)) : "";
const val = (x) =>
  Number.isFinite(x)
    ? x.toLocaleString("ko-KR", { maximumFractionDigits: 4 })
    : "—";
const time = (ms) =>
  Number.isFinite(ms)
    ? ms < 1000
      ? Math.round(ms) + "ms"
      : (ms / 1000).toFixed(2) + "초"
    : "—";
const scoreName = { performance: "성능", accessibility: "접근성", seo: "SEO" };
const metricName = {
  lcp: ["LCP", "가장 큰 콘텐츠가 나타나기까지"],
  fcp: ["FCP", "첫 콘텐츠가 나타나기까지"],
  cls: ["CLS", "예기치 않은 레이아웃 이동"],
  tbt: ["TBT", "주 스레드가 막힌 시간의 합"],
};
const engines = {
  browser: "브라우저",
  dom: "DOM",
  keyboard: "키보드",
  lighthouse: "Lighthouse",
  ai: "Qwen",
};
const item = (id) => path + "/" + id;
const local = (url) =>
  ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname);

// Never persist a query, fragment or account data in history or a download.
function cleanUrl(value) {
  try {
    const u = new URL(value);
    if (["http:", "https:"].includes(u.protocol) && !u.username && !u.password)
      return u.origin + u.pathname;
  } catch {}
  return "";
}
const redacted = (run) => !!run.hasParams || /[?#]/.test(run.url);
function printable(value) {
  const clean = cleanUrl(value);
  return clean
    ? clean.replace(/^https?:\/\//, "").replace(/\/$/, "")
    : "주소 확인 필요";
}
function save(run) {
  const file = {
    ...run,
    url: cleanUrl(run.url),
    result: { ...run.result, finalUrl: cleanUrl(run.result.finalUrl) },
  };
  const link = document.createElement("a");
  link.href = URL.createObjectURL(
    new Blob([JSON.stringify(file, null, 2)], { type: "application/json" }),
  );
  link.download = "framepick-web-" + run.id + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}
export function mountSites(
  host,
  { api, h, icon, note, ask, pop, importScreen },
) {
  const $ = (q) => host.querySelector(q);
  const command = (id, ic, label, cls = "ghost") =>
    '<button type="button" class="' +
    cls +
    '" id="site-' +
    id +
    '" aria-label="' +
    label +
    '" title="' +
    label +
    '">' +
    icon(ic) +
    "<span>" +
    label +
    "</span></button>";
  const options = [
    ["desktop", "Monitor", "데스크톱"],
    ["mobile", "Smartphone", "모바일"],
  ];
  host.innerHTML =
    '<div class="wc-top"><h1>웹 검사</h1>' +
    command("training", "Layers", "학습 관리", "sub") +
    command("help", "CircleHelp", "검사 안내", "sub") +
    "</div>" +
    '<form id="site-form" autocomplete="off">' +
    '<div class="wc-entry">' +
    '<div class="wc-address">' +
    icon("Globe") +
    '<input id="site-url" name="url" type="url" required inputmode="url" autocapitalize="none" spellcheck="false" maxlength="2048" aria-label="검사할 웹 주소" placeholder="https://example.com" /></div>' +
    '<div class="wc-mode" role="radiogroup" aria-label="화면 크기">' +
    options
      .map(
        ([k, i, label]) =>
          '<label title="' +
          size({ device: k }) +
          '"><input type="radio" name="device" value="' +
          k +
          '" ' +
          (k === "desktop" ? "checked" : "") +
          "><span>" +
          icon(i) +
          label +
          "</span></label>",
      )
      .join("") +
    "</div>" +
    '<button class="primary" id="site-run" disabled>' +
    icon("ScanLine") +
    "검사 시작</button>" +
    "</div>" +
    '<div class="wc-opts">' +
    '<label><input id="site-full" type="checkbox" checked />Lighthouse 포함</label>' +
    '<label><input id="site-local" type="checkbox" />로컬 주소 허용</label>' +
    '<label title="화면 유형을 추정하고 학습 모델이 있으면 유사한 화면을 찾습니다."><input id="site-ai" type="checkbox" checked />AI 유형 추정</label>' +
    '<label><input id="site-verify" type="checkbox" aria-describedby="site-verify-info" />AI 교차 확인</label>' +
    '<label hidden title="Qwen을 실행하지 않고 화면을 분류하고 유사 화면을 찾습니다."><input id="site-learned-only" type="checkbox" aria-describedby="site-learned-info" />학습 모델만</label>' +
    '<label hidden title="별도 모델로 대표 유형과 부가 유형을 함께 추정합니다."><input id="site-multi" type="checkbox" aria-describedby="site-multi-info" /><span id="site-multi-label">다중 유형</span></label>' +
    '<div class="wc-expect">' +
    icon("TextSearch") +
    '<input type="text" aria-label="화면에 있어야 할 문구" maxlength="120" id="site-expect" placeholder="화면에 있어야 할 문구 · 선택"/></div>' +
    "</div>" +
    '<p id="site-learned-info" hidden>학습 모델로 화면을 분류하고 유사한 화면을 찾습니다. Qwen과 교차 확인은 건너뜁니다.</p>' +
    '<div id="site-multi-info" hidden>' +
    '<div id="site-multi-choices" class="wc-mode" role="radiogroup" aria-label="다중 유형 모델" hidden>' +
    '<label><input type="radio" id="site-regular" name="multiModel" value="regular" checked /><span>기존 모델</span></label>' +
    '<label><input type="radio" id="site-siglip" name="multiModel" value="siglip" /><span>SigLIP 웹</span></label></div>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-semantic" aria-describedby="site-multi-model" />이미지·텍스트 비교</label>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-focus" aria-describedby="site-multi-model" />모달 분리·대조 학습</label>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-regions" aria-describedby="site-multi-model" />영역별 분석</label>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-intent" aria-describedby="site-multi-model" />모달 목적·부가 유형 개선</label>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-objects" aria-describedby="site-multi-model" />UI 객체·모달 전후 비교 (실험)</label>' +
    '<label class="wc-semantic-option" hidden><input type="checkbox" id="site-interactions" aria-describedby="site-multi-model" />상호작용·부가 유형 재학습 (실험)</label>' +
    '<p><span id="site-multi-model" aria-live="polite"></span> 부가 유형은 최대 2개까지 표시합니다. 개인화 모델은 사용하지 않습니다.</p></div>' +
    '<p id="site-verify-info" hidden>Qwen이 두 가지 방식으로 분류합니다. 학습 모델의 예측은 참고용으로 표시하며, AI 분석 시간이 더 걸립니다.</p>' +
    '<p id="site-local-info" hidden>localhost 또는 127.0.0.1의 개발 포트에만 사용하세요. 이 검사에서 웹 페이지의 스크립트가 실행됩니다.</p>' +
    "</form>" +
    '<p id="site-address-info" hidden>기록에서 주소의 물음표(?)와 해시(#) 뒤 내용을 뺐습니다. 같은 화면을 검사하려면 전체 주소를 다시 입력하세요.</p>' +
    '<div id="site-notice" role="alert" hidden></div><p id="site-config" hidden></p>' +
    '<details id="site-review-queue" hidden><summary></summary><p>모델이 판단하기 어려웠던 화면입니다. 대표 유형이 맞으면 ‘확인 완료’를 눌러 목록에서 제외하세요. 틀린 경우에만 수정하세요. 수정은 재학습 후 기존 개인화 모델에만 반영됩니다.</p><ol></ol></details>' +
    '<div id="site-records" hidden><div class="wc-picker"></div><div class="wc-commands"></div></div>' +
    '<div id="site-out" aria-label="검사 결과"><p class="wc-loading" role="status">저장된 검사 기록을 확인하고 있습니다.</p></div>';
  const form = $("#site-form"),
    url = $("#site-url"),
    runBtn = $("#site-run"),
    toggle = $("#site-local"),
    expect = $("#site-expect"),
    full = $("#site-full"),
    useAI = $("#site-ai"),
    verifyAI = $("#site-verify"),
    learnedOnly = $("#site-learned-only"),
    multiLabel = $("#site-multi"),
    regular = $("#site-regular"),
    siglip = $("#site-siglip"),
    semantic = $("#site-semantic"),
    focusControl = $("#site-focus"),
    regions = $("#site-regions"),
    intent = $("#site-intent"),
    objects = $("#site-objects"),
    interactions = $("#site-interactions"),
    out = $("#site-out"),
    historyBar = $("#site-records"),
    notice = $("#site-notice");
  let reconnecting = false,
    visible = false,
    ready = false,
    learningReady = false,
    multiReady = false,
    multiCount,
    siglipReady = false,
    siglipCount,
    semanticReady = false,
    semanticCount,
    focusReady = false,
    focusCount,
    regionsReady = false,
    regionsCount,
    intentReady = false,
    intentCount,
    interactionsReady = false,
    interactionsCount,
    objectsReady = false,
    objectsCount,
    qwenReady = true,
    sending = false,
    dirty = false,
    loaded = false,
    runs = [],
    current = null,
    revision = 0,
    compareId = 0,
    timer,
    tab = "issues",
    indexKey = "";
  const warn = (message) => {
    reconnecting = false;
    notice.textContent = message || "";
    notice.hidden = !message;
  };
  const reportError = (err) =>
    warn(err?.message || "검사를 불러올 수 없습니다.");
  const go = (selector, fn) => {
    const el = $(selector);
    if (el) el.onclick = fn;
  };
  function updateReady() {
    runBtn.disabled = sending || !ready;
    const retry = $("#site-rerun");
    if (retry) retry.disabled = sending || !ready;
  }
  function schedule(delay = 1250) {
    clearTimeout(timer);
    if (visible) timer = setTimeout(() => refresh(), delay);
  }
  function locationId() {
    const u = new URLSearchParams(location.search);
    return u.get("page") === "web" ? Number(u.get("run")) : null;
  }
  function recordId(id) {
    if (!visible || locationId() === null) return;
    history.replaceState(
      history.state,
      "",
      id ? "/?page=web&run=" + id : "/?page=web",
    );
  }
  function selectedDevice() {
    return form.elements.namedItem("device").value;
  }
  function syncAI() {
    const aiOff = useAI.disabled || !useAI.checked;
    multiLabel.disabled = aiOff || !(multiReady || siglipReady);
    multiLabel.parentElement.hidden = multiLabel.disabled;
    $("#site-multi-label").textContent =
      !multiReady && siglipReady ? "다중 유형 · SigLIP" : "다중 유형";
    if (multiLabel.disabled || !(siglip.checked ? siglipReady : multiReady))
      multiLabel.checked = false;
    if (!multiLabel.checked) regular.checked = true;
    $("#site-multi-info").hidden = !multiLabel.checked;
    $("#site-multi-choices").hidden = !multiReady || !siglipReady;
    semantic.disabled =
      !semanticReady || !siglip.checked || !multiLabel.checked;
    semantic.parentElement.hidden = semantic.disabled;
    if (semantic.disabled) semantic.checked = false;
    focusControl.disabled = !focusReady || !semantic.checked;
    focusControl.parentElement.hidden = focusControl.disabled;
    if (focusControl.disabled) focusControl.checked = false;
    regions.disabled = !regionsReady || !focusControl.checked;
    regions.parentElement.hidden = regions.disabled;
    if (regions.disabled) regions.checked = false;
    intent.disabled = !intentReady || !regions.checked;
    intent.parentElement.hidden = intent.disabled;
    if (intent.disabled) intent.checked = false;
    objects.disabled = !objectsReady || !intent.checked;
    objects.parentElement.hidden = objects.disabled;
    if (objects.disabled) objects.checked = false;
    interactions.disabled = !interactionsReady || !objects.checked;
    interactions.parentElement.hidden = interactions.disabled;
    if (interactions.disabled) interactions.checked = false;
    const model = siglip.checked ? "SigLIP 웹" : "기존 다중 유형";
    const [, count, description] = [
      [
        interactions.checked,
        interactionsCount,
        " 실험 모델입니다. Playwright가 네트워크를 끊은 뒤 마우스와 포커스를 옮기고, 복사본에서 접힌 내용을 펼쳐 부가 유형을 검토합니다.",
      ],
      [
        objects.checked,
        objectsCount,
        " 실험 모델로 버튼, 링크 등 UI 객체의 위치를 찾고 모달이 나타나기 전과 후의 화면을 비교합니다.",
      ],
      [
        intent.checked,
        intentCount,
        " 모델로 활성 모달의 목적과 같은 화면에서 할 수 있는 다른 작업을 판정합니다.",
      ],
      [
        regions.checked,
        regionsCount,
        " 모델로 모달과 배경, 본문과 삽입 화면을 구분합니다. 판단이 어려운 화면은 검토 목록에서 확인할 수 있습니다.",
      ],
      [
        focusControl.checked,
        focusCount,
        " 모델로 활성 모달과 배경을 따로 분류하고 부가 유형마다 다른 기준을 적용합니다.",
      ],
      [
        semantic.checked,
        semanticCount,
        " 모델로 화면과 유형별 설명의 유사도를 계산합니다.",
      ],
      [true, siglip.checked ? siglipCount : multiCount, " 모델을 사용합니다."],
    ].find(([enabled]) => enabled);
    const message =
      (Number.isFinite(count)
        ? interactions.checked
          ? "행동 " + val(count) + "건으로 학습한 "
          : "화면 " + val(count) + "장으로 학습한 "
        : "") +
      model +
      description;
    if ($("#site-multi-model").textContent !== message)
      $("#site-multi-model").textContent = message;
    learnedOnly.disabled = aiOff || (!learningReady && !multiLabel.checked);
    learnedOnly.parentElement.hidden = learnedOnly.disabled;
    if (learnedOnly.disabled) learnedOnly.checked = false;
    $("#site-learned-info").hidden = !learnedOnly.checked;
    verifyAI.disabled =
      aiOff || learnedOnly.checked || multiLabel.checked || !qwenReady;
    if (verifyAI.disabled) verifyAI.checked = false;
    verifyAI.parentElement.title = multiLabel.checked
      ? "다중 유형에서는 AI 교차 확인을 사용할 수 없습니다."
      : !qwenReady
        ? "교차 확인은 로컬 Qwen 4B가 필요합니다."
        : learnedOnly.checked
          ? "‘학습 모델만’을 해제하면 교차 확인을 사용할 수 있습니다."
          : aiOff
            ? "AI 유형 추정을 먼저 켜세요."
            : "같은 화면을 한 번 더 분류하므로 AI 분석 시간이 더 걸립니다.";
    $("#site-verify-info").hidden = !verifyAI.checked;
  }
  useAI.onchange =
    verifyAI.onchange =
    learnedOnly.onchange =
    regular.onchange =
    siglip.onchange =
    semantic.onchange =
    focusControl.onchange =
    regions.onchange =
    intent.onchange =
    objects.onchange =
    interactions.onchange =
      syncAI;
  multiLabel.onchange = () => {
    if (multiLabel.checked && !multiReady && siglipReady) siglip.checked = true;
    syncAI();
  };
  const aiLabel = (r) =>
    (r.siglip
      ? " · 다중 유형 · SigLIP 웹"
      : r.multiLabel
        ? " · 다중 유형"
        : "") +
    (r.semantic ? " · 이미지·텍스트 비교" : "") +
    (r.focus ? " · 모달 분리·대조 학습" : "") +
    (r.regions ? " · 영역별 분석" : "") +
    (r.intent ? " · 모달 목적·부가 유형 개선" : "") +
    (r.objects ? " · UI 객체·모달 전후 비교" : "") +
    (r.interactions ? " · 상호작용·부가 유형 재학습" : "") +
    (r.learnedOnly ? " · 학습 모델만" : r.verifyAI ? " · AI 교차 확인" : "");
  syncAI();
  function setDraft(r) {
    url.value = cleanUrl(r.url);
    $("#site-address-info").hidden = !redacted(r);
    form.elements.namedItem("device").value = r.device;
    full.checked = !!r.full;
    useAI.checked = !useAI.disabled && r.useAI !== false;
    learnedOnly.checked = !!r.learnedOnly;
    multiLabel.checked = !!r.multiLabel;
    semantic.checked = !!r.semantic;
    focusControl.checked = !!r.focus;
    regions.checked = !!r.regions;
    intent.checked = !!r.intent;
    objects.checked = !!r.objects;
    interactions.checked = !!r.interactions;
    if (r.siglip) siglip.checked = true;
    else regular.checked = true;
    verifyAI.checked = !!r.verifyAI;
    syncAI();
    expect.value = r.result?.assertion?.text ?? r.expectText ?? "";
    dirty = false;
    url.setCustomValidity("");
  }
  form.oninput = (e) => {
    if (e.target === url) $("#site-address-info").hidden = true;
    dirty = true;
    warn();
    url.setCustomValidity("");
  };
  toggle.onchange = () => {
    $("#site-local-info").hidden = !toggle.checked;
    url.setCustomValidity("");
  };
  function normalizeAddress() {
    const str = url.value.trim();
    if (!str || str.includes("://")) return;
    if (/^(?:127\.0\.0\.1|localhost):\d+(?:\/|$)/i.test(str))
      url.value = "http://" + str;
    else if (/^[^\s\/:@]+\.[^\s\/:@]+(?:\/|$)/u.test(str))
      url.value = "https://" + str;
  }
  url.onblur = normalizeAddress;
  url.onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing) normalizeAddress();
  };
  go("#site-help", () =>
    pop(
      '<div class="row"><h2>검사 안내</h2><button class="icon" data-do="cancel" aria-label="닫기">' +
        icon("X") +
        "</button></div>" +
        "<p>공개 HTTP·HTTPS 주소나 이 Mac에서 개발 중인 웹 주소를 입력하세요. 로그인 정보나 토큰이 포함된 주소는 사용하지 마세요.</p>" +
        "<h3>무엇을 확인하나요?</h3><p>Playwright가 별도 브라우저에서 DOM 구조와 탭 이동을 확인합니다. 확인할 문구를 입력하면 보이는 요소에 해당 텍스트가 포함됐는지 검사합니다. 전송 요청을 제한하므로 로그인이나 제출이 필요한 페이지는 일부 기능이 동작하지 않을 수 있습니다.</p>" +
        "<h3>측정과 추정</h3><p>Lighthouse는 로딩 성능과 접근성 등을 실험 환경에서 측정합니다. AI 유형 추정을 켜면 로컬에서 화면의 주된 용도를 분류합니다. 두 옵션을 모두 끄면 브라우저 검사만 실행합니다. 캡처를 라이브러리에 추가한 뒤 이미지 AI 분석도 실행할 수 있습니다.</p>" +
        "<h3>유사 화면</h3><p>학습 모델이 있으면 기존 화면에서 검사 대상과 비슷한 화면을 최대 세 장 찾습니다. 결과에서 ‘유사 화면’을 펼치고 이미지를 누르면 크게 볼 수 있습니다. 유사도가 높아도 화면의 용도가 다를 수 있습니다.</p>" +
        "<h3>학습 모델만</h3><p>학습 모델이 설치돼 있고 AI 유형 추정을 켰을 때 선택할 수 있습니다. Qwen과 교차 확인을 건너뛰고 학습 모델만으로 분류합니다. 유사 화면도 확인할 수 있습니다.</p>" +
        "<h3>다중 유형</h3><p>한 화면에 여러 기능이 있으면 ‘다중 유형’을 선택하세요. 별도 모델이 주된 용도를 대표 유형으로, 근거가 충분한 다른 용도를 부가 유형으로 최대 2개 표시합니다. ‘학습 모델만’과 함께 쓸 수 있으며 AI 교차 확인은 꺼집니다. ‘SigLIP 웹’을 선택하면 웹 화면으로 학습한 모델이 글자와 구조에 이미지 특징을 더해 분류합니다. ‘이미지·텍스트 비교’는 화면과 유형별 설명의 유사도를 계산합니다. ‘모달 분리·대조 학습’은 배경 조작을 막는 창을 찾아 배경과 따로 분류합니다. 모델이 과거에 혼동한 유형을 구별하도록 학습했고, 부가 유형별로 별도의 기준을 씁니다. 이 Mac에 설치된 모델만 표시합니다. 대표 유형을 수정하면 기존 개인화 모델의 학습 자료로만 저장됩니다.</p>" +
        "<h3>영역별 분석과 검토 추천</h3><p>‘모달 분리·대조 학습’을 켠 뒤 ‘영역별 분석’을 선택하면 본문과 iframe, Shadow DOM 등에서 찾은 영역별 위치와 유형을 확인할 수 있습니다. 영역 이름을 누르면 캡처에 위치를 표시합니다. 판단이 어려운 화면은 ‘검토 추천’에 불확실성이 높은 순으로 나타납니다. 점수가 높아도 판정이 맞을 수 있습니다. 대표 유형이 맞으면 ‘확인 완료’를 눌러 검토 목록에서 제외하세요. 학습 자료는 추가되지 않습니다. 검사 기록에서 ‘확인 철회’를 누르면 검토 대상으로 돌아갑니다. 틀린 경우에는 ‘대표 유형 수정’을 누르세요. 유형을 저장하면 확인 상태가 해제되고, 수정을 철회하면 검토 대상으로 돌아갑니다.</p>" +
        "<h3>모달 목적·부가 유형 개선</h3><p>‘영역별 분석’을 켜면 선택할 수 있습니다. 예를 들어 쿠키를 허용하거나 거부하는 창과 쿠키 항목별로 권한을 조정하는 창을 구별합니다. 활성 모달이 있으면 그 안에서 가능한 작업을 기준으로 판정합니다. 화면의 대표 유형과 모달의 목적을 따로 표시합니다. 학습에는 모달과 같은 행동을 수행하는 일반 화면 및 부가 유형을 다시 검토한 자료도 사용합니다. 행동 목적 예시와 학습 화면은 일부 겹칩니다. 목적 판정 점수는 모델의 판단을 비교하는 참고값이며, 정답일 확률을 뜻하지 않습니다.</p>" +
        "<h3>상호작용·부가 유형 재학습 (실험)</h3><p>‘UI 객체·모달 전후 비교’를 켜면 선택할 수 있습니다. Playwright가 캡처 후 네트워크 연결을 끊은 화면에서 클릭이나 입력 없이 포커스와 마우스를 옮깁니다. 접힌 내용은 스크립트가 없는 복사본에서만 펼쳐 봅니다. 실제 사용자 시연은 모델을 학습하는 데 사용합니다. 검토 후보는 최종 분류와 별도로 표시됩니다.</p><p>직접 만든 웹 도구에서 시연하려면 <code>./record-action http://127.0.0.1:3000 --task 도구</code>를 실행하세요. 같은 주소의 시연 기록은 <code>./record-action http://127.0.0.1:3000 --forget</code>으로 삭제할 수 있습니다. 저장 내용은 <code>./record-action http://127.0.0.1:3000 --list</code>로 확인하세요. 내 시연 기반 추천은 자동 반영되지 않습니다.</p>" +
        "<h3>UI 객체·모달 전후 비교 (실험)</h3><p>‘모달 목적·부가 유형 개선’을 켜면 선택할 수 있습니다. ‘객체 위치와 점수 보기’를 펼치고 버튼, 입력란 등의 항목을 선택하면 화면에서 위치가 강조됩니다. 점수는 해당 객체의 판정에 대한 참고값입니다. 모달이 열리기 전 화면을 확보하고 비교할 수 있는 경우에만 배경과 전경의 변화를 표시합니다.</p>" +
        "<h3>유형 수정과 재학습</h3><p>화면을 잘못 분류했다면 검사 결과에서 ‘유형 수정’을 눌러 올바른 유형을 저장하세요. ‘학습 관리’에서 재학습을 누르면 Optuna가 여러 설정을 비교합니다. 후보를 고를 때 자동 분류의 유형별 평균 재현율을 40%, 정확도를 30% 반영합니다. 학습 모델 단독 분류에서는 같은 두 지표를 각각 20%, 10% 반영합니다. 특정 유형에 수정이 몰릴 때는 가중치로 영향을 조절합니다. 그다음 탐색에 쓰지 않은 고정 화면으로 기존 모델과 후보를 비교합니다. 자동 분류와 학습 모델 단독 분류 중 하나라도 기준과 일치한 화면 수가 줄면 기존 모델을 유지합니다. MLflow 실험 이력에서 결과를 확인할 수 있습니다. 기본 모델로 복원해도 저장한 수정과 이전 검사 결과는 그대로 남습니다.</p>" +
        "<h3>학습할 때의 교차 검증</h3><p>도메인이 겹치지 않게 화면을 다섯 묶음으로 나눕니다. 네 묶음으로 학습하고 나머지로 평가하는 과정을 다섯 번 반복합니다. 자동 분류에서는 학습 모델의 상위 두 점수 차가 0.15 이상이면 Qwen을 생략합니다. 그보다 작으면 두 점수가 가까울수록 Qwen 응답을 더 크게 반영합니다.</p>" +
        "<h3>AI 교차 확인</h3><p>Qwen이 두 가지 방식으로 분류합니다. 기본 결과에는 첫 번째 Qwen 분류를 사용합니다. 재학습한 모델의 예측은 참고용으로만 표시합니다. 두 Qwen 결과가 다르면 ‘검토 필요’로 표시합니다. 두 결과가 같아도 실제 주된 작업과 맞는지 확인하세요. 단계별 소요 시간에는 두 번의 AI 처리 시간이 합산됩니다.</p>" +
        "<h3>저장 범위</h3><p>화면 캡처와 결과는 로컬에 저장됩니다. 외부 페이지를 여는 동안 해당 사이트와 리소스 서버로 요청이 전송됩니다. 공유 전 결과에 민감한 내용이 없는지 살펴보세요.</p>",
    ),
  );
  form.onsubmit = async (e) => {
    e.preventDefault();
    if (!ready || sending) return;
    const str = url.value.trim();
    let address;
    try {
      address = new URL(str);
    } catch {}
    if (!address || !cleanUrl(str)) {
      url.setCustomValidity(
        "사용자 정보가 없는 HTTP 또는 HTTPS 주소를 입력하세요.",
      );
      url.reportValidity();
      return;
    }
    if (local(address) && (!toggle.checked || !address.port)) {
      warn("로컬 주소 허용을 선택하고 개발 서버의 포트를 입력하세요.");
      if (!toggle.checked) toggle.focus();
      else url.focus();
      return;
    }
    const payload = {
      url: str,
      device: selectedDevice(),
      full: full.checked,
      useAI: useAI.checked && !useAI.disabled,
      verifyAI: verifyAI.checked && !verifyAI.disabled,
      ...(multiLabel.checked && !multiLabel.disabled
        ? {
            multiLabel: true,
            ...(siglip.checked ? { siglip: true } : {}),
            ...(semantic.checked && !semantic.disabled
              ? { semantic: true }
              : {}),
            ...(focusControl.checked && !focusControl.disabled
              ? { focus: true }
              : {}),
            ...(regions.checked && !regions.disabled ? { regions: true } : {}),
            ...(intent.checked && !intent.disabled ? { intent: true } : {}),
            ...(objects.checked && !objects.disabled ? { objects: true } : {}),
            ...(interactions.checked && !interactions.disabled
              ? { interactions: true }
              : {}),
          }
        : {}),
      ...(learnedOnly.checked && !learnedOnly.disabled
        ? { learnedOnly: true }
        : {}),
      allowLocal: toggle.checked && local(address),
      expectText: expect.value.trim(),
    };
    warn();
    sending = true;
    updateReady();
    try {
      const result = await api(path, payload);
      if (!visible) return;
      if (url.value.trim() === str) {
        url.value = cleanUrl(str);
        $("#site-address-info").hidden = !(address.search || address.hash);
      }
      dirty = true; // Keep this draft even though the queue response can omit assertions.
      await refresh(result.id);
    } catch (err) {
      reportError(err);
    } finally {
      sending = false;
      updateReady();
    }
  };
  function outline() {
    const specs = [
      [
        "CodeXml",
        "DOM 구조",
        "문서 제목과 언어, 제목 요소 수, 이미지 alt 속성 누락과 가로 넘침을 확인합니다.",
      ],
      [
        "MousePointerClick",
        "Playwright",
        "탭으로 이동한 순서와 포커스 표시, 오류와 지정 문구의 노출 여부를 확인합니다.",
      ],
      [
        "ChartNoAxesCombined",
        "Lighthouse",
        "페이지가 표시되는 시간과 접근성, 검색 최적화 점수를 확인합니다.",
      ],
    ];
    return (
      '<div class="wc-guide"><h2>첫 웹 검사</h2><p>확인할 페이지의 주소를 입력하세요. 페이지를 새로 열어 검사하고 이 Mac에 결과를 저장합니다.</p><div class="wc-guide-rows">' +
      specs
        .map(
          ([i, l, t]) =>
            "<div>" +
            icon(i) +
            "<div><strong>" +
            l +
            "</strong><p>" +
            t +
            "</p></div></div>",
        )
        .join("") +
      "</div></div>"
    );
  }
  async function selectForReview(id) {
    dirty = false;
    warn();
    await refresh(id);
    if (!visible) return;
    if (current?.id !== id || !finished(current))
      return warn("해당 검사 기록을 찾을 수 없습니다.");
    setDraft(current);
    $("#site-correct")?.focus();
  }

  function reviewQueue(queue) {
    const host = $("#site-review-queue");
    const byId = new Map(runs.map((run) => [run.id, run]));
    const items = Array.isArray(queue)
      ? queue
          .filter(
            (entry) =>
              Number.isInteger(entry?.id) &&
              byId.get(entry.id)?.status === "done" &&
              Number.isFinite(entry.uncertainty) &&
              entry.uncertainty >= 0 &&
              entry.uncertainty <= 1,
          )
          .sort((a, b) => b.uncertainty - a.uncertainty)
      : [];
    host.hidden = !items.length;
    if (!items.length) host.open = false;
    const key = JSON.stringify(items);
    if (host.dataset.key === key) return;
    host.dataset.key = key;
    host.querySelector("summary").textContent =
      "검토 추천 · " + val(items.length) + "건";
    host.querySelector("ol").innerHTML = items
      .map(
        ({ id, uncertainty }) =>
          `<li><button type="button" data-review="${id}"><span>#${id} · ${h(printable(byId.get(id).url))}</span><small>불확실성 ${val(uncertainty)}</small></button></li>`,
      )
      .join("");
    for (const button of host.querySelectorAll("[data-review]"))
      button.onclick = () => selectForReview(Number(button.dataset.review));
  }

  function picker(r) {
    const historyKey = JSON.stringify([
      r.id,
      r.status,
      runs.map((x) => [x.id, x.status]),
    ]);
    if (indexKey !== historyKey) {
      closeChoice();
      indexKey = historyKey;
      const select = $(".wc-picker");
      select.innerHTML =
        '<select id="site-history" aria-label="검사 기록">' +
        runs
          .map(
            (x) =>
              '<option value="' +
              Number(x.id) +
              '" ' +
              (r.id === x.id ? "selected" : "") +
              ">#" +
              Number(x.id) +
              " · " +
              h(printable(x.url)) +
              " · " +
              device(x) +
              " · " +
              date(x.created) +
              " · " +
              displayStatus(x.status) +
              aiLabel(x) +
              "</option>",
          )
          .join("") +
        "</select>";
      enhanceChoices(select);
      $("#site-history").onchange = async (e) => {
        dirty = false;
        warn();
        await refresh(Number(e.target.value));
        $("#site-history-button")?.focus({ preventScroll: true });
      };
      $(".wc-commands").innerHTML = pending(r)
        ? command("cancel", "X", "검사 취소")
        : command("rerun", "RefreshCw", "다시 검사") +
          (finished(r)
            ? command("compare", "Columns2", "비교") +
              command("export", "Download", "JSON 저장")
            : "") +
          command("delete", "Trash2", "삭제", "icon danger");
      go("#site-cancel", async () => {
        const btn = $("#site-cancel");
        btn.disabled = true;
        try {
          await api(item(r.id) + "/cancel", {});
          if (visible && current?.id === r.id) await refresh(r.id);
        } catch (err) {
          reportError(err);
        } finally {
          btn.disabled = false;
        }
      });
      go("#site-rerun", () => {
        const target = cleanUrl(r.url);
        if (!target) return warn("주소를 다시 입력해 주세요.");
        setDraft(r);
        if (r.interactions && !interactions.checked)
          return warn(
            "상호작용·부가 유형 재학습 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.objects && !objects.checked)
          return warn(
            "UI 객체·모달 전후 비교 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.intent && !intent.checked)
          return warn(
            "모달 목적·부가 유형 개선 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.regions && !regions.checked)
          return warn(
            "영역별 분석 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.focus && !focusControl.checked)
          return warn(
            "모달 분리·대조 학습 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.semantic && !semantic.checked)
          return warn(
            "이미지·텍스트 비교 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.siglip && !siglip.checked)
          return warn(
            "SigLIP 웹 모델을 사용할 수 없습니다. 설치 상태를 확인하거나 다른 모델을 선택해 새로 검사하세요.",
          );
        if (r.multiLabel && !multiLabel.checked)
          return warn(
            "다중 유형 모델을 사용할 수 없습니다. 검사 옵션과 모델 파일을 확인하세요.",
          );
        if (r.learnedOnly && !learnedOnly.checked)
          return warn(
            "학습 모델을 사용할 수 없습니다. 검사 옵션과 모델 파일을 확인하세요. 설치에 문제가 있다면 Framepick 폴더에서 ./setup.sh를 실행한 뒤 앱을 다시 여세요.",
          );
        if (redacted(r)) {
          url.focus();
          url.select();
          return;
        }
        if (local(new URL(target)) && !toggle.checked) {
          warn("로컬 주소 허용을 선택한 뒤 검사 시작을 누르세요.");
          toggle.focus();
          return;
        }
        form.requestSubmit();
      });
      go("#site-delete", () =>
        ask(
          "검사 기록 삭제",
          (r.correction
            ? "선택한 기록과 캡처, 저장한 유형 수정이 삭제됩니다."
            : "선택한 기록과 캡처가 삭제됩니다.") +
            " 라이브러리에 추가한 화면은 유지됩니다." +
            (r.correction?.applied
              ? " 이 기록이 학습에 사용되어 기본 모델로 돌아갑니다. 다른 수정은 반영 대기로 남습니다."
              : ""),
          async () => {
            await api(item(r.id) + "/delete", {});
            if (visible) {
              warn();
              if (current?.id === r.id && url.value === cleanUrl(r.url)) {
                dirty = false;
                url.value = expect.value = "";
                $("#site-address-info").hidden = true;
              }
              await refresh(current?.id === r.id ? 0 : current?.id);
            }
          },
        ),
      );
      go("#site-export", () => save(r));
      go("#site-compare", () => compare(r));
      updateReady();
    }
    historyBar.hidden = false;
  }
  function showProgress(r) {
    const status = displayStatus(r.status);
    if (!$("#site-stage"))
      out.innerHTML =
        '<div class="wc-progress" role="status">' +
        icon("LoaderCircle") +
        '<div><strong id="site-stage"></strong><p id="site-working"></p></div></div>';
    const stage = r.stage && r.stage !== status ? r.stage : status;
    if ($("#site-stage").textContent !== stage)
      $("#site-stage").textContent = stage;
    $("#site-working").textContent =
      printable(r.url) +
      " · " +
      device(r) +
      " · " +
      (r.full ? "Lighthouse 포함" : "기본 검사") +
      aiLabel(r) +
      " · 다른 화면으로 이동해도 계속됩니다.";
  }
  async function refresh(id, reloadDetail = false) {
    if (!visible) return;
    clearTimeout(timer);
    const ticket = ++revision;
    const latest = () => visible && revision === ticket;
    try {
      const list = await api(path);
      if (!latest()) return;
      ready = list.ready;
      learningReady = list.learningReady === true;
      multiReady = list.multiReady === true;
      multiCount = list.multiCount;
      siglipReady = list.siglipReady === true;
      siglipCount = list.siglipCount;
      semanticReady = list.semanticReady === true;
      semanticCount = list.semanticCount;
      focusReady = list.focusReady === true;
      focusCount = list.focusCount;
      regionsReady = list.regionsReady === true;
      regionsCount = list.regionsCount;
      intentReady = list.intentReady === true;
      intentCount = list.intentCount;
      objectsReady = list.objectsReady === true;
      objectsCount = list.objectsCount;
      interactionsReady = list.interactionsReady === true;
      interactionsCount = list.interactionsCount;
      qwenReady = list.qwenReady !== false;
      useAI.disabled = list.aiReady === false;
      if (useAI.disabled) useAI.checked = false;
      syncAI();
      useAI.parentElement.title = useAI.disabled
        ? "사용 가능한 로컬 분류 모델이 없습니다."
        : "화면 유형을 추정하고 학습 모델이 있으면 유사한 화면을 찾습니다.";
      $("#site-config").textContent = ready
        ? ""
        : list.message || "웹 검사 도구의 설치 상태를 확인해 주세요.";
      $("#site-config").hidden = !!ready;
      updateReady();
      runs = list.runs;
      reviewQueue(list.reviewQueue);
      const target = id ?? locationId() ?? current?.id;
      const selected = runs.find((row) => row.id === target) ?? runs[0];
      if (!selected) {
        if (reconnecting) warn();
        recordId(0);
        indexKey = "";
        current = null;
        historyBar.hidden = true;
        out.innerHTML = outline();
        loaded = true;
        return;
      }
      const same = selected.id === current?.id;
      const r =
        !reloadDetail && finished(current) && same && selected.status === "done"
          ? current
          : await api(item(selected.id));
      if (!latest()) return;
      const unchanged = r === current;
      if (!same) tab = "issues";
      if (!dirty && (!same || !loaded || (!pending(r) && pending(current))))
        setDraft(r);
      current = r;
      loaded = true;
      recordId(r.id);
      picker(r);
      if (!unchanged) {
        if (pending(r)) showProgress(r);
        else if (finished(r)) showResults(r);
        else
          out.innerHTML =
            '<div class="wc-message" role="status">' +
            icon("CircleAlert") +
            "<div><h2>" +
            displayStatus(r.status) +
            "</h2><p>" +
            h(r.error || "검사를 중지했습니다.") +
            "</p></div></div>";
      }
      if (reconnecting) warn();
      if (runs.some(pending)) schedule();
    } catch (err) {
      if (!latest()) return;
      if (!loaded) out.innerHTML = "";
      reportError(err);
      reconnecting = true;
      indexKey = "";
      schedule(3500);
    }
  }

  function lines(pairs) {
    return (
      '<dl class="wc-lines">' +
      pairs
        .map(
          ([key, value]) =>
            "<div><dt>" + h(key) + "</dt><dd>" + h(value) + "</dd></div>",
        )
        .join("") +
      "</dl>"
    );
  }
  function dialogHeader(text) {
    return (
      '<div class="row"><h2>' +
      h(text) +
      '</h2><button class="icon" data-do="cancel" aria-label="닫기">' +
      icon("X") +
      "</button></div>"
    );
  }

  const unlearnWarning =
    "반영한 수정을 변경하거나 철회하면 즉시 기본 모델로 돌아갑니다. 다른 수정은 반영 대기로 남습니다.";
  const multiCorrectionNote =
    "대표 유형의 수정은 기존 개인화 모델에만 반영됩니다. 다중 유형 모델과 부가 유형은 바뀌지 않습니다.";
  function secondary(run) {
    if (!run.multiLabel || !Array.isArray(run.result.categories)) return [];
    return [
      ...new Set(
        run.result.categories.filter(
          (name) =>
            typeof name === "string" && name && name !== run.result.category,
        ),
      ),
    ].slice(0, 2);
  }
  function textMatches(run) {
    const matches = run.result.learning?.semantic?.matches;
    if (!run.semantic || !Array.isArray(matches)) return [];
    return matches
      .filter(
        (m) =>
          typeof m?.category === "string" &&
          m.category &&
          Number.isFinite(m.similarity) &&
          Math.abs(m.similarity) <= 1,
      )
      .slice(0, 3);
  }
  function semanticResult(run) {
    if (!run.semantic) return "";
    const matches = textMatches(run);
    if (!matches.length)
      return '<p class="wc-warning">이미지·텍스트 비교 결과가 없습니다.</p>';
    const { prompts, weight } = run.result.learning.semantic;
    const count =
      Number.isInteger(prompts) && prompts > 0
        ? " · 설명 " + val(prompts) + "개"
        : "";
    const note =
      weight === 0
        ? "이 검사에서는 유사도를 분류에 반영하지 않았습니다."
        : "가장 유사한 유형과 최종 분류는 다를 수 있습니다.";
    return `<div class="wc-semantic">
      <strong>이미지·텍스트 비교${count}</strong>
      <ol>${matches.map((m) => `<li>${h(m.category)} <b>${m.similarity.toFixed(4)}</b></li>`).join("")}</ol>
      <p>화면과 유형별 설명의 평균 코사인 유사도입니다. 분류 확률이 아니며, ${note}</p>
    </div>`;
  }
  function focusSummary(info) {
    if (typeof info?.modal !== "boolean") return "—";
    return info.modal
      ? "활성 모달 · " +
          (info.foreground || "미판정") +
          " / 배경 · " +
          (info.background || "미판정")
      : "활성 모달 없음";
  }
  function focusResult(run) {
    if (!run.focus) return "";
    const info = run.result.learning?.focus;
    if (typeof info?.modal !== "boolean")
      return '<p class="wc-warning">모달 분리·대조 학습 결과가 없습니다.</p>';
    const rows = Array.isArray(info.secondary)
      ? info.secondary.filter(
          (r) =>
            typeof r?.category === "string" &&
            r.category &&
            Number.isFinite(r.score) &&
            Number.isFinite(r.threshold),
        )
      : [];
    const heading = focusSummary(info);
    return `<div class="wc-focus">
      <strong>${h(heading)}</strong>
      ${info.reason && info.reason !== heading ? "<p>" + h(info.reason) + "</p>" : ""}
      ${
        rows.length
          ? `<details><summary>부가 유형별 점수와 기준 보기</summary>
        <p>점수는 분류 확률과 다릅니다. 각 유형의 점수를 해당 기준과 비교하세요.</p>
        <table aria-label="부가 유형별 점수와 기준"><thead><tr><th>유형</th><th>점수</th><th>기준</th></tr></thead>
        <tbody>${rows.map((r) => '<tr><th scope="row">' + h(r.category) + "</th><td>" + val(r.score) + "</td><td>" + val(r.threshold) + "</td></tr>").join("")}</tbody></table>
        </details>`
          : ""
      }
    </div>`;
  }
  function transitionSummary(t) {
    if (!t) return "비교할 자료가 없습니다.";
    if (t.compared && t.available)
      return (
        "이전 배경 · " +
        (t.before || "미판정") +
        " → 모달 · " +
        (t.after || "미판정")
      );
    const messages = {
      unverified: "이전 화면과 같은 페이지인지 확인하지 못했습니다.",
      missing: "이전 화면이 없습니다.",
      "not-modal": "활성 모달이 없습니다.",
      not_modal: "활성 모달이 없습니다.",
      invalid: "비교에 필요한 정보가 올바르지 않습니다.",
      no_modal: "활성 모달이 없습니다.",
      already_modal: "첫 화면부터 모달이 열려 있었습니다.",
      insufficient_content: "이전 화면에 내용이 충분하지 않습니다.",
      low_detail: "화면의 세부 요소를 구분하기 어렵습니다.",
      obscured: "비교에 필요한 부분이 가려져 있습니다.",
      frame_changed: "프레임이 변경되었습니다.",
      response_error: "페이지 응답에 문제가 있습니다.",
      invalid_final: "최종 화면을 확인하지 못했습니다.",
      layout_changed: "화면 구성이 달라졌습니다.",
      url_changed: "페이지 주소가 변경되었습니다.",
      timing: "캡처 간격이 비교 조건과 맞지 않습니다.",
      unchanged: "두 캡처 간에 변화가 없습니다.",
      unavailable: "비교할 자료가 없습니다.",
    };
    return Object.hasOwn(messages, t.reason)
      ? messages[t.reason]
      : "비교 조건을 충족하지 못했습니다.";
  }
  function objectRows(info) {
    if (!Array.isArray(info?.items)) return [];
    return info.items.filter(
      (row) =>
        Array.isArray(row?.box) &&
        row.box.length === 4 &&
        row.box.every((x) => Number.isFinite(x) && x >= 0 && x <= 1) &&
        row.box[2] > 0 &&
        row.box[3] > 0 &&
        Number.isFinite(row.score) &&
        row.score >= 0 &&
        row.score <= 1,
    );
  }
  const roleNames = {
    button: "버튼",
    link: "링크",
    input: "입력란",
    toggle: "토글",
    image: "이미지",
    card: "카드",
    list: "목록",
    heading: "제목",
    navigation: "탐색 메뉴",
    other: "기타",
  };
  const eventNames = {
    focus: "포커스 이동",
    hover: "마우스 올리기",
    details: "상세 내용 펼치기",
  };
  const scopeNames = {
    nav: "탐색 메뉴",
    dialog: "대화상자",
    form: "양식",
    main: "본문",
    header: "머리말",
    footer: "바닥글",
    aside: "사이드바",
    body: "문서",
  };
  const originNames = { page: "연결을 끊은 원본", replica: "복사본" };
  const knownLabel = (dict, value, unknown = "기타") =>
    typeof value === "string" && Object.hasOwn(dict, value)
      ? dict[value]
      : unknown;
  function interactionRows(info) {
    if (!Array.isArray(info?.items)) return [];
    return info.items.filter(
      (r) =>
        r && typeof r.event === "string" && Object.hasOwn(eventNames, r.event),
    );
  }
  function interactionSummary(info) {
    if (!Array.isArray(info?.items)) return "—";
    const rows = interactionRows(info);
    return (
      "Playwright 탐색 " +
      val(rows.length) +
      "건 · 변화 " +
      val(rows.filter((x) => x.delta?.changed === true).length) +
      "건" +
      (Number.isFinite(info.ms) ? " · " + time(info.ms) : "")
    );
  }
  function interactionChange({ delta: d, restored }) {
    if (!d) return "변화 확인 불가";
    const desc = [];
    if (d.focus === 1) desc.push("포커스 획득");
    else if (d.focus === -1) desc.push("포커스 해제");
    if (d.expanded === 1) desc.push("펼쳐짐");
    else if (d.expanded === -1) desc.push("접힘");
    if (d.style) desc.push("스타일 변경");
    if (Number.isInteger(d.revealed) && d.revealed > 0)
      desc.push(val(d.revealed) + "개 나타남");
    if (Number.isInteger(d.hidden) && d.hidden > 0)
      desc.push(val(d.hidden) + "개 숨김");
    if (!desc.length) desc.push(d.changed ? "변화 감지" : "관찰된 변화 없음");
    if (restored === false) desc.push("원상 복구 미확인");
    return desc.join(" · ");
  }
  function relationEvidence(r) {
    if (!r || typeof r.description !== "string") return "";
    const metrics = [];
    for (const [key, label, unit] of [
      ["nearResults", "결과 영역 주변의 조작 요소", "개"],
      ["responseEvents", "반응 관찰", "건"],
      ["resultChanges", "결과 영역 변화", "건"],
    ]) {
      const n = r[key];
      if (Number.isInteger(n) && n >= 0 && n <= 1024)
        metrics.push(label + " " + n + unit);
    }
    const change =
      r.changed === true &&
      typeof r.previous === "string" &&
      typeof r.final === "string"
        ? "<p>대표 유형을 " +
          h(r.previous) +
          "에서 <strong>" +
          h(r.final) +
          "</strong> 유형으로 조정했습니다.</p>"
        : "";
    const fallback =
      r.retainedReview === true
        ? "<p>두 모델의 판정이 일치했지만 첫 판정이 불확실해 Qwen으로 다시 확인했습니다.</p>"
        : r.skippedQwen === true
          ? "<p>영역 모델의 판정 기준을 충족해 Qwen 호출을 생략했습니다.</p>"
          : "";
    return `<div class="wc-task"><p>영역과 조작으로 추정한 작업 · <strong>${h(r.description)}</strong></p>
      ${change}${metrics.length ? "<p>" + metrics.join(" · ") + "</p>" : ""}
      <p><small>가까운 요소를 함께 분석했습니다. 화면 변화만으로 작업 완료 여부는 알 수 없습니다.</small></p>${fallback}</div>`;
  }
  function taskEvidence(info) {
    const task = info.fieldGroups?.purpose;
    const e = task?.observation;
    const setting = info.settings;
    if (!task || !setting || typeof task.description !== "string") return "";
    const prior = Number.isFinite(task.beforeChoice)
      ? task.beforeChoice
      : Number.isFinite(task.beforeOperation)
        ? task.beforeOperation
        : task.previous;
    const pending =
      setting.candidate !== true &&
      Array.isArray(info.reviewCandidates) &&
      info.reviewCandidates.includes("설정");
    const omitted =
      Number.isFinite(prior) &&
      prior >= setting.threshold &&
      setting.score < setting.threshold &&
      !setting.candidate;
    const positive =
      setting.candidate === true &&
      (Number.isFinite(task.beforeChoice) ? task.beforeChoice : task.previous) <
        setting.threshold;
    if (!e && !omitted && !setting.candidate && !pending) return "";
    const deltas = [];
    if (e?.panel) deltas.push("접혀 있던 영역이 열림");
    else if (e?.expanded) deltas.push("선택 영역이 펼쳐짐");
    if (e?.selected) deltas.push("선택 상태가 바뀜");
    if (e?.removed) deltas.push("조작한 요소가 사라짐");
    for (const [key, title] of [
      ["controls", "조작 요소"],
      ["options", "선택 항목"],
      ["links", "링크"],
      ["results", "목록·본문 요소"],
      ["rows", "하위 요소"],
    ]) {
      const n = e?.[key];
      if (
        Number.isInteger(n) &&
        n &&
        Math.abs(n) <= 100 &&
        (key !== "rows" || !deltas.length)
      )
        deltas.push(
          title +
            " " +
            Math.abs(n) +
            "개" +
            (n > 0 ? "가 나타남" : "가 사라짐"),
        );
    }
    if (!deltas.length && e?.marker) deltas.push("표시 상태가 바뀜");
    const explanation = pending
      ? "설정 판정을 보류하고 추가 검토 목록에 남겼습니다."
      : omitted
        ? "별도 설정 후보에서 제외했습니다."
        : positive
          ? "설정 후보로 추가했습니다."
          : "기존 후보 판정을 유지했습니다.";
    return `<div class="wc-task"><p>${info.relations ? "입력 영역만 본 추정" : "추정 작업"} · <strong>${h(task.description)}</strong><br><small>${explanation}</small></p>
      ${e ? "<p>연결 차단 후 관찰 · " + (deltas.join(" · ") || "뚜렷한 변화 없음") + "<br><small>임시 화면에서 한 항목만 시험했습니다. 서버 처리 결과는 확인할 수 없습니다.</small></p>" : ""}
    </div>`;
  }
  function interactionResult(run) {
    if (!run.interactions) return "";
    const info = run.result.learning?.interactions;
    if (!Array.isArray(info?.items))
      return '<p class="wc-warning">상호작용 분석 결과가 없습니다.</p>';
    const rows = interactionRows(info);
    const candidates = Array.isArray(info.reviewCandidates)
      ? info.reviewCandidates
          .filter((x) => typeof x === "string" && x)
          .slice(0, 2)
      : [];
    const setting = info.settings;
    const showSetting =
      (setting?.candidate === true || candidates.includes("설정")) &&
      [setting?.score, setting?.threshold].every(
        (v) => Number.isFinite(v) && v >= 0 && v <= 1,
      );
    const facets = Array.isArray(info.fieldGroups?.facets)
      ? info.fieldGroups.facets
          .filter((v) => typeof v === "string")
          .slice(0, 13)
      : [];
    const choice = info.fieldGroups?.choices;
    const choiceNote =
      Number.isInteger(choice?.groups) &&
      Number.isInteger(choice?.options) &&
      choice.groups > 0 &&
      choice.options >= choice.groups * 2 &&
      choice.options <= 96
        ? "<p>단일 선택 항목 " +
          choice.groups +
          "개 · 선택지 " +
          choice.options +
          "개</p>" +
          (info.fieldGroups?.choiceAnalysis?.groups === choice.groups &&
          info.fieldGroups.choiceAnalysis.options === choice.options
            ? "<p>같은 묶음에서 하나만 고를 수 있는 선택지는 한 조건으로 계산했습니다.</p>"
            : "")
        : "";
    const pending = info.fieldGroups?.unverified;
    const possible = [
      ["collapsed", "접이식 영역"],
      ["focusable", "포커스 이동이 가능한 항목"],
      ["pointer", "포인터가 바뀌는 항목"],
    ].flatMap(([key, name]) => {
      const count = pending?.[key];
      return Number.isInteger(count) && count > 0 && count <= 48
        ? [name + " " + count + "개"]
        : [];
    });
    const operations = { CLICK: "클릭", TYPE: "입력", SELECT: "선택" };
    const personal = Array.isArray(info.personalSuggestions)
      ? info.personalSuggestions
          .filter(
            (x) =>
              typeof x?.category === "string" &&
              x.category &&
              Number.isFinite(x.score) &&
              x.score >= 0 &&
              x.score <= 1,
          )
          .map((x) => h(x.category) + " " + x.score.toFixed(3))
      : [];
    const controls = rows
      .map((row, index) => {
        const origin = knownLabel(
          originNames,
          row.origin,
          info.mode === "offline-replay" ? "복사본" : "출처 미확인",
        );
        const task =
          typeof row.task === "string" &&
          row.task &&
          Number.isFinite(row.score) &&
          row.score >= 0 &&
          row.score <= 1
            ? "예상 작업 · " + h(row.task) + " " + row.score.toFixed(3)
            : "작업 미판정";
        const expectations = [task];
        if (
          typeof row.operation === "string" &&
          Object.hasOwn(operations, row.operation)
        )
          expectations.push("예상 조작 · " + operations[row.operation]);
        if (typeof row.next === "string" && row.next)
          expectations.push("예상 다음 화면 · " + h(row.next));
        return `<button type="button" data-interaction="${index}" aria-pressed="false"><span>${index + 1}. ${knownLabel(eventNames, row.event)} · ${knownLabel(scopeNames, row.scope)}의 ${knownLabel(roleNames, row.role)}</span><small>${origin} · ${interactionChange(row)}</small><small>${expectations.join(" / ")}</small></button>`;
      })
      .join("");
    return `<div class="wc-interactions">
      <strong>${interactionSummary(info)}</strong>
      <p>공개 화면과 시연 자료로 작업을 추정하고, Playwright로 화면 반응을 확인했습니다.</p>
      <p>새 부가 유형 분류기 · ${info.applied === true ? "적용 · 유형 변경" : info.enabled ? "기존 유형과 일치" : "미적용 · 기존 결과 유지"}${Number.isInteger(info.screens) ? " · 학습 화면 " + val(info.screens) + "장" : ""}</p>
      ${candidates.length ? "<p>검토할 부가 유형 · " + h(candidates.join(" · ")) + "<br><small>현재 화면에서 독립적으로 할 수 있는 작업인지 확인하세요. 자동 분류에는 반영하지 않았습니다.</small></p>" : ""}
      ${relationEvidence(info.relations)}${choiceNote}${taskEvidence(info)}
      ${info.fieldGroups?.truncated === true ? "<p>페이지가 길어 입력 요소 일부가 빠졌을 수 있습니다. 화면에 보이는 보조 영역을 추가로 확인했습니다.</p>" : ""}
      ${possible.length ? "<p>직접 확인할 항목 · " + possible.join(" · ") + "<br><small>같은 모양의 요소를 묶었습니다. 각 항목의 동작은 다를 수 있습니다.</small></p>" : ""}
      ${showSetting ? `<p>필터·환경설정 ${setting.candidate ? "후보" : "판정 보류"} · 점수 ${setting.score.toFixed(4)} / 기준 ${setting.threshold.toFixed(4)}<br><small>같은 화면에서 필터 여러 개나 표시 방식을 직접 바꿀 수 있는지 확인하세요. 이 점수는 정답 확률이 아닙니다.</small></p>` : ""}
      ${showSetting && facets.length ? "<p>화면에서 확인한 항목 · " + h(facets.join(" · ")) + "<br><small>버튼과 필터의 문구 및 위치를 읽었습니다.</small></p>" : ""}
      ${run.result.learning?.stableVote ? "<p>Qwen의 응답에 따라 대표 유형이 달라지지 않아 보조 분석을 생략했습니다.</p>" : ""}
      ${personal.length ? "<p>내 시연 기반 추천" + (Number.isInteger(info.personalCount) ? " (" + val(info.personalCount) + "건)" : "") + " · " + personal.join(" · ") + "<br><small>로컬에 저장한 시연을 참고한 점수입니다. 분류에는 자동 반영되지 않습니다.</small></p>" : ""}
      ${
        controls
          ? `<details><summary>동작 위치와 변화 보기</summary>
      <p>캡처는 조작하기 전 화면입니다. 점수는 모델이 추정한 작업의 참고값입니다. 예상 조작과 다음 화면은 모델의 예측입니다.</p>
      <div class="wc-region-layout"><div class="wc-region-map${run.device === "mobile" ? " wc-region-phone" : ""}">
        <img src="${item(run.id)}/image" alt="자동 탐색 대상의 원래 위치"><i aria-hidden="true"></i>
      </div><div class="wc-region-buttons">${controls}</div></div>
      </details>`
          : info.fieldGroups?.purpose?.observation
            ? ""
            : info.enabled
              ? "<p>탐색한 동작이 없어 화면과 DOM 정보만 사용했습니다.</p>"
              : "<p>탐색한 동작이 없어 화면의 반응을 확인할 수 없습니다. 후보가 있다면 화면과 DOM만으로 추정한 결과입니다.</p>"
      }
    </div>`;
  }
  function bindInteractions(run) {
    const mark = out.querySelector(".wc-interactions .wc-region-map i");
    if (!mark) return;
    const rows = interactionRows(run.result.learning.interactions);
    const buttons = [...out.querySelectorAll("[data-interaction]")];
    const select = (button) => {
      const { box } = rows[Number(button.dataset.interaction)];
      mark.hidden = !(
        Array.isArray(box) &&
        box.length === 4 &&
        box.every((n) => Number.isFinite(n) && n >= 0 && n <= 1) &&
        box[2] > 0 &&
        box[3] > 0
      );
      if (!mark.hidden) {
        const [left, top, width, height] = box.map((x) => x * 100 + "%");
        Object.assign(mark.style, { left, top, width, height });
      }
      for (const b of buttons)
        b.setAttribute("aria-pressed", String(b === button));
    };
    for (const button of buttons) button.onclick = () => select(button);
    select(buttons[0]);
  }
  function objectSummary(info) {
    if (!Array.isArray(info?.items)) return "—";
    return `객체 ${val(objectRows(info).length)}개 · ${transitionSummary(info.transition)}`;
  }
  function objectResult(run) {
    if (!run.objects) return "";
    const info = run.result.learning?.objects;
    if (!Array.isArray(info?.items))
      return '<p class="wc-warning">UI 객체·모달 전후 비교 결과가 없습니다.</p>';
    const rows = objectRows(info);
    const roles = roleNames;
    const t = info.transition;
    const observations = (row) =>
      Array.isArray(row.domRoles)
        ? row.domRoles
            .filter((k) => typeof k === "string" && Object.hasOwn(roles, k))
            .map((k) => roles[k])
        : [];
    const candidates =
      !Array.isArray(run.result.learning?.interactions?.items) &&
      Array.isArray(info.reviewCandidates)
        ? info.reviewCandidates.filter((k) => typeof k === "string").slice(0, 2)
        : [];
    const title = (row, i) =>
      i +
      1 +
      ". " +
      (observations(row).join(" / ") ||
        (Object.hasOwn(roles, row.role) ? roles[row.role] : "기타"));
    const boxes = rows
      .map(
        (row, i) =>
          `<i data-object-box="${i}" data-pos="${row.box.join(",")}" aria-hidden="true"></i>`,
      )
      .join("");
    const list = rows
      .map(
        (row, i) =>
          `<button type="button" data-object="${i}" aria-pressed="false"><span>${title(row, i)}</span><small>${observations(row).length && !observations(row).includes(roles[row.role]) ? "모델 " + (Object.hasOwn(roles, row.role) ? roles[row.role] : "기타") + " · " : ""}점수 ${val(row.score)}</small></button>`,
      )
      .join("");
    return `<div class="wc-objects">
      <strong>UI 객체 ${val(rows.length)}개</strong>
      ${rows.some((r) => observations(r).length) ? "<p>브라우저에서 확인한 역할을 먼저 표시합니다. 모델의 판단이 다르면 점수 옆에 따로 표시합니다.</p>" : ""}
      ${info.contextApplied ? "<small>화면 문구와 구조를 대표 유형 판정에 반영했습니다.</small>" : ""}
      ${candidates.length ? "<p>검토할 부가 유형 · " + h(candidates.join(" · ")) + "<br><small>다시 학습한 모델의 제안입니다. 확정된 분류에는 포함하지 않았습니다.</small></p>" : ""}
      ${
        list
          ? `<details><summary>객체 위치와 점수 보기</summary>
      <div class="wc-region-layout"><div class="wc-region-map${run.device === "mobile" ? " wc-region-phone" : ""}">
        <img src="${item(run.id)}/image" alt="선택한 UI 객체를 강조한 캡처">${boxes}
      </div><div class="wc-region-buttons"><button data-object="all" type="button" aria-pressed="true">전체 객체</button>${list}</div></div>
      </details>`
          : ""
      }
      <div class="wc-transition">
        <strong>모달 전후 비교</strong>
        <p>${h(transitionSummary(t))}</p>
        ${t?.available && Number.isFinite(t.gapMs) && t.gapMs >= 0 ? `<small>캡처 간격 ${time(t.gapMs)}</small>` : ""}
        ${t?.compared && Number.isFinite(t.changed) && t.changed >= 0 && t.changed <= 1 ? `<small>축소한 모달 영역에서 바뀐 픽셀 ${(t.changed * 100).toFixed(1)}%</small>` : ""}
        ${Number.isFinite(t?.ms) ? `<small>전환 분석에 추가로 걸린 시간 ${time(t.ms)}</small>` : ""}
      </div></div>`;
  }
  function bindObjects() {
    const boxes = out.querySelectorAll("[data-object-box]");
    if (!boxes.length) return;
    for (const box of boxes) {
      const [left, top, width, height] = box.dataset.pos
        .split(",")
        .map((x) => Number(x) * 100 + "%");
      Object.assign(box.style, { left, top, width, height });
    }
    const buttons = out.querySelectorAll("[data-object]");
    for (const button of buttons)
      button.onclick = () => {
        const key = button.dataset.object;
        for (const b of buttons)
          b.setAttribute("aria-pressed", String(b === button));
        for (const box of boxes) {
          box.hidden = key !== "all" && box.dataset.objectBox !== key;
          box.classList.toggle("selected", key === box.dataset.objectBox);
        }
      };
  }
  function intentSummary(info) {
    if (typeof info?.modal !== "boolean") return "—";
    if (!info.modal) return "해당 없음";
    const names = {
      acknowledge: "안내 확인",
      consent: "동의·거부",
      preferences: "세부 설정",
      authentication: "로그인·인증",
      input: "정보 입력",
      navigation: "경로 선택",
      other: "기타",
    };
    return Object.hasOwn(names, info.purpose) ? names[info.purpose] : "미판정";
  }
  function intentResult(run) {
    if (!run.intent) return "";
    const info = run.result.learning?.intent;
    if (typeof info?.modal !== "boolean")
      return '<p class="wc-warning">모달 목적·부가 유형 개선 결과가 없습니다.</p>';
    const score = info.confidence;
    return `<div class="wc-intent"><strong>모달 목적 · ${intentSummary(info)}</strong>
      ${info.modal && info.purpose && Number.isFinite(score) && score >= 0 && score <= 1 ? `<span>목적 판정 점수 ${val(score)} / 1</span>` : ""}
      </div>`;
  }
  function regionSummary(info) {
    if (!Array.isArray(info?.items)) return "—";
    return `영역 ${val(info.items.length)}개 · iframe ${val(info.frames)}개 · Shadow DOM ${val(info.shadows)}개`;
  }
  function regionResult(run) {
    if (!run.regions) return "";
    const info = run.result.learning?.regions;
    if (!Array.isArray(info?.items))
      return '<p class="wc-warning">영역별 분석 결과가 없습니다.</p>';
    const names = {
      ...scopeNames,
      frame: "iframe",
      shadow: "Shadow DOM",
    };
    const sources = {
      document: "문서",
      iframe: "iframe",
      shadow: "Shadow DOM",
    };
    const labels = info.items
      .map((row, idx) => {
        const box = row?.box;
        if (
          !Array.isArray(box) ||
          box.length !== 4 ||
          !box.every(Number.isFinite) ||
          box[2] <= 0 ||
          box[3] <= 0
        )
          return "";
        return `<button type="button" data-region="${idx}" aria-pressed="false"><span>${row.primary ? "주 영역 · " : ""}${h(names[row.kind] || "영역")} · ${h(row.category || "미판정")}</span><small>${h(sources[row.source] || "기타")}${Object.entries(
          {
            heading: "제목",
            actions: "버튼",
            fields: "레이블",
            samples: "링크",
          },
        )
          .filter(
            ([k]) => Number.isInteger(row.counts?.[k]) && row.counts[k] > 0,
          )
          .map(([k, v]) => " · " + v + " " + row.counts[k])
          .join("")}</small></button>`;
      })
      .join("");
    return `<div class="wc-regions">
      <strong>영역별 분석</strong>
      <p>${regionSummary(info)}</p>
      ${Number.isFinite(info.uncertainty) ? `<p>${info.review ? "검사 당시 검토 추천 · " : ""}불확실성 ${val(info.uncertainty)} · 1에 가까울수록 판정이 어렵습니다.</p>` : ""}
      ${
        labels
          ? `<details><summary>영역별 위치와 유형 보기</summary>
        <div class="wc-region-layout">
        <div class="wc-region-map${run.device === "mobile" ? " wc-region-phone" : ""}"><img alt="선택한 영역을 강조한 캡처" src="${item(run.id)}/image"><i aria-hidden="true"></i></div>
        <div class="wc-region-buttons">${labels}</div>
        </div></details>`
          : ""
      }
    </div>`;
  }
  function bindRegions(run) {
    const mark = out.querySelector(".wc-regions .wc-region-map i");
    if (!mark) return;
    const buttons = [...out.querySelectorAll("[data-region]")];
    const row = (button) =>
      run.result.learning.regions.items[Number(button.dataset.region)];
    function select(button) {
      const [x, y, w, h] = row(button).box.map(
        (v) => Math.max(0, Math.min(1, v)) * 100 + "%",
      );
      Object.assign(mark.style, { left: x, top: y, width: w, height: h });
      for (const b of buttons)
        b.setAttribute("aria-pressed", String(b === button));
    }
    for (const button of buttons) button.onclick = () => select(button);
    select(buttons.find((button) => row(button).primary) || buttons[0]);
  }
  function multiResults(run) {
    if (!run.multiLabel || !run.result.category)
      return (
        interactionResult(run) +
        objectResult(run) +
        intentResult(run) +
        regionResult(run) +
        focusResult(run) +
        semanticResult(run)
      );
    const extra = secondary(run);
    const detail = Array.isArray(run.result.categories)
      ? extra.join(" · ") || "없음"
      : "분석 실패";
    return `<section class="wc-multi" aria-label="다중 유형 분류">
      <div class="wc-multi-head">
        <p class="wc-type">대표 유형 · <strong>${h(run.result.category)}</strong></p>
        <p class="wc-additional">부가 유형 · ${h(detail)}</p>
        ${correctionActions(run)}
      </div>
      ${run.regions && run.result.learning?.regions?.review === true ? '<p id="site-review-hint" role="status" hidden></p>' : ""}
      <p>${multiCorrectionNote}</p>
      ${interactionResult(run)}
      ${objectResult(run)}
      ${intentResult(run)}
      ${regionResult(run)}
      ${focusResult(run)}
      ${semanticResult(run)}
    </section>`;
  }
  function compareSemantic(prev, run) {
    if (!prev.semantic && !run.semantic) return "";
    const best = (r) => {
      const [m] = textMatches(r);
      return m ? h(m.category) + " · " + m.similarity.toFixed(4) : "—";
    };
    return `<tr><th scope="row">설명 유사도 1위</th><td>${best(prev)}</td><td>${best(run)}</td><td>—</td></tr>`;
  }
  function compareSecondary(prev, run) {
    if (!prev.multiLabel && !run.multiLabel) return "";
    const labels = (r) =>
      r.multiLabel && r.result.category && Array.isArray(r.result.categories)
        ? secondary(r).join(" · ") || "없음"
        : "—";
    const same =
      secondary(prev).sort().join("|") === secondary(run).sort().join("|");
    return `<tr><th scope="row">부가 유형</th><td>${h(labels(prev))}</td><td>${h(labels(run))}</td><td>${labels(prev) === "—" || labels(run) === "—" ? "—" : same ? "일치" : "변경"}</td></tr>`;
  }
  function correctionActions(run) {
    if (!run.result.category) return "";
    return `<div class="wc-correction">
      ${run.regions && run.result.learning?.regions?.review === true ? '<button type="button" id="site-review-confirm" aria-describedby="site-review-hint" hidden></button>' : ""}
      <button type="button" id="site-correct" aria-haspopup="dialog">${icon("Pencil")}${run.multiLabel ? "대표 유형 수정" : "유형 수정"}</button>
      <button type="button" id="site-correction-status" aria-haspopup="dialog" hidden></button>
    </div>`;
  }
  async function toggleReview(run, button) {
    if (button.disabled || run !== current || run.correction) return;
    const confirmed = !run.confirmed;
    const correct = $("#site-correct");
    correct.disabled = button.disabled = true;
    try {
      const response = await api(item(run.id) + "/review", { confirmed });
      if (response.id !== run.id || response.confirmed !== confirmed)
        throw new Error("확인 상태를 저장하지 못했습니다. 다시 시도하세요.");
      if (run === current) {
        run.confirmed = confirmed;
        updateCorrection(run);
      }
      if (visible) await refresh();
    } catch (err) {
      if (visible && run === current) {
        note(err.message, true);
        if (err.status === 409) await refresh(run.id, true);
      }
    } finally {
      correct.disabled = button.disabled = false;
    }
  }
  function updateCorrection(run) {
    const status = $("#site-correction-status");
    if (!status || run !== current) return;
    const confirm = $("#site-review-confirm");
    if (confirm) {
      const hint = $("#site-review-hint");
      confirm.hidden = hint.hidden = !!run.correction;
      confirm.textContent = run.confirmed ? "확인 철회" : "확인 완료";
      hint.textContent = run.confirmed
        ? "확인 완료 · 검토 목록에서 제외했습니다. 학습 자료는 추가되지 않았습니다."
        : "대표 유형이 맞으면 ‘확인 완료’를 누르세요. 학습 자료를 추가하지 않고 검토 목록에서 제외합니다.";
    }
    const c = run.correction || run.duplicateCorrection;
    status.hidden = !c;
    if (!c) return;
    status.dataset.applied = String(c.applied);
    status.textContent =
      (run.correction ? "수정 · " : "같은 캡처 #" + Number(c.id) + " · ") +
      c.category +
      " · " +
      (c.applied ? "반영됨" : "반영 대기");
    status.title = "학습 관리 열기";
    status.setAttribute("aria-label", status.textContent + " · 학습 관리 열기");
  }
  function correctionEditor(run, state) {
    const original = run.result.category;
    const duplicate = run.duplicateCorrection;
    const category = run.correction?.category || duplicate?.category;
    const labels = state.labels
      .map(
        (label) => `<label>
      <input type="radio" name="correction" value="${h(label)}" ${category === label ? "checked" : ""} ${label === original ? "disabled" : ""}>
      <span>${h(label)}</span>${label === original ? "<small>원래 유형</small>" : ""}
    </label>`,
      )
      .join("");
    return `<div class="wc-training-target">
      <img alt="" src="${item(run.id)}/image">
      <div><strong>${h(run.title || run.result.title || "제목 없음")}</strong>
      <p>검사 결과 · ${h(original)}${category ? "　수정 · " + h(category) : ""}</p></div>
    </div>
    ${
      duplicate
        ? `<div class="wc-duplicate">
      <p>같은 캡처가 #${Number(duplicate.id)}에서 ‘${h(duplicate.category)}’ 유형으로 저장됐습니다. 같은 유형은 다시 저장할 필요가 없습니다.</p>
      <button type="button" id="site-duplicate-manage">학습 관리에서 기록 확인 ${icon("ChevronRight")}</button>
    </div>`
        : ""
    }
    ${run.multiLabel ? `<p class="wc-unlearn">${multiCorrectionNote}</p>` : ""}
    <fieldset id="site-correction-choices"><legend>이 화면의 주된 용도를 선택하세요.</legend>
      <div>${labels}</div>
    </fieldset>
    <p>‘학습 관리’에서 재학습을 누르면 검증을 통과한 모델을 다음 검사부터 사용합니다. 이전 검사 결과는 그대로 남습니다.</p>
    ${
      duplicate
        ? `<div id="site-replace-notice" hidden>
      <p class="wc-unlearn">다른 유형을 저장하면 기존 수정을 이 기록으로 옮깁니다. ${duplicate.applied ? unlearnWarning : ""}</p>
      <label><input type="checkbox" id="site-replace-confirm">#${Number(duplicate.id)}의 수정을 새 유형으로 교체합니다.</label>
    </div>`
        : ""
    }
    ${run.correction?.applied ? `<p class="wc-unlearn">${unlearnWarning}</p>` : ""}
    <footer>${run.correction ? '<button class="ghost danger" id="site-remove-correction">수정 철회</button>' : ""}
      <button class="primary" id="site-save-correction" disabled>수정 저장</button>
    </footer>`;
  }

  function validationMessage(state) {
    if (state.validationReady === true && Array.isArray(state.experiments))
      return "";
    return state.validationReady === false
      ? "지금은 검증을 실행할 수 없어 재학습도 사용할 수 없습니다. 탐색·검증 자료를 확인하세요. Optuna나 MLflow가 설치되지 않았다면 Framepick 폴더에서 ./setup.sh를 실행한 뒤 앱을 다시 여세요."
      : "이 서버에서는 검증 상태를 확인할 수 없어 재학습할 수 없습니다. 서버를 업데이트한 뒤 다시 여세요.";
  }
  function foldDetails(folds, threshold) {
    const total = (key) => folds.reduce((sum, row) => sum + row[key], 0);
    const cells = (row) =>
      [row.trainSize, row.size, row.hits, row.localHits, row.calls]
        .map((n) => `<td>${val(n)}</td>`)
        .join("");
    return `<details class="wc-folds">
      <summary>묶음별 결과 · Qwen 보정 ${val(total("calls"))}/${val(total("size"))}장</summary>
      <p>표의 학습 수는 교차 검증용 화면 중 학습한 수입니다. 기본 자료와 사용자 수정은 모든 회차에 포함됩니다. 같은 도메인은 한 묶음에만 넣었습니다. 각 설정에서 한 묶음씩 제외하고 나머지로 분류기와 Qwen 응답별 보정값을 학습했습니다. 제외한 묶음으로만 평가했습니다.</p>
      <table aria-label="교차 검증 묶음별 화면 수">
        <thead><tr><th scope="col">묶음</th><th scope="col">학습</th><th scope="col">평가</th><th scope="col">자동<br>정답</th><th scope="col">단독<br>정답</th><th scope="col">Qwen<br>보정</th></tr></thead>
        <tbody>${folds.map((row) => `<tr><th scope="row">${val(row.number)}</th>${cells(row)}</tr>`).join("")}</tbody>
        <tfoot><tr><th scope="row">합계</th>${cells({ trainSize: null, size: total("size"), hits: total("hits"), localHits: total("localHits"), calls: total("calls") })}</tr></tfoot>
      </table>
      <p>자동 분류에서는 학습 모델의 1·2위 점수 차가 ${val(threshold ?? 0.15)} 이상이면 Qwen을 생략합니다. 그보다 작으면 두 점수가 가까울수록 Qwen 응답을 더 크게 반영합니다.</p>
    </details>`;
  }
  function tuningDetails(tuning) {
    if (!tuning?.params) return "";
    const params = tuning.params;
    const folds = Array.isArray(tuning.folds)
      ? tuning.folds.filter(Boolean)
      : [];
    const crossValidated = folds.length > 1;
    const pct = (value) =>
      Number.isFinite(value)
        ? value.toLocaleString("ko-KR", {
            style: "percent",
            maximumFractionDigits: 1,
          })
        : "—";
    const classes = Array.isArray(tuning.classes)
      ? tuning.classes.filter(Boolean)
      : [];
    const trial = Number.isInteger(tuning.bestTrial)
      ? val(tuning.bestTrial + 1) +
        "번째 시도 · Trial #" +
        val(tuning.bestTrial)
      : "—";
    return `<details class="wc-tuning">
      <summary>Optuna 자동 탐색 · ${val(tuning.trials)}회 · ${time(tuning.ms)}</summary>
      <div class="wc-tune-body">
        ${
          crossValidated
            ? `<strong>도메인별 ${folds.length}겹 교차 검증 · 화면 ${val(tuning.size)}장</strong>
        <p>각 화면을 한 번씩 평가한 결과를 합산했습니다. 선택한 설정으로 전체 자료를 다시 학습한 뒤, 별도 고정 검증에서 적용 여부를 결정합니다.</p>`
            : `<strong>설정 선택에 사용한 화면 ${val(tuning.size)}장</strong>
        <p>네 지표에 아래 비율을 적용해 탐색 점수를 계산했습니다. 모델 적용 여부는 별도의 고정 검증 결과로 결정합니다.</p>`
        }
        ${crossValidated ? foldDetails(folds, tuning.threshold) : ""}
        <table class="wc-tune-scores" aria-label="Optuna 탐색 점수 구성">
          <thead><tr><th scope="col">탐색 지표</th><th scope="col">측정값</th><th scope="col">반영 비율</th></tr></thead>
          <tbody>
            <tr><th scope="row">자동 분류 · 평균 재현율</th><td>${pct(tuning.balancedAccuracy)}</td><td>40%</td></tr>
            <tr><th scope="row">자동 분류 · 정확도</th><td>${pct(tuning.accuracy)}</td><td>30%</td></tr>
            <tr><th scope="row">단독 분류 · 평균 재현율</th><td>${pct(tuning.localBalancedAccuracy)}</td><td>20%</td></tr>
            <tr><th scope="row">단독 분류 · 정확도</th><td>${pct(tuning.localAccuracy)}</td><td>10%</td></tr>
          </tbody>
        </table>
        <p>평균 재현율은 유형별로 맞힌 비율을 같은 비중으로 평균한 값입니다. 단독 분류는 Qwen 없이 학습 모델만 사용한 결과입니다.</p>
        <strong>선택한 설정 · ${trial}</strong>
        <p>종합 점수 ${val(tuning.score)} · 시드 ${val(tuning.seed)}</p>
        <dl class="wc-tune-params">
          ${[
            ["유형 불균형 보정", params.balance],
            ["수정 쏠림 완화", params.decay],
            ["수정 가중치", params.correction_weight],
            ["정규화 강도", params.regularization],
            ...(Number.isFinite(params.fusion_strength)
              ? [["Qwen 보정 강도", params.fusion_strength]]
              : []),
          ]
            .map(
              ([name, value]) =>
                `<div><dt>${name}</dt><dd title="${h(value)}">${val(value)}</dd></div>`,
            )
            .join("")}
        </dl>
        ${
          classes.length
            ? `<details class="wc-class-weights">
          <summary>유형별 표본 수와 가중치 · ${classes.length}개 유형</summary>
          ${crossValidated ? `<p>기본 화면 ${val(classes.reduce((sum, c) => sum + c.base, 0))}장에는 교차 검증 뒤 최종 학습에 사용한 자료도 포함됩니다.</p>` : ""}
          <p>학습 자료가 많거나 수정이 몰린 유형의 영향을 조절합니다. 가중치는 기본 화면과 수정 화면 한 장이 학습에 기여하는 정도입니다.</p>
          <table aria-label="유형별 학습 화면 수와 가중치">
            <thead><tr><th scope="col">유형</th><th scope="col">기본<br>장수</th><th scope="col">수정<br>장수</th><th scope="col">기본<br>가중치</th><th scope="col">수정<br>가중치</th></tr></thead>
            <tbody>${classes.map((c) => `<tr><th scope="row">${h(c.label)}</th><td>${val(c.base)}</td><td>${val(c.corrections)}</td><td title="${h(c.classWeight)}">${val(c.classWeight)}</td><td title="${c.corrections ? h(c.feedbackWeight) : ""}">${c.corrections ? val(c.feedbackWeight) : "—"}</td></tr>`).join("")}</tbody>
          </table>
        </details>`
            : ""
        }
      </div>
    </details>`;
  }
  function experimentHistory(state) {
    const history = Array.isArray(state.experiments)
      ? state.experiments.filter(Boolean).slice(0, 20)
      : [];
    const experiment = (row, expanded = false) => {
      const decision =
        row.decision === "accepted"
          ? "accepted"
          : row.decision === "rejected"
            ? "rejected"
            : "unknown";
      const label = {
        accepted: "적용",
        rejected: "기존 유지",
        unknown: "확인 필요",
      }[decision];
      const result = (name, old, now) => {
        const delta = now - old;
        const score = (n) => `<td>${val(n)}<span>/${val(row.size)}</span></td>`;
        return `<tr><th scope="row">${name}</th>${score(old)}${score(now)}
          <td data-trend="${delta < 0 ? "down" : delta > 0 ? "up" : "same"}">${delta > 0 ? "+" : ""}${val(delta)}</td></tr>`;
      };
      return `<details class="wc-experiment" data-decision="${decision}" ${expanded ? "open" : ""}>
        <summary><b>${label}</b><span title="${h(row.created)}">${h(date(row.created))}</span><span>수정 ${val(row.count)}건</span>${icon("ChevronRight")}</summary>
        <table class="wc-validation" aria-label="검증 기준과 일치한 화면 수">
          <caption>고정 검증 · ${val(row.size)}장 · 적용 판단</caption>
          <thead><tr><th scope="col">일치 수</th><th scope="col">기존</th><th scope="col">후보</th><th scope="col">변화</th></tr></thead>
          <tbody>${result("자동 분류", row.before, row.after)}${result("학습 모델만", row.localBefore, row.localAfter)}</tbody>
        </table>
        ${row.reason ? `<p>${h(row.reason)}</p>` : ""}
        ${tuningDetails(row.tuning)}
        <details class="wc-run-details">
          <summary>${row.tuning ? "최종 학습" : "학습"} ${time(row.fitMs)} · 검증 ${time(row.validationMs)} · 실행 정보</summary>
          ${lines([
            ["MLflow 실행 ID", row.runId || "—"],
            [
              "실험 시각",
              Number.isFinite(Date.parse(row.created))
                ? new Date(row.created).toLocaleString("ko-KR")
                : "—",
            ],
            ["수정 버전", val(row.revision)],
            ["기존 모델", row.baseline || "—"],
            ["후보 모델", row.candidate || "—"],
          ])}
        </details>
      </details>`;
    };
    const [latest, ...earlier] = history;
    return `<section id="site-experiments" aria-labelledby="site-experiment-title">
      <h3 id="site-experiment-title">MLflow 실험 이력</h3>
      ${
        latest
          ? `<small>실험 당시의 적용 여부와 검증 결과입니다.</small>${experiment(latest, true)}
        ${
          earlier.length
            ? `<details class="wc-past"><summary>이전 실험 ${earlier.length}건 보기</summary>
          ${earlier.map((row) => experiment(row)).join("")}
        </details>`
            : ""
        }`
          : "<p>아직 실행한 실험이 없습니다.</p>"
      }
    </section>`;
  }
  function fitOutcome(previous, next) {
    const latest = next.experiments?.[0];
    if (latest?.runId && latest.runId !== previous.experiments?.[0]?.runId) {
      if (latest.decision === "rejected")
        return {
          tone: "rejected",
          message:
            "검증에서 일치 수가 줄어 기존 모델을 유지했습니다. 새 수정은 반영 대기로 남습니다.",
        };
      if (latest.decision === "accepted")
        return {
          tone: "accepted",
          message: "검증을 통과했습니다. 다음 검사부터 새 모델을 사용합니다.",
        };
    }
    return {
      tone: "unknown",
      message:
        "새 검증 결과를 확인하지 못했습니다. 학습 관리를 다시 열어 적용 상태를 확인하세요.",
    };
  }
  function trainingPanel(state) {
    const blocked = validationMessage(state);
    const counts = state.labels
      .map((label) => [
        label,
        state.changes.filter((change) => change.category === label).length,
      ])
      .filter(([, n]) => n)
      .sort((a, b) => b[1] - a[1]);
    const summary = counts
      .map(([label, n]) => h(label) + " " + val(n) + "건")
      .join(" · ");
    const rows = state.changes
      .map((change) => {
        const id = Number(change.id),
          title = h(change.title || "제목 없음");
        return `<li>
        <button class="wc-change-open" data-run="${id}" aria-label="#${id} ${title} 검사 기록 열기">
          <strong>#${id} · ${title}</strong>
          <span>${h(change.original)} → ${h(change.category)} <b data-applied="${!!change.applied}">${change.applied ? "반영됨" : "반영 대기"}</b></span>
        </button>
        <button class="ghost wc-undo" data-undo="${id}" aria-label="#${id} 수정 되돌리기">${icon("RotateCcw")}되돌리기</button>
      </li>`;
      })
      .join("");
    return `<div class="wc-training-head">
        <div><span>저장한 수정</span><strong>${val(state.changes.length)}건</strong></div>
        <div><span>현재 모델에 반영</span><strong>${val(state.active)}건</strong></div>
      </div>
      <p class="wc-training-description">${state.dirty ? "<strong>반영 대기 중인 변경이 있습니다.</strong> " : ""}Optuna가 도메인별 교차 검증으로 유형별 가중치와 Qwen 보정 강도를 고릅니다. 별도 고정 검증에서 자동 분류나 단독 분류의 정답 수가 줄면 기존 모델을 유지합니다.</p>
      <div class="wc-training-controls">
        <button class="primary" id="site-fit" ${state.dirty && state.ready && !blocked ? "" : "disabled"}>${icon("RefreshCw")}재학습</button>
        <button class="ghost" id="site-reset" ${state.active ? "" : "disabled"}>${icon("RotateCcw")}기본 모델로 복원</button>
      </div>
      ${blocked ? `<p id="site-validation-notice" class="wc-unlearn" role="status">${h(blocked)}</p>` : ""}
      <p>기본 모델로 복원해도 수정 목록은 유지됩니다.</p>
      ${state.active ? `<p class="wc-unlearn">${unlearnWarning}</p>` : ""}
      ${experimentHistory(state)}
      <h3>수정 목록</h3>
      ${summary ? `<p class="wc-training-description">수정 후 유형 · ${summary}<br>같은 캡처는 한 번만 학습합니다. 한 유형에 수정이 몰리면 개별 수정의 영향이 지나치게 커지지 않도록 가중치를 조절합니다.</p>` : ""}
      ${rows ? `<ul class="wc-change-list">${rows}</ul>` : "<p>아직 저장한 수정이 없습니다. 검사 결과에서 ‘유형 수정’을 눌러 시작하세요.</p>"}`;
  }

  go("#site-training", () => openTraining());
  function openTraining(run = null) {
    const modal = document.getElementById("modal");
    pop(
      dialogHeader(run ? "유형 수정" : "학습 관리") +
        '<p id="site-training-progress" tabindex="-1" role="status">학습 상태를 확인하고 있습니다.</p><div id="site-training-error" role="alert"></div><div id="site-training-body"></div>',
      "wc-training",
    );
    modal.querySelector("h2").id = "site-training-title";
    modal.setAttribute("aria-labelledby", "site-training-title");
    modal.addEventListener(
      "close",
      () => {
        if (!modal.open || !modal.classList.contains("wc-training"))
          modal.removeAttribute("aria-labelledby");
      },
      { once: true },
    );
    const body = modal.querySelector("#site-training-body");
    const progress = modal.querySelector("#site-training-progress");
    const error = modal.querySelector("#site-training-error");
    const alive = () => body.isConnected && modal.open;
    const find = (selector) => body.querySelector(selector);
    const root = path + "/training/";
    function synced(state) {
      if (!current?.result) return;
      const row = state.changes.find((c) => c.id === current.id);
      current.correction = row
        ? { category: row.category, applied: row.applied }
        : null;
      if (row) {
        current.duplicateCorrection = null;
        if (current.regions) current.confirmed = false;
      } else if (current.duplicateCorrection) {
        const other = state.changes.find(
          (c) => c.id === current.duplicateCorrection.id,
        );
        current.duplicateCorrection = other
          ? { id: other.id, category: other.category, applied: other.applied }
          : null;
      }
      updateCorrection(current);
    }
    function status(message, block = false) {
      progress.dataset.tone = block ? "pending" : message?.tone || "normal";
      progress.textContent = message?.message ?? message;
      body.inert = block;
      body.setAttribute("aria-busy", String(block));
      if (block) progress.focus();
    }
    function failed(err) {
      if (!alive()) return;
      status("");
      error.textContent = err.message + " ";
      if (err.status === 409) body.inert = true;
      const retry = document.createElement("button");
      retry.className = "ghost";
      retry.textContent = "최신 상태 확인";
      retry.onclick = () => {
        retry.disabled = true;
        load();
      };
      error.append(retry);
      retry.focus();
    }
    async function commit(url, payload, pendingText, successText) {
      if (!alive() || body.inert) return;
      error.replaceChildren();
      status(pendingText, true);
      try {
        const state = await api(url, payload);
        synced(state);
        if (
          visible &&
          url.endsWith("/correction") &&
          runs.some((r) => r.regions)
        )
          void refresh();
        const outcome =
          typeof successText === "function" ? successText(state) : successText;
        if (!alive()) {
          if (visible && !modal.open)
            note(
              outcome?.message ?? outcome,
              ["rejected", "unknown"].includes(outcome?.tone),
            );
          return;
        }
        run = null;
        modal.querySelector("h2").textContent = "학습 관리";
        render(state, outcome);
        progress.focus();
      } catch (err) {
        if (!alive() && visible && !modal.open) note(err.message, true);
        failed(err);
      }
    }
    function remove(id, revision) {
      return commit(
        item(id) + "/correction",
        { category: null, revision },
        "수정을 철회하고 있습니다.",
        "수정을 철회했습니다.",
      );
    }
    function render(state, message = "") {
      error.replaceChildren();
      body.innerHTML = run
        ? correctionEditor(run, state)
        : trainingPanel(state);
      status(message);
      if (run) {
        const save = find("#site-save-correction");
        const duplicate = run.duplicateCorrection;
        const selected = () => find("fieldset input:checked")?.value;
        const confirm = find("#site-replace-confirm");
        const validate = () => {
          const changed =
            selected() &&
            selected() !== (run.correction?.category || duplicate?.category);
          if (duplicate) find("#site-replace-notice").hidden = !changed;
          save.disabled =
            !state.ready || !changed || (confirm && !confirm.checked);
        };
        if (duplicate) {
          find("#site-duplicate-manage").onclick = () => openTraining();
          confirm.onchange = validate;
        }
        find("fieldset").onchange = () => {
          if (confirm) confirm.checked = false;
          validate();
        };
        save.onclick = () =>
          commit(
            item(run.id) + "/correction",
            {
              category: selected(),
              revision: state.revision,
              ...(duplicate ? { replaceId: duplicate.id } : {}),
            },
            "유형을 저장하고 있습니다.",
            "수정한 유형을 저장했습니다.",
          );
        const undo = find("#site-remove-correction");
        if (undo) undo.onclick = () => remove(run.id, state.revision);
      } else {
        find("#site-fit").onclick = () =>
          commit(
            root + "fit",
            { revision: state.revision },
            "재학습 중입니다. Optuna 교차 검증으로 설정을 고른 뒤 고정 검증을 통과한 모델만 적용합니다.",
            (next) => fitOutcome(state, next),
          );
        find("#site-reset").onclick = () =>
          commit(
            root + "reset",
            { revision: state.revision },
            "기본 모델로 복원하고 있습니다.",
            "기본 모델로 복원했습니다. 수정 목록은 유지됩니다.",
          );
        for (const button of body.querySelectorAll("[data-undo]"))
          button.onclick = () =>
            remove(Number(button.dataset.undo), state.revision);
        for (const button of body.querySelectorAll("[data-run]"))
          button.onclick = () => {
            modal.close();
            return selectForReview(Number(button.dataset.run));
          };
      }
      if (state.busy) {
        status(
          "다른 작업에서 Optuna 교차 검증과 고정 검증을 진행하고 있습니다.",
          true,
        );
        setTimeout(() => {
          if (alive()) load();
        }, 1200);
      } else if (!state.ready) {
        status(
          "학습 모델을 사용할 수 없습니다. 모델 파일을 확인하고, 설치에 문제가 있다면 Framepick 폴더에서 ./setup.sh를 실행한 뒤 앱을 다시 여세요.",
        );
      }
    }
    async function load() {
      try {
        const [state, detail] = await Promise.all([
          api(root + "state"),
          run ? api(item(run.id)) : null,
        ]);
        if (!alive()) return;
        if (run) {
          run.duplicateCorrection = detail.duplicateCorrection ?? null;
          if (run.regions) run.confirmed = detail.confirmed === true;
        }
        synced(state);
        render(state);
      } catch (err) {
        failed(err);
      }
    }
    load();
  }

  function checks({ issues }) {
    const levels = { warning: "확인", error: "오류", info: "참고" };
    if (!issues.length)
      return (
        '<div class="wc-message">' +
        icon("CircleCheck") +
        "<div><strong>보고된 항목이 없습니다.</strong><p>표시된 페이지가 맞는지 캡처를 확인하고 주요 기능을 직접 테스트하세요.</p></div></div>"
      );
    return (
      '<ol class="wc-findings">' +
      issues
        .map(
          (i) =>
            '<li><div class="wc-origin"><span class="' +
            (i.level === "error"
              ? "wc-bad"
              : i.level === "warning"
                ? "wc-maybe"
                : "") +
            '">' +
            h(levels[i.level] || "참고") +
            "</span> · " +
            h(i.source) +
            (i.count > 1 ? " · " + val(i.count) + "건" : "") +
            "</div>" +
            "<strong>" +
            h(i.title) +
            "</strong>" +
            "<p>" +
            h(i.detail) +
            "</p>" +
            (i.selector
              ? '<button type="button" class="wc-copy-selector" title="선택자 복사" aria-label="선택자 복사 · ' +
                h(i.title) +
                '"><code>' +
                h(i.selector) +
                "</code>" +
                icon("Copy") +
                "</button>"
              : "") +
            (i.fix
              ? '<p class="wc-fix">' +
                icon("ArrowRight") +
                "<span>" +
                h(i.fix) +
                "</span></p>"
              : "") +
            "</li>",
        )
        .join("") +
      "</ol>"
    );
  }
  function structure({ dom: d, title }) {
    return lines([
      ["문서 제목", title || "없음"],
      ["언어", d.lang || "미지정"],
      ["제목 요소 (h1~h6)", val(d.headings)],
      ["h1", val(d.h1)],
      ["링크", val(d.links)],
      ["버튼", val(d.buttons)],
      ["입력 요소", val(d.inputs)],
      ["이미지", val(d.images)],
      ["alt 속성 누락", val(d.missingAlt)],
      ["가로 넘침", val(d.overflow) + "px"],
    ]);
  }
  function interaction({ keyboard: k, console: c, failures = [] }) {
    return (
      lines([
        ["콘솔 오류", val(c.errors)],
        ["하위 요청 실패", val(c.failed)],
        ...(Number.isFinite(c.blocked)
          ? [["검사 중 차단한 전송 요청", val(c.blocked)]]
          : []),
        ["탭 이동", val(k.checked)],
        ["포커스 표시 확인 필요", val(k.unmarked)],
      ]) +
      (failures.length
        ? "<h3>오류 유형</h3>" +
          lines(failures.map(([type, n]) => [type, val(n) + "건"]))
        : "") +
      "<h3>탭 이동 순서</h3>" +
      "<p>탭 키를 누른 뒤 화면에 보이는 요소의 윤곽선과 그림자를 확인합니다. 색상 변화 등 다른 표시 방식과 실제 초점 위치는 직접 확인하세요.</p>" +
      (k.steps.length
        ? '<ol class="wc-steps">' +
          k.steps
            .map(
              (s) =>
                "<li><div><span>" +
                h(s.name || "이름 없음") +
                " <small>" +
                h(s.role) +
                "</small></span>" +
                (s.visible
                  ? "<span>표시 감지</span>"
                  : '<span class="wc-maybe">직접 확인</span>') +
                "</div></li>",
            )
            .join("") +
          "</ol>"
        : "<p>기록된 탭 이동이 없습니다.</p>")
    );
  }
  function lab(lh, full) {
    if (!lh)
      return (
        '<div class="wc-message">' +
        icon("Info") +
        "<p>" +
        (full
          ? "이번 검사에서 Lighthouse 결과를 가져오지 못했습니다."
          : "기본 검사입니다. Lighthouse 포함을 선택해 새 검사를 시작하세요.") +
        "</p></div>"
      );
    return (
      "<h3>Lighthouse " +
      h(lh.version) +
      "</h3>" +
      "<p>점수는 100점 만점입니다. 한 번의 실험 결과로, 컴퓨터와 네트워크 상태에 따라 값이 달라집니다. 대시(—)는 측정값이 없는 항목입니다.</p>" +
      lines(
        Object.entries(metricName).map(([key, [short, long]]) => [
          short + " · " + long,
          key === "cls" ? val(lh[key]) : time(lh[key]),
        ]),
      )
    );
  }
  function crossStatus(run) {
    if (!run.verifyAI) return "";
    const c = run.result.crossCheck;
    if (!run.result.category || !c?.category) return "unavailable";
    return ["agree", "disagree"].includes(c.status) ? c.status : "unavailable";
  }
  function crossResult(run) {
    const status = crossStatus(run);
    if (!status) return "";
    const { category, crossCheck: c, learning } = run.result;
    const reference = learning?.mode === "assist" && learning.category;
    const differs = reference && reference !== category;
    const agree = status === "agree";
    const label = agree
      ? "일치"
      : status === "disagree"
        ? "검토 필요"
        : "확인 불가";
    const text =
      status === "unavailable"
        ? category
          ? "기본 추정은 " +
            category +
            "입니다. 교차 확인을 완료하지 못했습니다."
          : "유형 추정을 완료하지 못했습니다."
        : agree
          ? "두 방식의 추정 결과가 ‘" + category + "’입니다."
          : "기본 ‘" + category + "’ · 교차 ‘" + c.category + "’";
    return (
      '<div class="wc-type wc-cross" data-status="' +
      status +
      '" role="status">' +
      icon(agree ? "CircleCheck" : "CircleAlert") +
      "<div><strong>" +
      (reference ? "Qwen" : "AI") +
      " 교차 확인 · " +
      label +
      "</strong><span>" +
      h(text) +
      "</span>" +
      (reference
        ? `<span class="wc-cross-reference" data-differs="${!!differs}">학습 모델 예측 · ‘${h(reference)}’ (참고용)${differs ? " · Qwen 기본 결과와 다릅니다." : ""}</span>`
        : "") +
      correctionActions(run) +
      "</div></div>"
    );
  }
  function crossCell(run) {
    const status = crossStatus(run);
    if (!status) return "—";
    if (status === "unavailable") return "확인 불가";
    return (
      h(run.result.crossCheck.category) +
      (status === "agree"
        ? " · 일치"
        : ' · <span class="wc-maybe">검토 필요</span>')
    );
  }
  function similarScreens(learning, trainingCount) {
    if (!learning) return "";
    const matches = Array.isArray(learning.neighbors)
      ? learning.neighbors
          .filter(
            (n) =>
              typeof n?.id === "string" &&
              /^[a-f0-9]{16}$/.test(n.id) &&
              Number.isFinite(n.similarity),
          )
          .slice(0, 3)
      : [];
    const cards = matches
      .map((n) => {
        const title = h(n.title || "제목 없음");
        const score = (n.similarity * 100).toFixed(1) + "%";
        return (
          '<button type="button" class="wc-match" aria-haspopup="dialog" aria-label="' +
          title +
          " 확대, " +
          h(n.category) +
          ", 유사도 " +
          score +
          '" data-id="' +
          n.id +
          '">' +
          '<span class="wc-thumb"><img alt="" decoding="async"><span hidden>미리보기 없음</span></span>' +
          '<span class="wc-match-info"><strong title="' +
          title +
          '">' +
          title +
          "</strong><span>" +
          h(n.category) +
          " · <b>유사도 " +
          score +
          "</b></span></span></button>"
        );
      })
      .join("");
    const qwen = learning.qwen
      ? "Qwen이 ‘" + h(learning.qwen) + "’ 유형으로 분류한"
      : "Qwen의 분류";
    const source =
      learning.mode === "hybrid"
        ? qwen + " 결과와 학습 모델의 판단을 종합했습니다."
        : learning.mode === "assist"
          ? qwen +
            " 결과를 기본으로 사용했습니다. 학습 모델의 예측은 참고용입니다."
          : "학습 모델로 분류했습니다.";
    return (
      '<details class="wc-learning"><summary>' +
      icon("Images") +
      "<strong>유사 화면 " +
      matches.length +
      "장</strong><span>학습 모델 · " +
      h(learning.category || "분류 불가") +
      "</span>" +
      icon("ChevronRight") +
      "</summary>" +
      (matches.length
        ? '<div class="wc-matches">' + cards + "</div>"
        : "<p>비교할 화면이 없습니다.</p>") +
      "<p>" +
      source +
      (learning.baseCategory
        ? " Qwen을 제외한 단독 예측은 기본 ‘" +
          h(learning.baseCategory) +
          "’ → 재학습 ‘" +
          h(learning.category) +
          "’입니다."
        : "") +
      (learning.multiId ? " 유사 화면은 기존 공개 예시에서 찾습니다." : "") +
      (matches.length ? " 유사도는 검사한 화면과 닮은 정도입니다." : "") +
      "</p>" +
      "<small>" +
      h(learning.model) +
      (learning.objects ? " · 대표 유형 학습 화면 " : " · 학습 화면 ") +
      val(learning.count) +
      "장 · " +
      (Number.isFinite(trainingCount)
        ? "검사 당시 반영한 수정 " + val(trainingCount) + "건 · "
        : "") +
      time(learning.ms) +
      "</small></details>"
    );
  }
  function bindSimilarScreens() {
    const details = $(".wc-learning");
    if (!details) return;
    details.ontoggle = () => {
      if (!details.open) return;
      details.ontoggle = null;
      for (const button of details.querySelectorAll(".wc-match")) {
        const img = button.querySelector("img"),
          title = button.querySelector("strong").textContent;
        img.onerror = () => {
          button.disabled = true;
          img.hidden = true;
          img.nextElementSibling.hidden = false;
        };
        const src = path + "/reference/" + button.dataset.id;
        img.src = src;
        button.onclick = () =>
          pop(
            dialogHeader("유사 화면 · " + title) +
              '<img src="' +
              src +
              '" alt="' +
              h(title) +
              '">',
            "wc-zoom",
          );
      }
    };
  }
  function showResults(run) {
    const r = run.result;
    const preview = item(run.id) + "/image",
      lh = r.lighthouse;
    const scores = Object.entries(scoreName)
      .map(
        ([key, label]) =>
          "<div><dt>" + label + "</dt><dd>" + val(lh?.[key]) + "</dd></div>",
      )
      .join("");
    const stats = Object.entries(engines)
      .filter(
        ([key]) =>
          Number.isFinite(r.timings?.[key]) &&
          (!(key === "ai" || key === "lighthouse") || r.timings[key] > 0),
      )
      .map(([key, label]) => [
        key === "ai" && r.learning
          ? "AI 합계"
          : key === "ai" && run.verifyAI
            ? "Qwen 합계"
            : label,
        time(r.timings[key]),
      ]);
    if (r.category) {
      const primaryFocus = r.classifier === "viewport-intent-v2";
      const focusName = "보이는 영역과 주 작업",
        wholeName = "원본 화면과 DOM 요약";
      stats.push([
        run.verifyAI ? "기본 분류 방식" : "분류 방식",
        r.learning?.mode === "primary"
          ? "학습 모델"
          : r.learning?.mode === "hybrid"
            ? "학습 모델과 Qwen 결합"
            : primaryFocus
              ? focusName
              : wholeName,
      ]);
      if (run.verifyAI)
        stats.push(["교차 확인 방식", primaryFocus ? wholeName : focusName]);
    }
    if (run.multiLabel && r.learning?.multiId)
      stats.push(["다중 유형 모델", r.learning.multiId]);
    if (r.learning?.siglipId) stats.push(["SigLIP 웹", r.learning.siglipId]);
    const interactionInfo = r.learning?.interactions;
    if (interactionInfo?.modelId)
      stats.push(["상호작용 실험 모델", interactionInfo.modelId]);
    if (Number.isInteger(interactionInfo?.trainingCount))
      stats.push(["학습한 행동", val(interactionInfo.trainingCount) + "건"]);
    if (Number.isInteger(interactionInfo?.screens))
      stats.push([
        "상호작용 모델의 부가 유형 학습 화면",
        val(interactionInfo.screens) + "장",
      ]);
    if (Number.isFinite(interactionInfo?.ms))
      stats.push(["상호작용 검사 시간", time(interactionInfo.ms)]);
    const objectInfo = r.learning?.objects;
    if (objectInfo?.modelId)
      stats.push(["UI 객체·모달 전후 비교 모델", objectInfo.modelId]);
    if (Number.isInteger(objectInfo?.positiveCount))
      stats.push([
        "부가 유형 학습의 양성 레이블",
        val(objectInfo.positiveCount) + "개",
      ]);
    if (Number.isInteger(objectInfo?.detectorCount))
      stats.push(["학습한 UI 객체", val(objectInfo.detectorCount) + "개"]);
    if (Number.isFinite(objectInfo?.transition?.ms))
      stats.push(["전환 분석 추가 시간", time(objectInfo.transition.ms)]);
    const intentInfo = r.learning?.intent;
    if (intentInfo?.modelId)
      stats.push(["모달 목적·부가 유형 개선 모델", intentInfo.modelId]);
    if (
      Number.isInteger(objectInfo?.trainingCount ?? intentInfo?.trainingCount)
    )
      stats.push([
        objectInfo ? "부가 유형 학습 화면" : "학습 화면",
        val(objectInfo?.trainingCount ?? intentInfo?.trainingCount) + "장",
      ]);
    for (const [key, name] of [
      ["modalCount", "행동 목적 예시"],
      ["reviewedCount", "부가 유형을 재검토한 화면"],
    ])
      if (Number.isInteger(intentInfo?.[key]))
        stats.push([name, val(intentInfo[key]) + "장"]);
    const regionsInfo = r.learning?.regions;
    if (Number.isFinite(regionsInfo?.ms))
      stats.push(["영역 정보 수집", time(regionsInfo.ms)]);
    if (regionsInfo?.modelId)
      stats.push(["영역별 분석 모델", regionsInfo.modelId]);
    if (Number.isInteger(regionsInfo?.activeCount))
      stats.push([
        "검토 후 추가 학습한 화면",
        val(regionsInfo.activeCount) + "장",
      ]);
    const focusInfo = r.learning?.focus;
    if (focusInfo?.modelId)
      stats.push(["모달 분리·대조 학습 모델", focusInfo.modelId]);
    if (Number.isInteger(focusInfo?.hardPairs))
      stats.push([
        "대조 학습에 사용한 세 화면 조합",
        val(focusInfo.hardPairs) + "개",
      ]);
    const semanticInfo = r.learning?.semantic;
    if (semanticInfo?.textId)
      stats.push(["유형 설명 버전", semanticInfo.textId]);
    if (Number.isFinite(semanticInfo?.weight))
      stats.push(["설명 유사도 가중치", semanticInfo.weight]);
    if (!run.multiLabel && r.category && Number.isFinite(r.trainingCount))
      stats.push(["검사 당시 반영한 수정", val(r.trainingCount) + "건"]);
    const tabs = {
      issues: ["검토 항목", () => checks(r)],
      dom: ["DOM", () => structure(r)],
      playwright: ["Playwright", () => interaction(r)],
      lighthouse: ["Lighthouse", () => lab(lh, run.full)],
    };
    const notices = [];
    if (r.status >= 400 && !r.warning?.includes("HTTP " + r.status))
      notices.push(
        "HTTP " +
          r.status +
          " 응답입니다. 요청한 화면 대신 오류 페이지를 검사했을 수 있습니다.",
      );
    if (r.warning) notices.push(r.warning);
    if (run.full && !lh && !r.warning?.includes("Lighthouse"))
      notices.push("Lighthouse 결과가 없습니다. 기본 검사 결과만 표시합니다.");
    const a = r.assertion;
    out.innerHTML =
      '<div class="wc-report">' +
      '<div class="wc-summary">' +
      '<button class="wc-preview ' +
      (run.device === "mobile" ? "wc-phone" : "") +
      '" aria-label="캡처 확대"><img alt="" src="' +
      preview +
      '"><span>' +
      icon("Expand") +
      "</span></button>" +
      '<div class="wc-meta">' +
      "<h2>" +
      h(r.title || run.title || "제목 없음") +
      "</h2>" +
      "<p>" +
      h(printable(r.finalUrl || run.url)) +
      "</p>" +
      "<p>HTTP " +
      val(r.status) +
      " · " +
      size(run) +
      " · " +
      time(run.elapsed_ms) +
      "</p>" +
      (r.category && !run.verifyAI && !run.multiLabel
        ? '<div class="wc-category"><p class="wc-type">' +
          (r.learning ? "AI 유형 추정" : "Qwen 유형 추정") +
          " · " +
          h(r.category) +
          "</p>" +
          correctionActions(run) +
          "</div>"
        : "") +
      "</div>" +
      command("import", "ImagePlus", "라이브러리에 추가 · AI 분석") +
      (stats.length
        ? '<details class="wc-times"><summary>단계별 소요 시간</summary>' +
          lines(stats) +
          "</details>"
        : "") +
      "</div>" +
      '<div class="wc-analysis">' +
      multiResults(run) +
      crossResult(run) +
      notices
        .map((msg) => '<p class="wc-warning">' + h(msg) + "</p>")
        .join("") +
      (a
        ? '<p class="wc-assert ' +
          (a.passed ? "" : "wc-warning") +
          '">' +
          icon(a.passed ? "CircleCheck" : "CircleAlert") +
          "<span><strong>" +
          (a.passed ? "문구 확인" : "문구 미확인") +
          "</strong> · " +
          h(a.text) +
          "</span></p>"
        : "") +
      '<dl class="wc-scores"><div><dt>검토 항목</dt><dd>' +
      val(r.issues.length) +
      "</dd></div>" +
      scores +
      "</dl>" +
      (!lh
        ? '<small class="wc-unscored">성능 · 접근성 · SEO는 Lighthouse에서 측정합니다.</small>'
        : "") +
      similarScreens(r.learning, run.multiLabel ? null : r.trainingCount) +
      '<div class="wc-tabs" role="tablist" aria-label="검사 상세">' +
      Object.entries(tabs)
        .map(
          ([key, [label]]) =>
            '<button role="tab" id="site-tab-' +
            key +
            '" data-tab="' +
            key +
            '" aria-controls="site-detail">' +
            label +
            "</button>",
        )
        .join("") +
      "</div>" +
      '<div role="tabpanel" id="site-detail" tabindex="0"></div>' +
      "</div></div>";
    bindRegions(run);
    bindInteractions(run);
    bindObjects();
    const buttons = [...out.querySelectorAll('[role="tab"]')];
    const selectTab = (key) => {
      tab = key;
      for (const b of buttons) {
        const active = b.dataset.tab === tab;
        b.setAttribute("aria-selected", String(active));
        b.tabIndex = active ? 0 : -1;
      }
      const el = $("#site-detail");
      el.setAttribute("aria-labelledby", "site-tab-" + tab);
      el.innerHTML = tabs[tab][1]();
      el.querySelectorAll(".wc-copy-selector").forEach((button) => {
        button.onclick = async () => {
          const code = button.querySelector("code");
          try {
            await navigator.clipboard.writeText(code.textContent);
            note("선택자를 복사했습니다.");
          } catch {
            const range = document.createRange();
            range.selectNodeContents(code);
            window.getSelection()?.removeAllRanges();
            window.getSelection()?.addRange(range);
            note("선택한 내용을 복사하세요.");
          }
        };
      });
    };
    buttons.forEach((b, n) => {
      b.onclick = () => selectTab(b.dataset.tab);
      b.onkeydown = (e) => {
        const count = buttons.length;
        const next = {
          ArrowLeft: (n - 1 + count) % count,
          ArrowRight: (n + 1) % count,
          Home: 0,
          End: count - 1,
        }[e.key];
        if (Number.isInteger(next)) {
          e.preventDefault();
          buttons[next].focus();
          buttons[next].click();
        }
      };
    });
    selectTab(tab);
    bindSimilarScreens();
    updateCorrection(run);
    go("#site-review-confirm", (e) => toggleReview(run, e.currentTarget));
    go("#site-correct", () => openTraining(run));
    go("#site-correction-status", () => openTraining());
    go(".wc-preview", () =>
      pop(
        dialogHeader("화면 캡처 · " + size(run)) +
          '<img src="' +
          preview +
          '" alt="' +
          h(r.title || printable(run.url)) +
          '">',
        "wc-zoom",
      ),
    );
    go("#site-import", async () => {
      const button = $("#site-import");
      button.disabled = true;
      try {
        const saved = await api(item(run.id) + "/import", {});
        if (button.isConnected && visible) await importScreen(saved);
        else note("라이브러리에 저장했습니다.");
      } catch (err) {
        note(err.message, true);
      } finally {
        button.disabled = false;
      }
    });
  }
  function compare(run) {
    const same = (x) =>
      cleanUrl(x.url) === cleanUrl(run.url) && run.device === x.device;
    const candidates = runs
      .filter((x) => x.id !== run.id && x.status === "done")
      .sort((a, b) => Number(same(b)) - Number(same(a)));
    if (!candidates.length) {
      pop(
        dialogHeader("검사 비교") +
          "<p>완료한 검사가 한 건입니다. 같은 주소를 다시 검사하면 결과를 비교할 수 있습니다.</p>",
      );
      return;
    }
    pop(
      dialogHeader("검사 비교") +
        "<p>현재 #" +
        Number(run.id) +
        " · " +
        h(printable(run.url)) +
        " · " +
        device(run) +
        "</p>" +
        '<div class="wc-picker"><select id="site-base" aria-label="기준 검사">' +
        candidates
          .map(
            (x) =>
              '<option value="' +
              Number(x.id) +
              '">기준 #' +
              Number(x.id) +
              " · " +
              h(printable(x.url)) +
              " · " +
              device(x) +
              " · " +
              date(x.created) +
              aiLabel(x) +
              "</option>",
          )
          .join("") +
        "</select></div>" +
        '<div id="site-diff" role="status"></div>',
      "wc-compare",
    );
    const base = document.getElementById("site-base"),
      body = document.getElementById("site-diff");
    base.onchange = async () => {
      const ticket = ++compareId;
      body.textContent = "기준 검사를 확인하고 있습니다.";
      try {
        const prev = await api(item(Number(base.value)));
        if (!body.isConnected || ticket !== compareId) return;
        if (!finished(prev)) throw new Error("기준 검사 결과가 없습니다.");
        const pairs = [
          ["검토 항목", (r) => r.result.issues.length],
          ...Object.entries(scoreName).map(([k, label]) => [
            label,
            (r) => r.result.lighthouse?.[k],
          ]),
          ...Object.entries(metricName).map(([k, [label]]) => [
            label,
            (r) => r.result.lighthouse?.[k],
            k !== "cls",
          ]),
          ["가로 넘침(px)", (r) => r.result.dom.overflow],
          ["alt 누락", (r) => r.result.dom.missingAlt],
          ...(prev.verifyAI || run.verifyAI || prev.multiLabel || run.multiLabel
            ? [
                [
                  "AI 합계",
                  (r) =>
                    r.result.timings?.ai > 0 ? r.result.timings.ai : null,
                  true,
                ],
              ]
            : []),
          ["검사 시간", (r) => r.elapsed_ms, true],
        ];
        body.innerHTML =
          (redacted(run) ||
          redacted(prev) ||
          !same(prev) ||
          run.full !== prev.full ||
          (run.useAI !== false) !== (prev.useAI !== false) ||
          !!run.verifyAI !== !!prev.verifyAI ||
          !!run.multiLabel !== !!prev.multiLabel ||
          !!run.siglip !== !!prev.siglip ||
          !!run.semantic !== !!prev.semantic ||
          !!run.focus !== !!prev.focus ||
          !!run.regions !== !!prev.regions ||
          !!run.intent !== !!prev.intent ||
          !!run.interactions !== !!prev.interactions ||
          run.result.learning?.interactions?.modelId !==
            prev.result.learning?.interactions?.modelId ||
          !!run.objects !== !!prev.objects ||
          run.result.learning?.objects?.modelId !==
            prev.result.learning?.objects?.modelId ||
          run.result.learning?.intent?.modelId !==
            prev.result.learning?.intent?.modelId ||
          run.result.learning?.regions?.modelId !==
            prev.result.learning?.regions?.modelId ||
          run.result.learning?.focus?.modelId !==
            prev.result.learning?.focus?.modelId ||
          run.result.learning?.semantic?.textId !==
            prev.result.learning?.semantic?.textId ||
          run.result.learning?.semantic?.weight !==
            prev.result.learning?.semantic?.weight ||
          run.result.learning?.siglipId !== prev.result.learning?.siglipId ||
          run.result.learning?.multiId !== prev.result.learning?.multiId ||
          !!run.learnedOnly !== !!prev.learnedOnly ||
          run.result.classifier !== prev.result.classifier ||
          (run.result.trainingCount ?? 0) !==
            (prev.result.trainingCount ?? 0) ||
          run.result.assertion?.text !== prev.result.assertion?.text
            ? '<p class="wc-warning">주소 일부가 생략됐거나 검사 조건이 다릅니다. 같은 화면과 설정인지 확인하세요.</p>'
            : "") +
          "<table><thead><tr><th>항목</th><th>기준 #" +
          Number(prev.id) +
          "</th><th>현재 #" +
          Number(run.id) +
          "</th><th>변화</th></tr></thead><tbody>" +
          (run.result.category || prev.result.category
            ? '<tr><th scope="row">' +
              (prev.multiLabel || run.multiLabel
                ? "대표 유형"
                : "AI 추정 유형") +
              "</th><td>" +
              h(prev.result.category || "—") +
              "</td><td>" +
              h(run.result.category || "—") +
              "</td><td>" +
              (prev.result.category && run.result.category
                ? prev.result.category === run.result.category
                  ? "일치"
                  : "변경"
                : "—") +
              "</td></tr>"
            : "") +
          (prev.siglip || run.siglip
            ? '<tr><th scope="row">분류 모델</th><td>' +
              h(prev.result.learning?.model || "—") +
              "</td><td>" +
              h(run.result.learning?.model || "—") +
              "</td><td>—</td></tr>"
            : "") +
          compareSecondary(prev, run) +
          (prev.focus || run.focus
            ? `<tr><th scope="row">모달과 배경</th><td>${h(focusSummary(prev.result.learning?.focus))}</td><td>${h(focusSummary(run.result.learning?.focus))}</td><td>—</td></tr>`
            : "") +
          (prev.interactions || run.interactions
            ? `<tr><th scope="row">상호작용</th><td>${h(interactionSummary(prev.result.learning?.interactions))}</td><td>${h(interactionSummary(run.result.learning?.interactions))}</td><td>—</td></tr>`
            : "") +
          (prev.objects || run.objects
            ? `<tr><th scope="row">UI 객체·모달 전후</th><td>${h(objectSummary(prev.result.learning?.objects))}</td><td>${h(objectSummary(run.result.learning?.objects))}</td><td>—</td></tr>`
            : "") +
          (prev.intent || run.intent
            ? `<tr><th scope="row">모달 목적</th><td>${intentSummary(prev.result.learning?.intent)}</td><td>${intentSummary(run.result.learning?.intent)}</td><td>—</td></tr>`
            : "") +
          (prev.regions || run.regions
            ? `<tr><th scope="row">영역별 분석</th><td>${h(regionSummary(prev.result.learning?.regions))}</td><td>${h(regionSummary(run.result.learning?.regions))}</td><td>—</td></tr>`
            : "") +
          compareSemantic(prev, run) +
          (prev.verifyAI || run.verifyAI
            ? '<tr><th scope="row">AI 교차 확인</th><td>' +
              crossCell(prev) +
              "</td><td>" +
              crossCell(run) +
              "</td><td>—</td></tr>"
            : "") +
          pairs
            .map(([label, read, duration]) => {
              const a = read(prev),
                b = read(run);
              const format = duration ? time : val;
              const delta =
                Number.isFinite(a) && Number.isFinite(b) ? b - a : null;
              const diff =
                delta === null
                  ? "—"
                  : (delta > 0 ? "+" : delta < 0 ? "−" : "") +
                    format(Math.abs(delta));
              return (
                '<tr><th scope="row">' +
                h(label) +
                "</th><td>" +
                format(a) +
                "</td><td>" +
                format(b) +
                "</td><td>" +
                diff +
                "</td></tr>"
              );
            })
            .join("") +
          "</tbody></table><p>변화는 현재 값에서 기준 값을 뺀 결과입니다. 측정값이 없으면 대시(—)로 표시합니다.</p>";
      } catch (err) {
        if (ticket === compareId) body.textContent = err.message;
      }
    };
    base.onchange();
  }
  return {
    resume() {
      if (visible) return;
      visible = true;
      refresh();
    },
    pause() {
      visible = false;
      revision++;
      clearTimeout(timer);
    },
  };
}
