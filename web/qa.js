import { closeChoice, enhanceChoices, syncChoice } from "./choices.js";

const $ = (s, root = document) => root.querySelector(s);
const show = (s, state) => ($(s).hidden = !state);
const text = (s, value) => ($(s).textContent = value ?? "");
const icon = (name) =>
  `<svg class="ic" aria-hidden="true"><use href="/line.svg#${name}"></use></svg>`;
const escape = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({
        "&": "&amp;",
        "<": "&lt;",
        ">": "&gt;",
        '"': "&quot;",
        "'": "&#39;",
      })[c],
  );
const format = (x) => Number(x.toFixed(1)).toLocaleString("ko-KR");
const rate = (x) => (Number.isFinite(x) ? format(x) + "%" : "—");
const duration = (x) =>
  !Number.isFinite(x)
    ? "—"
    : x >= 1000
      ? (x / 1000).toFixed(2) + "초"
      : Math.round(x).toLocaleString("ko-KR") + "ms";
const when = (x) =>
  new Intl.DateTimeFormat("ko-KR", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(x));
const pageParams = () => new URL(location.href).searchParams;
let commonOnly = false;
const hasExplorer = () => !!run?.summary?.explored;
const playwrightMethod = () => (commonOnly ? "generic" : "playwright");
const legacyMethod = () => (commonOnly ? "assisted" : "hybrid");
const baseMethod = () => (hasExplorer() ? legacyMethod() : playwrightMethod());
const combinedMethod = () =>
  hasExplorer() ? (commonOnly ? "explored" : "verified") : legacyMethod();
const methodNames = () =>
  hasExplorer() ? ["기존 AI", "AI + DOM"] : ["Playwright", "AI 결합"];
const endpoint = "/api/qa";
const runPath = (id) => endpoint + "/" + encodeURIComponent(id);
const dataPage = (id, selected) => {
  const params = new URLSearchParams();
  if (id) params.set("run", id);
  if (selected) params.set("case", selected);
  if (id && run?.id === id && run.mode === "fold" && run.summary) {
    if (commonOnly) params.set("scope", "common");
    else if (hasExplorer()) params.set("scope", "full");
  }
  return location.pathname + (params.size ? "?" + params : "");
};
const statusText = {
  complete: "검사 완료",
  failed: "검사 실패",
  running: "검사 중",
};
let catalog,
  run,
  current,
  refreshTimer,
  request = 0,
  saving = false;

for (const node of document.querySelectorAll("[data-icon]"))
  node.outerHTML = icon(node.dataset.icon);
enhanceChoices($("#history"));

async function api(path, method = "GET", body) {
  const res = await fetch(path, {
    method,
    headers: { "X-Framepick": "local", "Content-Type": "application/json" },
    body: body && JSON.stringify(body),
    cache: "no-store",
  }).catch(() => {
    throw Error("로컬 Framepick 서버에 연결할 수 없습니다.");
  });
  const data = await res.json().catch(() => null);
  if (!res.ok || !data)
    throw Error(
      typeof data?.detail === "string"
        ? data.detail
        : "검사 요청을 처리하지 못했습니다.",
    );
  return data;
}

function warning(msg, retry = false) {
  text("#warning span", msg);
  show("#warning", !!msg);
  show("#retry", retry);
}

function updateButtons() {
  const busy = saving || !!catalog?.active;
  $("#new-run").disabled = busy || !catalog?.ready;
  $("#fold").disabled = busy || !catalog?.ready || !catalog.fold_ready;
  $("#remove").disabled = saving;
  $("#track").disabled = saving;
  show("#active", catalog?.active && catalog.active.id !== run?.id);
  if (catalog?.active) $("#active").href = dataPage(catalog.active.id);
}

function updateHistory(selected) {
  const picker = $("#run");
  picker.replaceChildren(
    ...catalog.runs.map(
      (r) => new Option(r.title + " · " + when(r.created), r.id),
    ),
  );
  picker.value = selected;
  syncChoice(picker);
  show("#history", catalog.runs.length);
  text(".model", catalog.model);
  const unavailable = !catalog.ready
    ? "검사를 시작하려면 로컬 AI 모델을 먼저 설치하세요."
    : !catalog.fold_ready
      ? "Fold를 재검사하려면 테스트 서버 두 개를 실행하세요."
      : "";
  show("#availability", unavailable);
  text("#availability", unavailable);
}

function updateStatus() {
  text("#state", statusText[run?.status]);
  $("#state").dataset.status = run?.status ?? "";
  show("#remove", run && run.status !== "running");
  show("#mlflow", false);
  if (run?.mlflow) {
    const link = new URL(run.mlflow, location.href);
    if (
      ["http:", "https:"].includes(link.protocol) &&
      ["127.0.0.1", "localhost"].includes(link.hostname)
    ) {
      $("#mlflow").href = link;
      show("#mlflow", true);
    }
  }
  show("#tracking", run?.tracking_error);
  text("#tracking span", run?.tracking_error);
  text(
    "#scope",
    run
      ? (run.mode === "fold"
          ? "Fold · "
          : run.auto
            ? "AI 동작 선택 · "
            : "로컬 웹 · ") + run.model
      : "",
  );
  show("#progress-panel", run?.status === "running");
  show("#report", run?.status === "complete");
  show("#notice", !run);
  if (!run) {
    text(
      "#notice",
      "아직 검사 기록이 없습니다. 새 검사에서 개발 서버를 확인하거나 Fold를 재검사하세요.",
    );
  } else if (run.status === "running") {
    text("#progress-heading", run.phase || "검사를 준비하고 있습니다.");
    text("#counter", run.total ? run.done + " / " + run.total : "");
    const bar = $("#progress-bar");
    if (run.total) {
      bar.max = run.total;
      bar.value = run.done || 0;
    } else bar.removeAttribute("value");
  } else if (run.status === "failed") {
    warning(run.error || "검사를 마치지 못했습니다.");
  } else {
    renderSummary();
    renderBrowser();
  }
  updateButtons();
}

// Keep a completed report in place while checking another run's progress.
async function refresh(id = pageParams().get("run"), manual = false) {
  clearTimeout(refreshTimer);
  const token = ++request;
  try {
    const next = await api(endpoint);
    if (token !== request) return;
    const selected = next.runs.find((r) => r.id === id)?.id || next.runs[0]?.id;
    const changed = run?.id !== selected;
    const load = selected && (changed || manual || run.status === "running");
    const detail = load ? await api(runPath(selected)) : selected ? run : null;
    if (token !== request) return;
    catalog = next;
    run = detail;
    warning("");
    if (
      changed ||
      manual ||
      !selected ||
      $("#run").options.length !== next.runs.length
    )
      updateHistory(selected);
    if (load || !selected) {
      const linked = selected === pageParams().get("run");
      const caseId = linked && pageParams().get("case");
      const scope = linked && pageParams().get("scope");
      commonOnly =
        run?.mode === "fold" &&
        (scope === "common" || (scope !== "full" && hasExplorer()));
      history.replaceState(null, "", dataPage(selected, caseId));
      updateStatus();
    } else updateButtons();
    if (id && selected !== id)
      warning("요청한 기록이 없어 최근 검사를 표시했습니다.");
    if (catalog.active || run?.status === "running")
      refreshTimer = setTimeout(() => refresh(selected), 1300);
  } catch (error) {
    if (token !== request) return;
    if (!run) show("#notice", false);
    warning(error.message, true);
    if (run) {
      $("#run").value = run.id;
      syncChoice($("#run"));
    }
  }
}

function metric(title, key, rows) {
  const time = key === "total_ms";
  const values = rows.map((r) => r[key]);
  const delta = values[1] - values[0];
  const change = values.every(Number.isFinite)
    ? delta === 0
      ? "동일"
      : (delta > 0 ? "+" : "−") +
        (time ? duration(Math.abs(delta)) : format(Math.abs(delta)) + "%p")
    : "";
  const good = key === "recall" ? delta > 0 : delta < 0;
  const group = rows
    .map((r, i) => {
      const count =
        key === "recall" ? [r.tp, r.tp + r.fn] : [r.fp, r.fp + r.tn];
      return `<div class="pair"><span>${methodNames()[i]}</span>
      <small>${time ? "" : count.join(" / ")}</small>
      <b>${time ? duration(r[key]) : rate(r[key])}</b></div>`;
    })
    .join("");
  return `<section><div class="bar"><h3>${title}</h3><span class="delta ${!change || !delta ? "" : good ? "good" : "bad"}">${change}</span></div>${group}</section>`;
}

function renderSummary() {
  const { load_ms, elapsed_ms, generic, assisted } = run.summary;
  const fold = run.mode === "fold";
  const canSwitch = !!(fold && generic && assisted);
  if (!canSwitch) commonOnly = false;
  show("#scope-picker", canSwitch);
  for (const button of document.querySelectorAll("[data-scope]"))
    button.setAttribute(
      "aria-pressed",
      (button.dataset.scope === "common") === commonOnly,
    );
  const keys = [baseMethod(), combinedMethod()];
  const rows = keys.map((key) => run.summary[key]);
  const counts = (key) => run.cases.filter((x) => x[key].defect).length;
  const alertBox = `<section><h3>결함 의심 항목</h3>${keys
    .map(
      (key, i) =>
        `<div class="pair"><span>${methodNames()[i]}</span><b>${counts(key)}건</b></div>`,
    )
    .join("")}</section>`;
  $("#metrics").innerHTML =
    (fold
      ? metric("결함 탐지율", "recall", rows) + metric("오탐률", "fpr", rows)
      : alertBox) + metric("전체 검증 시간", "total_ms", rows);
  $("#metrics").classList.toggle("custom", !fold);
  renderRegression();
  if (hasExplorer()) {
    renderExplorerCriteria(fold, rows);
    return;
  }
  show("#comparison-note", fold && generic && assisted);
  if (fold && generic && assisted) {
    const found = rows[1].tp - rows[0].tp,
      falseAlarms = rows[1].fp - rows[0].fp;
    text(
      "#comparison-note",
      (commonOnly
        ? "공통 검사에 AI를 더하면"
        : "시나리오 검사까지 작성한 뒤 AI를 더하면") +
        " · 추가 탐지 " +
        found +
        "건 · 추가 오탐 " +
        falseAlarms +
        "건",
    );
  }
  text(
    "#criteria summary",
    fold ? "판정 기준과 공통 검사 비교" : "판정·시간 기준",
  );
  const table = (values) =>
    values
      .map(
        (r, i) =>
          `<tr><th scope="row">${methodNames()[i]}</th><td>${rate(r.recall)}</td><td>${rate(r.fpr)}</td><td>${duration(r.total_ms)}</td></tr>`,
      )
      .join("");
  $("#criteria div").innerHTML = `
    <p>AI 결합은 Playwright나 ${escape(run.model)} 중 하나라도 결함을 발견하면 알립니다. AI가 판단을 보류한 경우 Playwright 결과를 유지합니다.</p>
    <p>${
      fold
        ? "탐지율은 결함이 재현된 항목 중 발견한 비율이고, 오탐률은 정상 항목 중 잘못 경고한 비율입니다."
        : "직접 실행한 검사에는 별도 정답이 없어 탐지율과 오탐률을 계산하지 않습니다."
    }</p>
    <p>같은 조작 기록에서 각 방식의 검증 시간을 계산했습니다. AI 결합의 전체 시간에는 모델 준비 ${duration(load_ms)}가 포함되며 항목별 시간에서는 제외됩니다. 실제 실행 시간은 ${duration(elapsed_ms)}입니다.</p>
    ${
      fold && generic && assisted
        ? `
      <h3>공통 검사 기준</h3>
      <p>페이지 오류, 너비 초과, 포커스된 입력란 가림 등 공통 검사만 적용한 값과 여기에 AI를 더한 값을 비교합니다.</p>
      <table>
        <thead><tr><th scope="col">공통 검사</th><th scope="col">탐지율</th><th scope="col">오탐률</th><th scope="col">검증 시간</th></tr></thead>
        <tbody>${table([generic, assisted])}</tbody>
      </table>`
        : ""
    }
  `;
}

function renderExplorerCriteria(fold, rows) {
  const { load_ms, elapsed_ms } = run.summary;
  const held = run.cases.filter((c) => c.probe?.defect == null).length;
  const delta = (after, before) => {
    const n = after - before;
    return n === 0
      ? "변화 없음"
      : Math.abs(n) + "건 " + (n > 0 ? "증가" : "감소");
  };
  show("#comparison-note", true);
  text(
    "#comparison-note",
    fold
      ? "탐지 " +
          delta(rows[1].tp, rows[0].tp) +
          " · 오탐 " +
          delta(rows[1].fp, rows[0].fp) +
          " · DOM 판정 보류 " +
          held +
          "건"
      : "직접 실행한 검사에는 별도 정답이 없어 탐지율과 오탐률을 계산하지 않습니다.",
  );
  text(
    "#criteria summary",
    fold ? "판정 기준과 Playwright 단독 결과" : "판정 기준과 검증 시간",
  );
  const comparisons = [run.summary[playwrightMethod()], ...rows];
  const labels = ["Playwright", ...methodNames()];
  const wall = fold && commonOnly && run.wall?.metrics;
  const independent = wall && ["assisted.wall_ms", "explored.wall_ms", "explored.with_replay_ms"]
    .every(k => Number.isFinite(wall[k]));
  const link = independent && /^http:\/\/127\.0\.0\.1:\d+\/#\/experiments\/\d+\/runs\/[0-9a-f]{32}$/.test(run.wall.url);
  $("#criteria div").innerHTML = `
    <p>기존 방식에서는 Qwen이 모든 조작의 전후 화면을 비교합니다. 개선한 방식에서는 Qwen이 기대 동작과 조작 순서에 맞는 검사 방법을 고르고 브라우저가 실제 요소의 상태를 측정합니다. DOM에서 판정을 보류할 때만 기존 화면 판정을 사용합니다.</p>
    <p>두 방식 모두 선택한 범위의 Playwright 경고를 유지합니다. 공통 검사는 페이지 오류, 가로 넘침, 입력란 가림을 확인합니다.</p>
    <p>같은 조작 기록에서 방식별 검증 시간을 계산했습니다. 두 방식의 합계에는 모델 준비 ${duration(load_ms)}가 포함됩니다. AI + DOM은 판정을 보류한 항목에만 이미지 분석 시간을 더합니다. 회귀 테스트 생성과 실행은 별도로 측정했습니다. 전체 실험에 ${duration(elapsed_ms)}가 걸렸습니다.</p>
    ${
      fold
        ? `
      ${independent ? `<h3>각 방식을 따로 실행한 시간</h3>
        <p>기존 AI ${duration(wall["assisted.wall_ms"])} · AI + DOM ${duration(wall["explored.wall_ms"])} · AI + DOM에 회귀 테스트 생성과 두 버전 재실행까지 포함하면 ${duration(wall["explored.with_replay_ms"])}입니다.</p>
        <p>모델과 브라우저를 각각 다시 시작했습니다. 화면 준비부터 기준 판정과 종료까지 포함합니다.
        ${link ? `<a href="${escape(run.wall.url)}" target="_blank" rel="noreferrer">독립 측정 결과 보기</a>` : ""}</p>` : ""}
      <h3>${commonOnly ? "공통 검사만" : "시나리오 검사 포함"}</h3>
      <p>탐지율은 재현된 결함 중 발견한 비율이고 오탐률은 정상 동작 중 잘못 경고한 비율입니다. 항목 필터는 AI + DOM 결과가 기준입니다.</p>
      <table>
        <thead><tr><th scope="col">방법</th><th scope="col">탐지율</th><th scope="col">오탐률</th><th scope="col">검증 시간</th></tr></thead>
        <tbody>${comparisons
          .map(
            (r, i) =>
              `<tr><th scope="row">${labels[i]}</th><td>${rate(r.recall)}</td><td>${rate(r.fpr)}</td><td>${duration(r.total_ms)}</td></tr>`,
          )
          .join("")}</tbody>
      </table>`
        : ""
    }
  `;
}

const reproduced = (r) => r.before === "fail" && r.after === "pass";
const replayStatus = (value) =>
  ({ fail: "실패", pass: "통과", error: "실행 오류" })[value] || "미실행";
function renderRegression() {
  const regression = run.regression;
  show("#regression", !!regression);
  if (!regression) return;
  const { generated, results, ms } = regression;
  const fold = run.mode === "fold";
  const link = $("#download-tests");
  show("#download-tests", generated > 0);
  if (generated > 0) link.href = runPath(run.id) + "/regression.mjs";
  else link.removeAttribute("href");
  show("#regression details", generated > 0);
  if (!generated) {
    text("#replay-stats", "이번 검사에서 생성한 테스트가 없습니다.");
    return;
  }
  const passed = results.filter(reproduced).length;
  text(
    "#replay-stats",
    fold
      ? `수정 전 실패 → 수정 후 통과 ${passed} / ${generated}건 · 생성 및 실행 ${duration(ms)}`
      : `${generated}건 생성 · 직접 실행 필요`,
  );
  text(
    "#regression summary",
    fold ? "수정 전후 실행 결과와 사용법" : "개발 서버에서 실행하는 방법",
  );
  const scenarioLink = (result) => {
    const same = run.cases.filter((c) => c.scenario === result.scenario);
    const item =
      same.find(
        (c) => c.probe?.defect === true && c.probe.kind === result.kind,
      ) || same[0];
    if (!item) return escape(result.scenario);
    return `<button type="button" class="sub" data-replay-case="${escape(item.id)}">${escape(item.title)}</button>`;
  };
  const replayCell = (status, time) =>
    `<td>${replayStatus(status)}<small>${duration(time)}</small></td>`;
  $("#regression details div").innerHTML = `
    ${
      fold
        ? `
      <p>DOM으로 결함을 확인한 동작의 회귀 테스트를 두 버전에서 실행했습니다. 수정 전 실패하고 수정 후 통과한 경우만 재현 성공으로 셉니다. 실행 오류는 실패와 구분합니다.</p>
      <table>
        <thead><tr><th scope="col">생성한 테스트</th><th scope="col">수정 전</th><th scope="col">수정 후</th></tr></thead>
        <tbody>${results
          .map(
            (r) => `<tr>
          <th scope="row">${scenarioLink(r)}</th>
          ${replayCell(r.before, r.before_ms)}${replayCell(r.after, r.after_ms)}
        </tr>`,
          )
          .join("")}</tbody>
      </table>`
        : ""
    }
    <p>파일을 Framepick 프로젝트 최상위 폴더에 <code>regression.mjs</code>로 저장하고, 코드를 확인한 뒤 그 폴더에서 실행하세요.</p>
    ${
      fold
        ? `<p>Fold 비교 서버를 실행한 상태에서 수정 후 버전을 검사합니다. 수정 전 버전은 명령 앞에 <code>FRAMEPICK_QA_PORT=4731</code>을 붙입니다.</p>
         <code class="command">node --test regression.mjs</code>`
        : `<p>개발 서버 주소를 <code>FRAMEPICK_QA_URL</code>로 지정합니다. 전체 조작 순서에서 두 번째 동작이 텍스트 입력이면 <code>FRAMEPICK_QA_FILL_2</code>에 테스트 값을 넣으세요. 파일에서 선택자를 가린 경우에는 <code>FRAMEPICK_QA_SELECTOR_2</code>처럼 해당 동작 번호에 맞춰 선택자를 지정합니다.</p>
         <code class="command">FRAMEPICK_QA_URL='http://localhost:3000/' node --test regression.mjs</code>`
    }
  `;
}

const hasTruth = (c) => typeof c.truth === "boolean";
const filters = [
  ["all", "전체", () => true],
  ["detected", "결함 의심", (c) => c[combinedMethod()].defect],
  [
    "added",
    "AI 추가 경고",
    (c) => c[combinedMethod()].defect && !c[baseMethod()].defect,
  ],
  [
    "removed",
    "제외된 경고",
    (c) => !c[combinedMethod()].defect && c[baseMethod()].defect,
  ],
  ["miss", "미탐", (c) => c.truth === true && !c[combinedMethod()].defect],
  ["false", "오탐", (c) => c.truth === false && c[combinedMethod()].defect],
];
function outcome(c) {
  const alert = c[combinedMethod()].defect;
  if (alert && c.truth === false) return ["오탐", "bad"];
  if (!alert && c.truth === true) return ["미탐", "bad"];
  if (alert) return [hasTruth(c) ? "결함 탐지" : "확인 필요", "issue"];
  return ["통과", "good"];
}

// These are labels for the versioned demo scenarios, never detection rules.
// The exact goal sent to the local model is also visible in the case details.
const foldGoals = {
  "lane-bottom": "‘검토 중’ 열로 옮기면 그 열의 카드가 즉시 보여야 합니다.",
  "lane-top": "‘검토 중’ 열로 옮기면 그 열의 카드가 즉시 보여야 합니다.",
  "ime-confirm":
    "한글 조합을 확정해도 작업이 열리지 않고 검색 입력란과 결과가 그대로 보여야 합니다.",
  "open-result":
    "선택된 검색 결과에서 Enter를 누르면 해당 작업의 상세 화면이 열려야 합니다.",
  "search-shift":
    "검색 결과가 하나만 남아도 입력 중인 검색창의 위치가 유지되어야 합니다.",
  "keyboard-field":
    "키보드가 올라와도 체크리스트 입력란 전체가 키보드 위에 보여야 합니다.",
  "draft-shortcut":
    "새 프로젝트의 이름을 쓰다가 Ctrl+K를 눌러도 창과 입력한 이름이 유지되어야 합니다.",
  "swipe-drag":
    "카드 위에서 300ms 멈췄다가 위로 밀면 카드를 집지 않고 열이 스크롤되어야 합니다.",
  "focus-return":
    "검색창을 닫으면 처음에 눌렀던 검색 버튼으로 키보드 포커스가 돌아와야 합니다.",
  "checklist-edit":
    "체크리스트를 편집하는 동안 입력란이 온전히 보이고 포커스와 입력값이 유지되어야 합니다.",
};
function revision(c) {
  const revisions = run.protocol?.revisions;
  if (run.mode !== "fold" || revisions?.length !== 2) return "";
  return (
    ["수정 전", "수정 후"][
      revisions.findIndex((hash) => hash.startsWith(c.version))
    ] || ""
  );
}
let visible = [];
function filterList(key, selected) {
  for (const button of document.querySelectorAll("[data-filter]"))
    button.setAttribute("aria-pressed", button.dataset.filter === key);
  visible = run.cases.filter(filters.find(([k]) => k === key)[2]);
  show("#no-results", !visible.length);
  show("#review", visible.length);
  $("#case-list").innerHTML = visible
    .map((c, i) => {
      const [label, kind] = outcome(c);
      return `<button data-row="${i}" type="button">
      <span class="bar"><span class="outcome ${kind}">${label}</span><small>${revision(c)} ${escape(c.version)}</small></span>
      <span>${escape(c.title)}</span></button>`;
    })
    .join("");
  if (visible.length)
    chooseCase(
      Math.max(
        0,
        visible.findIndex((c) => c.id === selected),
      ),
    );
}

function renderBrowser() {
  text("#count", run.cases.length);
  const available =
    run.mode === "fold"
      ? filters.filter(([key]) => key !== "removed" || hasExplorer())
      : [];
  $("#filters").innerHTML = available
    .map(
      ([key, label, test]) =>
        `<button data-filter="${key}" aria-pressed="false">${key === "added" && hasExplorer() ? "새 경고" : label} <span>${run.cases.filter(test).length}</span></button>`,
    )
    .join("");
  $("#review").classList.toggle("single", run.cases.length === 1);
  filterList("all", pageParams().get("case"));
}

function shotUrl(src) {
  const url = new URL(src, location.href);
  return url.origin === location.origin ? escape(url.href) : "";
}

function method(c, key) {
  const v = c[key];
  let desc = v.defect ? "결함 의심" : "통과",
    cls = v.defect ? "issue" : "good";
  if (hasTruth(c) && v.defect !== c.truth) {
    desc = c.truth ? "미탐" : "오탐";
    cls = "bad";
  } else if (c.truth && v.defect) desc = "결함 탐지";
  return `<div class="method">
    <span>${methodNames()[Number(key === combinedMethod())]}</span>
    <b class="${cls}">${desc}</b><small>${duration(v.ms)}</small></div>`;
}
const probeLabels = {
  "input-stable": "입력란 위치",
  "input-visible": "입력란 가림",
  "edit-retained": "편집 상태 유지",
  "dialog-changed": "대화상자 전환",
  "dialog-open": "대화상자 열기",
  "items-visible": "목록 항목 노출",
  "focus-return": "포커스 복원",
  scroll: "스크롤 이동",
  unknown: "검사 방법 미정",
};
function probeExplanation(item) {
  if (!hasExplorer() || !item.probe) return "";
  const p = item.probe;
  const state =
    p.defect == null ? "판정 보류" : p.defect ? "결함 의심" : "통과";
  const replay = run.regression?.results.find(
    (r) => r.scenario === item.scenario,
  );
  return `<section class="explanation probe">
    <h4>DOM 재검증 · ${state}<small>탐색 ${duration(p.plan_ms)} · 재검증 ${duration(p.ms)}</small></h4>
    <p>${escape(probeLabels[p.kind] || p.kind)} · ${escape(p.reason)}</p>
    ${p.defect == null ? "<p>DOM에서 결론을 내릴 수 없어 기존 AI 화면 판정을 사용했습니다.</p>" : ""}
    ${replay ? `<p>회귀 테스트 · 수정 전 ${replayStatus(replay.before)} → 수정 후 ${replayStatus(replay.after)}</p>` : ""}
  </section>`;
}
function chooseCase(index) {
  const item = visible[index];
  if (!item) return;
  current = item;
  history.replaceState(null, "", dataPage(run.id, item.id));
  for (const button of document.querySelectorAll("[data-row]")) {
    const active = Number(button.dataset.row) === index;
    button.setAttribute("aria-current", active);
    if (!active) continue;
    const list = $("#case-list");
    const a = button.getBoundingClientRect(),
      b = list.getBoundingClientRect();
    if (a.top < b.top) list.scrollTop += a.top - b.top;
    if (a.bottom > b.bottom) list.scrollTop += a.bottom - b.bottom;
  }
  const shots = ["before", "after"]
    .map((key, i) => {
      const caption = i ? "조작 후" : "조작 전";
      return `<button type="button" class="shot" data-shot="${key}" aria-label="${caption} 화면 확대">
      <span>${caption}${icon("Expand")}</span>
      <img alt="${caption} 화면" src="${shotUrl(item[key])}" /></button>`;
    })
    .join("");
  const navigator =
    run.cases.length > 1
      ? `
    <div class="paging">
      <span>${index + 1} / ${visible.length}</span>
      <button type="button" data-page="-1" class="icon" aria-label="이전 항목" ${index === 0 ? "disabled" : ""}>${icon("ChevronLeft")}</button>
      <button type="button" data-page="1" class="icon" aria-label="다음 항목" ${index === visible.length - 1 ? "disabled" : ""}>${icon("ChevronRight")}</button>
    </div>`
      : "";
  const title = hasTruth(item)
    ? item.truth
      ? "결함 재현"
      : "정상 확인"
    : "로컬 검사";
  const evidence = item.evidence ? `<p>${escape(item.evidence)}</p>` : "";
  const activeChecks = item.checks.filter(
    (c) => !commonOnly || c.source === "common",
  );
  const checks = activeChecks
    .map(
      (check) =>
        `<li class="${check.passed ? "" : "failed"}">
      ${icon(check.passed ? "CircleCheck" : "CircleAlert")}
      <div><b>${check.passed ? "통과" : "실패"} · ${escape(check.label)}</b>
      <small>${check.source === "common" ? "공통" : "시나리오"}</small>
      <p>${escape(check.detail)}</p></div></li>`,
    )
    .join("");
  const aiLabel =
    item.ai.defect == null
      ? "판단 보류"
      : hasTruth(item) && item.ai.defect !== item.truth
        ? item.truth
          ? "AI 미탐"
          : "AI 오탐"
        : item.ai.defect
          ? "결함 의심"
          : "통과";
  const target =
    item.scenario &&
    run.mode === "fold" &&
    run.cases.find(
      (c) => c.scenario === item.scenario && c.version !== item.version,
    );
  const goal = run.mode === "fold" && foldGoals[item.scenario];
  $("#inspection").innerHTML = `
    <div class="bar case-header">
      <h3 id="case-title">${escape(item.title)}</h3>${navigator}
    </div>
    <div class="context">
      <span>${escape(item.engine)} · ${escape(item.viewport.width)} × ${escape(item.viewport.height)} · ${revision(item)} ${escape(item.version)}</span>
      ${target ? `<button class="sub" type="button" data-counterpart="${escape(target.id)}">${icon("ArrowLeftRight")}${revision(target) || "다른 버전"} 보기</button>` : ""}
    </div>
    <p class="goal">${escape(goal || item.goal)}</p>
    ${run.auto ? `<p class="planned-action">AI가 선택한 동작 · ${escape(item.steps.join(" → "))}</p>` : ""}
    <div class="methods">${method(item, baseMethod())}${method(item, combinedMethod())}</div>
    <div class="evidence"><b>${title}</b>${evidence}</div>
    <div class="shots">${shots}</div>
    ${probeExplanation(item)}
    <section class="explanation">
      <h4>${hasExplorer() ? "기존 AI · " : ""}${escape(run.model)} · ${aiLabel}<small>${duration(item.ai.ms)}</small></h4>
      <p>모델 응답 · ${escape(item.ai.reason)}</p>
    </section>
    <details ${activeChecks.some((c) => !c.passed) ? "open" : ""}>
      <summary>Playwright 확인 조건 ${activeChecks.filter((c) => c.passed).length}/${activeChecks.length} 통과</summary>
      <ul class="checks">${checks}</ul>
    </details>
    ${
      item.steps.length || item.note
        ? `<details>
      <summary>재현 순서</summary>
      <ol>${item.steps.map((step) => `<li>${escape(step)}</li>`).join("")}</ol>
      <p>${escape(item.note)}</p>
      ${goal ? `<p lang="en">${escape(item.goal)}</p>` : ""}
    </details>`
        : ""
    }
  `;
}

$("#scope-picker").onclick = (e) => {
  const button = e.target.closest("[data-scope]");
  if (!button || button.getAttribute("aria-pressed") === "true") return;
  commonOnly = button.dataset.scope === "common";
  renderSummary();
  renderBrowser();
};
$("#regression").onclick = (e) => {
  const button = e.target.closest("[data-replay-case]");
  if (!button) return;
  filterList("all", button.dataset.replayCase);
  const title = $("#case-title");
  title.tabIndex = -1;
  title.focus({ preventScroll: true });
  $("#inspection").scrollIntoView({ block: "start" });
};
$("#filters").onclick = (e) => {
  const button = e.target.closest("[data-filter]");
  if (button) filterList(button.dataset.filter, current?.id);
};
$("#case-list").onclick = (e) => {
  const button = e.target.closest("[data-row]");
  if (button) chooseCase(Number(button.dataset.row));
};
function adjacent(offset) {
  const index = visible.indexOf(current) + offset;
  if (!visible[index]) return;
  chooseCase(index);
  const button = $(`[data-page="${offset}"]`);
  (button.disabled ? $(`[data-page="${-offset}"]`) : button)?.focus({
    preventScroll: true,
  });
}
function photo(key) {
  const dlg = $("#photo");
  const title = key === "before" ? "조작 전" : "조작 후";
  text("#photo-title", current.title + " · " + title);
  $("#swap").dataset.shot = key === "before" ? "after" : "before";
  text("#swap", key === "before" ? "조작 후 보기" : "조작 전 보기");
  const img = $("#photo img");
  img.src =
    new URL(current[key], location.href).origin === location.origin
      ? current[key]
      : "";
  img.alt = title + " 화면";
  if (!dlg.open) dlg.showModal();
  dlg.scrollTop = 0;
}
$("#inspection").onclick = (e) => {
  const button = e.target.closest("button");
  if (button?.dataset.counterpart) {
    const selected = button.dataset.counterpart;
    const match = visible.findIndex((c) => c.id === selected);
    if (match < 0) filterList("all", selected);
    else chooseCase(match);
    $("[data-counterpart]")?.focus({ preventScroll: true });
  }
  if (button?.dataset.page) adjacent(Number(button.dataset.page));
  if (button?.dataset.shot) photo(button.dataset.shot);
};
$("#swap").onclick = (e) => photo(e.currentTarget.dataset.shot);
document.addEventListener("keydown", (e) => {
  if (
    e.altKey ||
    e.metaKey ||
    e.ctrlKey ||
    !["ArrowLeft", "ArrowRight"].includes(e.key)
  )
    return;
  if ($("#photo").open)
    return photo(e.key === "ArrowLeft" ? "before" : "after");
  if (
    $("#report").hidden ||
    $("#review").hidden ||
    $("dialog[open]") ||
    $(".choice-list")
  )
    return;
  if (e.target.closest("#filters")) return;
  adjacent(e.key === "ArrowLeft" ? -1 : 1);
});
$("#run").onchange = (e) => refresh(e.currentTarget.value);
$("#reload").onclick = $("#retry").onclick = () =>
  refresh(pageParams().get("run"), true);
for (const button of document.querySelectorAll(".close"))
  button.onclick = () => button.closest("dialog").close();
for (const dialog of document.querySelectorAll("dialog")) {
  dialog.addEventListener("close", () => closeChoice());
  dialog.addEventListener("cancel", (e) => {
    if (saving) e.preventDefault();
  });
}

// Keep the form separate from report updates so a polling tick never erases edits.
const setup = $("#setup"),
  confirm = $("#confirm"),
  form = $("#form");
const actions = {
  click: "클릭",
  fill: "텍스트 입력",
  press: "키 누르기",
  scroll: "스크롤",
};
const checks = {
  visible: "표시됨",
  hidden: "숨겨짐",
  inViewport: "화면 안에 있음",
  focused: "포커스됨",
  stable: "위치 유지",
  atTop: "맨 위에 있음",
  value: "입력값 일치",
  countMax: "최대 개수",
};
const keys = [
  "Enter",
  "Tab",
  "Escape",
  "Space",
  "Backspace",
  "ArrowDown",
  "ArrowUp",
  "ArrowLeft",
  "ArrowRight",
  "End",
  "Home",
  "Shift+Tab",
  "Control+k",
];
let seq = 0;
function updateAddButtons() {
  $("#add-step").disabled = $("#steps").children.length >= 8;
  $("#add-check").disabled = $("#checks").children.length >= 8;
}
function addLine(step) {
  const group = step ? $("#steps") : $("#checks");
  if (group.children.length >= 8) return;
  const id = ++seq;
  const line = document.createElement("div");
  line.className = "line";
  line.innerHTML = `<select id="type-${id}" aria-label="${step ? "동작" : "확인 조건"}">${Object.entries(
    step ? actions : checks,
  )
    .map(([key, label]) => `<option value="${key}">${label}</option>`)
    .join("")}</select>
    <input class="selector" type="text" required maxlength="200" spellcheck="false" autocomplete="off" aria-label="CSS 선택자" placeholder="CSS 선택자" />
    <div class="arg" hidden></div>
    <button type="button" class="icon" aria-label="${step ? "동작" : "조건"} 삭제">${icon("X")}</button>`;
  group.append(line);
  enhanceChoices(line);
  const type = $("select", line),
    selector = $(".selector", line),
    arg = $(".arg", line);
  type.onchange = () => {
    const kind = type.value;
    selector.required = kind !== "scroll";
    selector.placeholder = selector.required
      ? "CSS 선택자"
      : "선택자 생략 시 전체 화면";
    let control;
    if (kind === "press") {
      control = document.createElement("select");
      control.id = "key-" + id;
      control.setAttribute("aria-label", "누를 키");
      control.replaceChildren(...keys.map((key) => new Option(key, key)));
    } else if (["scroll", "countMax", "fill", "value"].includes(kind)) {
      control = document.createElement("input");
      control.autocomplete = "off";
      control.maxLength = 400;
      if (["scroll", "countMax"].includes(kind)) {
        control.type = "number";
        control.required = true;
        control.min = kind === "scroll" ? "-5000" : "0";
        control.max = kind === "scroll" ? "5000" : "9999999";
      }
      control.placeholder = {
        scroll: "이동 거리(px)",
        countMax: "최대 개수",
        fill: "입력값",
        value: "기대하는 값",
      }[kind];
      control.setAttribute("aria-label", control.placeholder);
    }
    arg.hidden = !control;
    arg.replaceChildren(...(control ? [control] : []));
    if (control) enhanceChoices(arg);
  };
  $(".icon", line).onclick = () => {
    line.remove();
    updateAddButtons();
    $(step ? "#add-step" : "#add-check").focus();
  };
  updateAddButtons();
  selector.focus();
}
$("#add-step").onclick = () => addLine(true);
$("#add-check").onclick = () => addLine(false);
const manualPlaceholder = $("#goal").placeholder;
function toggleAuto() {
  const auto = $("#auto").checked;
  $("#goal").placeholder = auto
    ? "검색 버튼을 누르면 검색창이 열려야 합니다."
    : manualPlaceholder;
  $("#manual-steps").disabled = auto;
  show("#manual-steps", !auto);
}
$("#auto").onchange = toggleAuto;

function parseLines(group, field) {
  return Array.from($(group).children, (line) => {
    const type = $("select", line).value;
    const selector = $(".selector", line).value.trim();
    const value = $(".arg input, .arg select", line)?.value;
    if (!selector && type !== "scroll")
      throw Error("각 동작과 조건에 CSS 선택자를 입력하세요.");
    return {
      [field]: type,
      selector,
      ...(value === undefined ? {} : { value }),
    };
  });
}
function customRequest() {
  const url = $("#url").value.trim(),
    goal = $("#goal").value.trim();
  let site;
  try {
    site = new URL(url);
  } catch {
    throw Error("개발 서버 주소를 다시 확인하세요.");
  }
  if (
    site.protocol !== "http:" ||
    !["127.0.0.1", "localhost"].includes(site.hostname) ||
    Number(site.port) < 1024 ||
    site.username ||
    site.password
  )
    throw Error(
      "http://localhost:3000처럼 1024 이상 포트를 포함한 로컬 HTTP 주소를 입력하세요.",
    );
  if (
    [...site.searchParams.keys()].some((key) =>
      /token|secret|password|authorization|passwd|api.?key/i.test(key),
    )
  )
    throw Error("인증 정보가 들어 있는 주소는 사용할 수 없습니다.");
  if (!goal) throw Error("확인할 동작을 입력하세요.");
  return {
    mode: "custom",
    url,
    goal,
    viewport: form.elements.viewport.value,
    auto: $("#auto").checked,
    steps: $("#auto").checked ? [] : parseLines("#steps", "action"),
    checks: parseLines("#checks", "kind"),
  };
}
async function save(dialog, action) {
  if (saving) return;
  saving = true;
  updateButtons();
  const err = $(".form-error", dialog);
  if (err) err.textContent = "";
  const buttons = dialog.querySelectorAll('button[type="submit"], .close');
  buttons.forEach((button) => (button.disabled = true));
  try {
    const id = await action();
    dialog.close();
    await refresh(id, true);
  } catch (error) {
    err.textContent = error.message;
    err.scrollIntoView({ block: "nearest" });
  } finally {
    buttons.forEach((button) => (button.disabled = false));
    saving = false;
    updateButtons();
  }
}
function confirmAction(title, message, label, action) {
  text("#confirm-title", title);
  text("#confirm p", message);
  text("#confirm .form-error", "");
  text('#confirm button[type="submit"]', label);
  $("#confirm form").onsubmit = (e) => {
    e.preventDefault();
    save(confirm, action);
  };
  confirm.showModal();
}
$("#new-run").onclick = () => {
  text("#setup .form-error", "");
  $("#auto").checked = false;
  toggleAuto();
  setup.showModal();
  $("#url").focus();
};
form.onsubmit = (e) => {
  e.preventDefault();
  save(setup, async () => (await api(endpoint, "POST", customRequest())).id);
};
$("#fold").onclick = () =>
  confirmAction(
    "Fold 재검사",
    "Fold의 수정 전후 버전에서 같은 동작을 검사하고 DOM에서 확인한 결함을 회귀 테스트로 만들어 다시 실행합니다. 화면은 이 Mac에 저장하고 결과를 로컬 MLflow에 기록합니다.",
    "재검사 시작",
    async () => (await api(endpoint, "POST", { mode: "fold" })).id,
  );
$("#remove").onclick = () => {
  const { id, title, created } = run;
  confirmAction(
    "검사 기록 삭제",
    "‘" +
      title +
      " · " +
      when(created) +
      "’의 로컬 화면과 기록을 삭제합니다. MLflow에 저장된 결과는 유지됩니다.",
    "삭제",
    async () => {
      await api(runPath(id), "DELETE", {});
      return null;
    },
  );
};
$("#track").onclick = async () => {
  if (saving) return;
  saving = true;
  updateButtons();
  const id = run.id;
  try {
    await api(runPath(id) + "/track", "POST", {});
    if (run?.id === id) await refresh(id, true);
  } catch (e) {
    warning(e.message);
  } finally {
    saving = false;
    updateButtons();
  }
};
refresh();
