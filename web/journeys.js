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
const format = (x) => x.toLocaleString("ko-KR", { maximumFractionDigits: 2 });
const rate = (x) => (Number.isFinite(x) ? format(x) + "%" : "산출 불가");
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
const endpoint = "/api/journeys";
const runPath = (id) => endpoint + "/" + encodeURIComponent(id);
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
        : "탐색 요청을 처리하지 못했습니다.",
    );
  return data;
}

function warning(msg, retry = false) {
  text("#warning span", msg);
  show("#warning", !!msg);
  show("#retry", retry);
}

const methods = {
  previous: "기존 연속 탐색",
  single: "AI 단일 클릭",
  agent: "AI 연속 탐색",
  guided: "수동 경로 + AI",
};
const methodTitle = (k) =>
  current?.checked && k === "previous" ? "기존 기능 검사" :
  current?.checked && k === "agent" ? "계획 검증 · 원인별 복구" :
  current?.functional && k === "previous" ? "기존 검증 조건 추출" :
  current?.functional && k === "agent" ? "AI 계획 · Playwright 검증" :
  current?.compiled && k === "previous" ? "영역·계층 확인" :
  current?.compiled && k === "agent" ? "검증 조건 추출" :
  current?.scoped && k === "previous" ? "이력 기반 복구" :
  current?.scoped && k === "agent" ? "영역·계층 확인" :
  current?.memory && k === "previous" ? "기존 자동 복구" :
  current?.memory && k === "agent" ? "이력 기반 복구" :
  current?.resilient && k === "previous" ? "동작·의미 분리" :
  current?.resilient && k === "agent" ? "키보드·자동 복구" :
  current?.separate === true && k === "previous" ? "기존 재탐색" :
  current?.separate === true && k === "agent" ? "Playwright·AI 분리" :
  current?.recovery && k === "previous" ? "탐색 + 목적 검증" :
  current?.recovery && k === "agent" ? "목적 검증 + 재탐색" :
  current?.purpose && k === "previous" ? "기존 자동 탐색" :
  (current?.purpose || current?.verify_goal) && k === "agent" ? "탐색 + 목적 검증" :
  current?.discovery && k === "agent" ? "AI 경로 자동 발견" : methods[k];
const assertions = {
  arrival: "메뉴 링크를 따라 이동한 뒤 목적지가 보이는지 확인",
  "menu-return": "현재 메뉴만 닫고 상위 항목으로 포커스 복귀",
  blur: "창을 유지하고 입력란에서 포커스 해제",
  wrap: "첫 항목에서 마지막 항목으로 역방향 이동",
  "wrap-links": "열린 메뉴의 링크 사이에서 순환",
  "wrap-forward": "마지막 항목에서 첫 항목으로 이동",
  "focus-bound": "키보드 포커스 대상과 영역",
  "focus-order": "지정한 순서에서 포커스와 가시성 대조",
  "focus-visible": "포커스가 화면에 보이는지 확인",
  "focus-path": "숨은 영역을 건너뛰고 포커스 이동",
  "cancel-focus": "취소 버튼으로 포커스 이동",
  "focus-inside": "창 안에서 포커스 유지",
  "focus-move": "키보드 포커스 이동",
  focus: "지정한 요소에 포커스 이동",
  "focus-return": "실행한 버튼으로 포커스 복귀",
  "inside-dialog": "상위 대화상자 유지",
  "dialog-open": "대화상자 열림",
  "dialog-closed": "대화상자 닫힘",
  expanded: "메뉴 펼침",
  collapsed: "메뉴 또는 창 닫힘",
  visible: "대상 표시",
  hidden: "대상 숨김",
  unknown: "확인할 조건 불명확",
};
const build = (row) =>
  row.build === "before" ? "수정 전" : row.build === "after" ? "수정 후" : "";
const link = (id, row) => {
  const params = new URLSearchParams();
  if (id) params.set("run", id);
  if (row) params.set("case", row);
  return location.pathname + (params.size ? "?" + params : "");
};
let current,
  selected,
  evidenceMethod = "agent",
  firstView = false,
  step,
  timer,
  sequence = 0;
const counted = (value, unit) => Number.isInteger(value) ? format(value) + unit : "—";
const measures = (d) => [
  ...(current.separate === true ? [] : [["경로 도달", `${d.reached} / ${d.count}`, `미도달 ${d.count - d.reached}건`]]),
  [
    "결함 탐지율",
    rate(d.recall),
    d.positives ? `결함 ${d.positives}건 중 ${d.tp}건` : "결함 사례 없음",
  ],
  current.discovery || current.recovery || current.separate === true ? [
    "오탐률",
    rate(d.fpr),
    `정상 ${d.negatives}건 중 ${d.fp}건`,
  ] : [
    "오탐률",
    d.reached && d.fp + d.tn > 0 && Number.isFinite(d.evaluated_fpr)
      ? rate(d.evaluated_fpr)
      : "산출 불가",
    d.reached && d.fp + d.tn > 0
      ? `정상 ${d.fp + d.tn}건 중 ${d.fp}건`
      : "판정한 정상 사례 없음",
  ],
  ...(current.separate === true ? [
    ...(current.memory ? [
      ["자동 복구 성공률", rate(d.recovery_rate), d.retry_count ? `재시도 ${d.retry_count}건 중 ${d.recovery_successes}건` : "재시도 없음"],
      ["전체 미판정 중 복구", rate(d.recovery_yield), `첫 미판정 ${d.first_unresolved}건 중 ${d.recovery_successes}건`],
    ] : []),
    ["미판정률", rate(d.unresolved_rate), `전체 ${d.count}건 중 ${d.unresolved}건`],
  ] : []),
  ...(current.purpose || current.recovery || current.separate === true ? [
    ["재현 성공률", rate(d.reproduction_rate), d.generated ? `생성 ${d.generated}건 중 ${d.verified}건` : "생성된 테스트 없음"],
    current.separate === true
      ? ["평균 검증 시간", duration(d.mean_ms), `전체 ${duration(d.total_ms)}`]
      : ["검증 시간", duration(d.total_ms), `평균 ${duration(d.mean_ms)}`],
    ["재실행 포함", duration(d.end_to_end_ms), "생성 및 두 버전 재생"],
    ...(current.separate === true ? [
      ["모델 호출", counted(d.model_calls, "회"), "전체 검사 합계"],
      ["모델 호출 없는 검사", counted(d.browser_only, "건"), `전체 ${d.count}건 기준`],
    ] : []),
  ] : [["검증 시간", duration(d.total_ms), `평균 ${duration(d.mean_ms)}`]]),
];
function scores(summary) {
  show("#scores", !!summary);
  if (!summary) return;
  const separate = current.separate === true;
  $("#scores").classList.toggle("purpose", !!(current.purpose || current.recovery || separate));
  $("#scores").classList.toggle("separate", separate);
  $("#scores").classList.toggle("memory", !!current.memory);
  $("#scores").innerHTML =
    Object.keys(methods)
      .filter((k) => summary[k])
      .map((k) => {
        const d = summary[k];
        const scope = separate
          ? `경로 도달 ${escape(d.reached)} / ${escape(d.count)}`
          : current.recovery
          ? `미판정률 ${rate(d.unresolved_rate)} (${escape(d.unresolved)}건)`
          : `미판정 ${escape(d.unresolved)}건`;
        return `<div data-method="${k}">
  <div><b>${methodTitle(k)}</b><small>결함 알림 ${escape(d.alerts ?? d.tp + d.fp)}건 · ${scope}</small></div>
  ${measures(d)
    .map(
      ([label, value, note]) =>
        `<div><span>${label}</span><strong>${escape(value)}</strong><small>${escape(note)}</small></div>`,
    )
    .join("")}
 </div>`;
      })
      .join("") +
    (current.purpose || current.recovery || separate ?
      `${current.checked ? '<p class="split-description">' + (current.development ? '이전 33개 프로젝트를 별도 회귀 검사했습니다. ' : '두 검사기에서 같은 목표와 같은 기준 경로를 사용했습니다. ') + '계획 복구는 조작 전 계획을 수정하는 과정입니다. 실행 복구는 브라우저 조작이나 결과 관찰이 막혔을 때 시도합니다. 두 경우 모두 기준 경로와 최종 판정이 맞아야 성공입니다.</p>' : current.functional ? '<p class="split-description">'  + (current.development ? '기존 평가를 보존한 회귀 검사입니다. ' : '서로 다른 프로젝트의 수정 전과 후를 같은 목표로 검사했습니다. ') + 'AI가 대상과 기대 결과를 고릅니다. Playwright가 실제로 조작한 요소와 화면 상태를 검증합니다.</p>' : current.compiled ? `<p class="split-description">같은 목적을 두 방식으로 검사했습니다. 개선 방식은 요청한 조작과 마지막에 확인할 상태를 먼저 분리합니다. 각 사례에서 두 방식의 화면과 테스트를 비교할 수 있습니다.</p>` : current.scoped ? `<p class="split-description">첫 탐색의 조작 이력을 두 방식에서 모두 사용합니다. 개선 방식은 버튼을 누르기 전과 테스트를 다시 실행할 때 역할, 소속 영역, 상위 메뉴를 대조합니다.</p>` : current.memory ? `<p class="split-description">각 방식에서 첫 시도에 판정이 어려운 경우에만 재시도합니다. 기준 경로와 정답이 모두 맞아야 복구 성공으로 집계합니다. 아래에서 첫 화면과 재시도 화면을 비교할 수 있습니다.</p>` : current.resilient ? `<p class="split-description">같은 프로젝트의 수정 전후를 검사했습니다. 키 입력 순서와 출발점을 확인하고, 미판정 사유에 따라 경로를 다시 찾거나 같은 화면을 더 오래 관찰합니다.</p>` : separate ? `<p class="split-description">Playwright로 실제 동작을 확인하고, 목적지나 대상의 의미를 해석해야 할 때 AI를 사용합니다.</p>` : ""}
       ${current.recovery && (!separate || Number.isFinite(summary.agent.retry_count)) ? `<div class="test-strip recovery-strip">
         <b>${current.functional ? "기능 검사" : "경로 재탐색과 화면 대조"}</b>
         <span>재시도 ${escape(summary.agent.retry_count ?? 0)}회</span>
         <span>${current.functional ? "키 입력" : "키보드 모드"} ${escape(summary.agent.keyboard_count ?? 0)}건</span>
         ${current.functional ? "" : "<span>화면·포커스 근거 확인 " + escape(summary.agent.cross_checked ?? 0) + "건</span>"}
       </div>` : ""}
       ${!current.functional && (!separate || Number.isFinite(summary.agent.review_ms)) ? `<div class="test-strip">
         <b>검사 목적 대조</b>
         <span>불일치 ${escape(summary.agent.rejected)}건</span>
         <span>근거 부족·검증 오류 ${escape(summary.agent.held)}건</span>
         <b>보류한 경고 ${escape(summary.agent.suppressed)}건</b>
         <span>목적 검증 시간 ${duration(summary.agent.review_ms)}</span>
       </div>` : ""}
       <details class="measure-note"><summary>재현 성공률과 검증 시간 계산 방법</summary>
       ${separate ? "<p>모델 호출은 모든 검사에서 AI를 부른 횟수입니다. 한 검사에서 여러 번 호출할 수 있습니다. 모델 호출 없는 검사는 해당 과제 전체에서 모델을 호출한 횟수가 0회인 경우입니다.</p>" : ""}
       ${current.recovery || separate ? "<p>미판정률은 전체 과제 중 최종 판정을 내리지 못한 비율입니다. 재시도는 첫 시도에서 미판정이 나온 뒤 다시 검사한 횟수입니다. 키보드 모드에는 목표에 도달하지 못한 검사도 포함됩니다. 화면·포커스 근거는 캡처 대조 또는 포커스와 가시성 확인 기록입니다. 경로가 맞았는지는 별도로 평가합니다.</p>" : ""}
       <p>생성한 테스트 중 기준 경로를 따라가 실제 결함을 찾고, 수정 전 실패와 수정 후 통과를 모두 확인한 비율입니다. 실행 오류도 분모에 포함합니다.</p>
       <p>결함 탐지율에는 놓친 경로도 포함합니다. 정상 과제에서 다른 경로를 따라가 발생한 경고도 오탐으로 계산합니다. 보류한 경고 중에 실제 결함이 있을 수 있습니다.</p>
       <p>첫 판정 시간은 모델 준비부터 모든 상황의 검사까지 합산합니다. 재실행 포함 시간에는 Playwright 테스트를 생성하고 수정 전후 버전에서 실행한 시간도 더합니다.</p></details>`
      : current.discovery ?
      `<div class="test-strip">
       <b>Playwright 회귀 테스트</b>
       <span>생성 ${escape(summary.agent.generated)}건</span>
       ${summary.agent.off_route_alerts ? `<span>경로 밖 경고 ${escape(summary.agent.off_route_alerts)}건</span>` : ""}
       <span>같은 버전에서 재현 ${escape(summary.agent.reproduced)}건</span>
       <strong>기준 경로에서 수정 전 실패 · 수정 후 통과 ${escape(summary.agent.verified)}건</strong>
       <span>생성·재실행 포함 ${duration(summary.agent.end_to_end_ms)}</span>
       </div>
       <p>같은 목표 문장만 사용했습니다. 탐지율은 전체 결함 기준이며, 정상 과제에서 경로를 잘못 찾아 발생한 경고도 오탐에 포함합니다. 검증 시간에는 모델 준비와 첫 판정까지 포함합니다.</p>`
      : `<p>단일 클릭은 한 번만 조작하고, 연속 탐색은 매 단계에서 다음 동작을 고릅니다. 수동 경로는 사람이 정한 순서대로 실행한 참고 결과입니다.</p>
 <p>탐지율은 미도달을 포함한 전체 결함 기준입니다. 오탐률은 판정을 마친 정상 사례에서만 계산합니다. 시간은 각 방식의 모델 로드와 실행에 걸린 실측값으로 기기 상태와 경로 길이에 따라 달라집니다.</p>`);
  if ((current.recovery || separate) && summary.agent?.count) {
    const a = summary.agent;
    const completed = a.count - a.unresolved;
    const note = document.createElement("p");
    note.textContent = "개선 방식으로 "+a.count+"건 중 "+completed+"건을 판정했습니다. "+
      (a.unresolved ? "미판정 "+a.unresolved+"건은 정상 통과에 포함되지 않습니다. " : "")+
      (a.generated ? "회귀 테스트 "+a.generated+"개 중 "+a.verified+"개가 수정 전 실패하고 수정 후 통과해 기준 경로에서도 확인됐습니다." : "생성된 회귀 테스트가 없어 재현 성공률을 계산할 수 없습니다.");
    $("#scores").append(note);
    if (current.checked) {
      const stats = document.createElement("div");
      stats.className = "test-strip";
      for (const [key,title] of [["plan","계획 복구"],["browser","실행 복구"]]) {
        const group = current.cases.filter(r => r.agent?.retries?.[0]?.stage === key);
        const hit = group.filter(r => r.agent.reached && r.agent.defect === r.truth).length;
        const tag = document.createElement("span");
        tag.textContent = title + "　" + (group.length ? group.length + "회 중 " + hit + "회 성공" : "시도 없음");
        stats.append(tag);
      }
      $("#scores").append(stats);
    }
  }
  const previous = current.recheck ?? (current.reuse ? [current.reuse] : []);
  if (previous.length) {
    const note = document.createElement("p");
    note.className = "cohorts";
    note.append(current.resilient
      ? "개발용 재검사입니다. 기존 방식은 첫 독립 평가의 측정값이고, 수정한 방식만 같은 과제에서 다시 실행했습니다. "
      : current.discovery
      ? "첫 실험과 같은 과제에서 경로 자동 발견을 다시 실행했습니다. 기존 방식은 첫 실험의 실측값입니다. "
      : "이미 확인한 과제에서 연속 탐색만 다시 실행했습니다. 기존 두 방식은 같은 과제에서 측정한 값을 사용했습니다. ");
    previous.forEach((runId, i) => {
      const anchor = document.createElement("a");
      anchor.href = link(runId);
      anchor.textContent = i ? "추가 프로젝트 첫 결과 ↗" : "첫 실험 결과 ↗";
      note.append(anchor);
    });
    $("#scores").append(note);
  }
}
const missed = (d) => !d?.reached;
const reviewLabels = {
  target: "대상 불일치", operation: "조작 방식 불일치", aligned: "검사 목적 일치",
  uncertain: "검증 근거 부족", unavailable: "검증 오류", incomplete: "경로 미완료",
};
const withheld = (d) => d?.review && !["aligned", "incomplete"].includes(d.review.status);
function outcome(d) {
  if (withheld(d)) return `<span class="outcome issue">판정 보류</span>`;
  const [label, color] = missed(d)
    ? [d?.raw ? "미도달 · 경고" : "미도달", "issue"]
    : d.defect === true
      ? ["결함 감지", "bad"]
      : d.defect === false
        ? ["결함 미감지", "good"]
        : ["미판정", "issue"];
  return `<span class="outcome ${color}">${label}</span>`;
}
const filters = [
  ["전체", () => true],
  ["결함 감지", (r) => !missed(r.agent) && r.agent.defect === true &&
    (!current.functional || r.truth !== false)],
  ["미도달", (r) => missed(r.agent)],
  ["판정 보류", (r) => !missed(r.agent) && r.agent.defect == null],
  [
    "판정 불일치",
    (r) =>
      !missed(r.agent) &&
      typeof r.truth === "boolean" &&
      typeof r.agent.defect === "boolean" &&
      r.agent.defect !== r.truth,
  ],
  ["재현 확인", (r) => r.regression?.verified === true],
  ["테스트 생성", (r) => !!r.regression],
  ["목적 검증 보류", (r) => withheld(r.agent)],
  ["재시도", (r) => current.recovery && r.agent?.retries?.length],
  ["키보드 전용", (r) => !current.functional && current.recovery && r.agent?.keyboard],
  ["화면 불일치", (r) => current.recovery && r.agent?.visual?.status === "conflict"],
  ["미판정 해소", (r) => current.resilient && r.previous?.defect === null && r.agent?.defect != null],
  ["남은 미판정", (r) => !current.functional && current.resilient && r.agent?.defect == null],
  ["재현 실패", (r) => current.resilient && r.regression?.verified === false],
  ["복구 성공", (r) => current.memory && r.agent?.retries?.length && r.agent.reached && typeof r.truth==="boolean" && r.agent.defect===r.truth],
  ["복구 후 미판정", (r) => current.memory && r.agent?.retries?.length && r.agent.defect==null],
  ["조건 추출", (r) => current.compiled && Boolean(r.agent?.assertion)],
  ["오탐 해소", (r) => current.compiled && !r.truth && r.previous?.raw === true && r.agent?.defect === false],
  ["수정본 오탐", (r) => current.functional && r.truth === false && r.agent?.raw === true],
  ["놓친 결함", (r) => current.functional && r.truth === true && r.agent?.defect !== true],
  ["키 입력", (r) => current.functional && r.agent?.keyboard],
  ["계획 복구 시도", (r) => r.agent?.retries?.[0]?.stage === "plan"],
  ["실행 복구 시도", (r) => r.agent?.retries?.[0]?.stage === "browser"],
  ["새 미판정", (r) => current.compiled && r.previous?.defect != null && r.agent?.defect == null],
];
function list(index = 0, id) {
  const rows = current.cases;
  const eligible = rows.filter(filters[index][1]);
  $("#filters").innerHTML = filters
    .map(([name, predicate], n) => {
      const count = rows.filter(predicate).length;
      return count
        ? `<button data-filter="${n}" aria-pressed="${index === n}">${name}<span>${count}</span></button>`
        : "";
    })
    .join("");
  show("#filters", rows.length > 1);
  $("#case-list").innerHTML = rows
    .map((r, i) =>
      eligible.includes(r)
        ? `<button data-row="${i}"><span class="bar">${outcome(r.agent)}<small>${build(r)}</small></span>${escape(r.project)} · ${escape(r.title)}</button>`
        : "",
    )
    .join("");
  inspect(eligible.find((r) => r.id === id) ?? eligible[0]);
}
function explanations(row) {
  return ["agent", "previous", "single", "guided"]
   .filter((k) => row[k])
   .map((k) => {
     const d = row[k];
     const calls = current.separate === true && Number.isInteger(d.model_calls)
       ? `<small>모델 호출 ${counted(d.model_calls, "회")}</small>` : "";
     const repeated = current.separate === true && k === "agent" && d.reason &&
       (d.reason === d.review?.reason || d.reason === d.proof?.reason);
     return `<div class="explanation"><div class="bar"><b>${methodTitle(k)}</b>${outcome(d)}<small>${duration(d.ms)}</small>${calls}</div>${repeated ? "" : `<p>${escape(d.reason)}</p>`}</div>`;
   })
   .join("");
}
function reviewPanel(row) {
  if (row.agent?.functional) {
    const d = row.agent, plan = d.plan;
    const actions = {click:"클릭", fill:"입력", select:"선택", wait:"대기", press:"키 입력"};
    const checks = {
      disabled:"비활성화", enabled:"활성화", count:"표시 항목 수", text:"문구 표시", absent:"문구 숨김", path:"경로",
      valid:"유효한 값", invalid:"유효하지 않은 값", error:"오류 표시",
      ready:"로딩 화면 해제", focus:"포커스", value:"입력값", badge:"수량",
      option:"선택지", checked:"체크", unchecked:"체크 해제", selected:"선택", unselected:"선택 해제",
    };
    const steps = (plan?.actions ?? []).map(a => {
      const value = a.op === "fill" ? JSON.stringify(a.value) : a.op === "wait" ? a.value + "ms" : a.value;
      return [actions[a.op], a.name, value].filter(Boolean).join(" ");
    });
    const targets = (plan?.checks ?? []).map(c => [checks[c.kind], c.target, c.value].filter(Boolean).join(" "));
    const attempt = d.retries?.[0];
    const verdict = d.validation?.at(-1);
    const facts = (d.observations ?? []).map(x =>
      "<p>" + (x.pass === true ? "통과" : x.pass === false ? "실패" : "보류") + " · " + escape(x.why) + "</p>").join("");
    const condition = targets.length ? '<p>기대 결과　' + escape(targets.join(" / ")) + '</p>' : '';
    const extracted = (verdict?.evidence ?? []).map(x =>
      [actions[x.kind] || checks[x.kind] || (x.kind === 'clear' ? '비우기' : x.kind), x.target || x.name, x.kind === "wait" ? x.value + "ms" : x.value].filter(Boolean).join(" ")).join(" / ");
    const checkState = verdict?.accepted
      ? (extracted ? "추출한 조건과 일치" : "형식·입력 검사 통과 · 별도 추출 조건 없음")
      : "계획 보류 · 실행하지 않음";
    const audit = verdict ? '<div class="plan-review"><b>독립 계획 검증</b><p>' + escape(checkState) +
      '</p>' + (extracted ? '<p>목표에서 확인한 조건　' + escape(extracted) + '</p>' : '') +
      (attempt ? '<p><strong>' + (attempt.stage === "plan" ? "계획 복구" : "실행 복구") +
      '</strong>　' + escape(attempt.strategy) + '</p>' : '') + '</div>' : '';
    return '<section class="purpose-check plan'  + (d.defect === false ? ' clear' : '') +
      '"><div class="bar"><b>AI가 세운 계획</b><small>' + duration(d.planning_ms) +
      '</small></div><p>' + escape(steps.join(" → ") || "검사 조건을 특정하지 못했습니다.") +
      '</p>' + condition + audit + '<b>Playwright 검증 결과</b>' + (facts || '<p>' + escape(d.reason) + '</p>') +
      (d.finished && !d.reached ? '<p>기준 조작과 달라 이 결과는 미판정으로 집계했습니다.</p>' : '') + '</section>';
  }
  const proof = current.separate === true && row.agent?.proof;
  const pending = proof && (!row.agent.reached || row.agent.defect == null);
  const mode = pending ? (proof.mode === "browser" ? "Playwright 검사 · 미판정" : "Playwright 검사 · AI 의미 대조 · 미판정") :
    proof?.mode === "browser" ? "Playwright로 동작 확인" :
    proof?.mode === "hybrid" ? "Playwright로 동작 확인 · AI로 의미 확인" : "";
  const basis = mode ? `<b class="proof-mode">${mode}</b>` : "";
  const review = row.agent?.review;
  if (!review) return basis
    ? `<section class="purpose-check">${basis}<p>${escape(proof.reason)}</p></section>` : "";
  const title = reviewLabels[review.status] || "판정 보류";
  const aligned = review.status === "aligned";
  const lastActions = (row.agent.steps ?? []).slice(1).map((s) => s.label).join(" → ");
  const message = review.original_alert ? "경고를 보류해 회귀 테스트를 생성하지 않았습니다."
      : "정상 여부를 확정하지 않았습니다.";
  const missedDefect = (current.purpose || current.recovery || current.separate === true) && withheld(row.agent) && row.truth === true &&
    review.original_alert && row.previous_regression?.verified === true;
  const hint = withheld(row.agent) && current.mode === "custom"
    ? " 새 탐색에서 ‘순서 지정’을 선택해 원하는 동작을 직접 입력할 수 있습니다." : "";
  return `<section class="purpose-check${aligned ? " clear" : ""}">
    <div class="bar"><b>${escape(title)}</b><small>${review.ms < 1 ? "1ms 미만" : duration(review.ms)}</small></div>
    ${basis}
    ${lastActions ? `<p class="path-taken">${escape(lastActions)}</p>` : ""}
    <p>${escape(review.reason ?? proof?.reason)}${aligned ? "" : " "+message+hint}</p>
    ${missedDefect ? `<p class="lost-alert">${current.separate === true
      ? "기존 재탐색에서 재현된 실제 결함을 분리 방식에서 놓쳤습니다."
      : current.recovery
      ? "기존 목적 검증에서 재현된 실제 결함을 이번 탐색에서 놓쳤습니다."
      : "기존 자동 탐색에서 재현된 실제 결함을 목적 검증에서 놓쳤습니다."}</p>` : ""}
    ${aligned && (current.purpose || current.recovery || current.separate === true) && missed(row.agent) ? "<p>목적 검증을 통과했지만 별도로 확인한 기준 경로와 달라 평가에서 미도달로 집계했습니다.</p>" : ""}
  </section>`;
}

const visualLabels = {
  confirmed: "화면·포커스 근거 확인",
  conflict: "화면 대조 · 불일치",
  insufficient: "화면 대조 · 근거 부족",
};
function recoveryPanel(agent) {
  if (!current.recovery || !agent) return "";
  const {visual, retries} = agent;
  const label = visualLabels[visual?.status];
  const detail = label ? `<section class="visual-check${visual.status === "confirmed" ? " clear" : ""}">
    <b>${escape(label)}</b>
    ${visual.reason ? `<p>${escape(visual.reason)}</p>` : ""}
  </section>` : "";
  if (!retries?.length) return detail;
  const labelRetry = agent.checked ? "첫 시도와 복구 사유" : current.resilient ? "첫 시도와 재확인 사유" : "제외한 경로와 이유";
  const status = current.memory && retries[0]?.mode ?
    `<p class="recovery-note">${escape(retries[0].reason)}</p>` : "";
  return detail + status + `<details class="tried retries"><summary>재시도 ${retries.length}회 · ${labelRetry}</summary>
    <ol>${retries.map(attempt => {
      const actions = attempt.labels?.join(" → ");
      const reason = current.resilient && attempt.status === "aligned" ? "화면 재확인" : reviewLabels[attempt.status] || visualLabels[attempt.status] || "경로 제외";
      return `<li><b>${escape(reason)}</b>
        ${actions ? `<p class="path-taken">${escape(actions)}</p>` : ""}
        ${attempt.reason && !attempt.mode ? `<p>${escape(attempt.reason)}</p>` : ""}
        ${(attempt.transitions || []).map(change => {
          const label = change.action.startsWith("key:") ? change.action.slice(4) : "요소 선택";
          const signals = [label, `화면 변화 ${change.delta}%`, change.appeared > 0 && `새 요소 ${change.appeared}개`,
            change.moved && "포커스 이동", change.opened && "영역 열림", change.busy && "로딩 중"];
          return `<p>${escape(signals.filter(Boolean).join(" · "))}</p>`;
        }).join("")}
      </li>`;
    }).join("")}</ol>
  </details>`;
}

function regression(row) {
  const r = row.regression;
  if (!r || !/^\d{3}-regression\.mjs$/.test(r.file)) return "";
  const status = { red: "실패", green: "통과", error: "실행 오류" };
  const label = r.verified
    ? "수정 전후 재현 확인"
    : r.before ? "검토 필요" : r.source.status === "red" ? "같은 버전에서 재현" : "재현 미확인";
  const checks = r.before
    ? `수정 전 ${status[r.before.status]} · 수정 후 ${status[r.after.status]}`
    : `현재 버전 ${status[r.source.status]} · 수정본은 직접 확인하세요.`;
  const prior = evidenceMethod === "previous";
  const href=runPath(current.id)+(prior ? "/previous" : "")+"/tests/"+r.file;
  return `<section class="replay-box"><div class="bar"><b>${label}</b>
    <a download class="test-link" href="${href}">테스트 다운로드 ↓</a></div>
    <p>${checks}</p>
    ${r.before && missed(row.agent)
      ? "<p class='route-note'>기준 경로와 달라 재현 확인에서 제외했습니다. 아래 동작이 목표와 일치하는지 확인하세요.</p>"
      : ""}
    <details><summary>다시 실행하는 방법</summary><p>Framepick 루트에서 로컬 주소와 내려받은 파일의 경로를 지정하세요. AI 모델 없이 실행됩니다.</p>
    <code>FRAMEPICK_QA_URL=http://127.0.0.1:3000/ node --test ~/Downloads/${prior ? "previous-" : ""}${r.file}</code></details></section>`;
}
function conditionBlock(condition) {
  if (!condition || ![1, 2].includes(condition.version)) return "";
  const {opener, keys, expect: target} = condition;
  const region = {menu:"메뉴", nav:"탐색 메뉴", dialog:"대화상자", header:"헤더", footer:"푸터", main:"본문", toolbar:"도구 모음", aside:"사이드바", panel:"패널", group:"같은 그룹"};
  const role = {link:"링크", tab:"탭", button:"버튼", field:"입력란", input:"입력란", textbox:"입력란", choices:"선택지", card:"카드", control:"항목", output:"출력 영역", option:"선택 항목", "radio button":"라디오 버튼", checkbox:"체크박스", "menu item":"메뉴 항목"};
  const verb = {focus:"포커스 도착", reveal:"새로 표시", close:"닫힘", return:"닫힘과 열기 버튼으로 포커스 복귀"};
  const steps = opener ? [[region[opener.region], opener.field, opener.first && "첫 번째", opener.name, role[opener.role], "클릭"].filter(Boolean).join(" ")] : [];
  const details = [region[target.region], target.title, target.checkpoint && "마지막 키 입력 전 포커스 " + target.checkpoint, target.edge === "first" ? "첫 항목" : target.edge === "last" ? "마지막 항목" : "",
    [target.name, role[target.role] || target.role].filter(Boolean).join(" "), target.visible && "화면에 표시", verb[target.test]].filter(Boolean);
  return '<dl class="condition"><dt>조작 순서</dt><dd>' + escape([...steps,...keys].join(" → ")) +
    '</dd><dt>검증 조건</dt><dd>' + escape(details.join(" · ")) + '</dd></dl>';
}
function recordedCondition(data) {
  if (!data?.assertion) return "";
  try { return conditionBlock(JSON.parse(data.target)); }
  catch { return ""; }
}
function inspect(row, initial = false, method = "agent") {
  const compare = current.scoped && current.mode === "benchmark" && row.previous;
  evidenceMethod = compare && method === "previous" ? "previous" : "agent";
  const evidence = evidenceMethod === "previous"
    ? { ...row, agent:row.previous, regression:row.previous_regression, previous_regression:null }
    : row;
  const first = evidence.agent?.retries?.[0]?.steps;
  firstView = Boolean(initial && first?.length);
  selected = row;
  history.replaceState(null, "", link(current.id, row.id));
  for (const button of document.querySelectorAll("[data-row]")) {
    const active = current.cases[button.dataset.row] === row;
    button.setAttribute("aria-current", String(active));
    if (active) {
      const box = button.parentElement;
      if (
        button.offsetTop < box.scrollTop ||
        button.offsetTop + button.offsetHeight >
          box.scrollTop + box.clientHeight
      )
        box.scrollTop = button.offsetTop;
    }
  }
  const source = /^https:\/\/github\.com\//i.test(row.source)
    ? `<a target="_blank" rel="noreferrer" href="${escape(row.source)}">수정 내역 ↗</a>`
    : "";
  const opposite=current.resilient && current.mode === "benchmark" &&
    current.cases.find(r => r.project === row.project && r.scenario === row.scenario && r.build !== row.build);
  const paired=opposite ? `<button class="sub" data-peer="${escape(opposite.id)}">${opposite.build==="after"?"수정 후":"수정 전"} 화면 보기 ↗</button>` : "";
  const steps = firstView ? first : (evidence.agent?.steps ?? []);
  const selector = first?.length && evidence.agent?.steps?.length ?
    `<div class="attempt-switch" role="group" aria-label="검사 시도 선택">
       <button class="sub" data-attempt="first" aria-pressed="${firstView}">첫 시도</button>
       <button class="sub" data-attempt="last" aria-pressed="${!firstView}">재시도</button>
     </div>` : "";
  const facts = [
    row.project,
    build(row),
    current.recovery && evidence.agent?.keyboard && "키보드로 탐색",
    row.version?.slice(0, 9),
    assertions[evidence.agent?.kind] && !evidence.agent?.assertion &&
      [assertions[evidence.agent.kind], ["focus","visible","hidden","focus-path"].includes(evidence.agent.kind) && evidence.agent.target]
        .filter(Boolean)
        .join(" · "),
    typeof row.truth === "boolean"
      ? row.truth
        ? "기준 판정 · 결함"
        : "기준 판정 · 정상"
      : null,
  ].filter(Boolean);
  $("#inspection").innerHTML =
    `<div class="case-header"><h3 id="case-title">${escape(row.title)}</h3>
 <div class="context">${facts.map((str) => `<span>${escape(str)}</span>`).join("")}${source}${paired}</div></div>
 ${row.goal === row.title ? "" : `<p class="goal" lang="${current.mode === "benchmark" ? "en" : "ko"}">${escape(row.goal)}</p>`}
 ${row.evidence ? `<div class="evidence"><b>검증 근거</b><p>${escape(row.evidence)}</p></div>` : ""}
 ${current.separate ? explanations(row) : ""}
 ${compare ? '<div class="compare-paths" role="group" aria-label="탐색 기록 비교">' +
    ["previous","agent"].map(k=>`<button class="sub" data-method-view="${k}" aria-pressed="${evidenceMethod===k}">${methodTitle(k)}</button>`).join("") + "</div>" : ""}
 ${recordedCondition(evidence.agent)}
 ${reviewPanel(evidence)}
 ${recoveryPanel(evidence.agent)}
 ${regression(evidence)}
 ${evidence.agent?.attempts?.length ? `<details class="tried"><summary>되돌아온 경로 ${evidence.agent.attempts.length}개</summary>${evidence.agent.attempts.map(path=>`<p>${escape(path.join(" → "))}</p>`).join("")}</details>` : ""}
 ${
   steps.length
     ? `<div id="walk">${selector}
 <div class="bar"><b>연속 탐색 경로</b><span id="position"></span><button class="sub" data-move="-1">이전</button><button class="sub" data-move="1">다음</button></div>
 <div id="sequence" role="group" aria-label="탐색 단계">${steps.map((s, i) => `<button data-step="${i}">${i ? `<b>${i}</b>${escape(s.label)}` : "시작 화면"}</button>`).join("")}</div>
 <button class="shot" id="zoom" aria-label="현재 화면 확대"><img id="frame" alt="" /></button>
 <p id="caption" aria-live="polite"></p>
 </div>`
     : ""
 }
 ${current.separate ? "" : explanations(row)}`;
  if (steps.length) move(0);
}
function move(i) {
  const steps = firstView ? selected[evidenceMethod].retries[0].steps : selected[evidenceMethod].steps,
    s = steps[i];
  if (!s) return;
  step = i;
  const caption = i ? i + "단계 · " + s.label : "시작 화면";
  text("#position", i ? i + " / " + (steps.length - 1) : "조작 전");
  text("#photo-title", caption);
  text(
    "#caption",
    [
      caption,
      "포커스 " + (s.focus || "문서 본문"),
      Number.isFinite(s.dialogs) && "대화상자 " + s.dialogs + "개",
    ]
      .filter(Boolean)
      .join("  ·  "),
  );
  const image = /^[\w-]+\.jpg$/.test(s.image)
    ? runPath(current.id) + (evidenceMethod === "previous" ? "/previous" : "") + "/images/" + s.image
    : s.image;
  const valid =
    /^\/api\/journeys\/[\w-]+\/(?:previous\/)?images\/[\w.-]+\.(?:png|jpe?g|webp)$/.test(
      image,
    );
  show("#zoom", valid);
  for (const img of document.querySelectorAll("#frame,#photo img")) {
    img.alt = caption;
    if (valid) img.src = image;
    else img.removeAttribute("src");
  }
  for (const b of document.querySelectorAll("[data-move]"))
    b.disabled = !steps[i + Number(b.dataset.move)];
  for (const b of document.querySelectorAll("[data-step]")) {
    b.setAttribute("aria-current", String(Number(b.dataset.step) === i));
    if (Number(b.dataset.step) === i) {
      const rail = b.parentElement;
      rail.scrollLeft = b.offsetLeft - (rail.clientWidth - b.offsetWidth) / 2;
    }
  }
}
document.addEventListener("click", (event) => {
  const button = event.target.closest("button");
  if (!button) return;
  const key = button.dataset;
  if (button.classList.contains("close")) button.closest("dialog").close();
  if (key.row) inspect(current.cases[key.row]);
  if (key.peer) {
    list(0, key.peer);
    $("#inspection [data-peer]")?.focus({preventScroll:true});
  }
  if (key.methodView) {
    inspect(selected, false, key.methodView);
    $('#inspection [data-method-view][aria-pressed=true]')?.focus({preventScroll:true});
  }
  if (key.attempt) {
    inspect(selected, key.attempt === "first", evidenceMethod);
    $("#walk [data-attempt][aria-pressed=true]")?.focus({preventScroll:true});
  }
  if (key.step) move(Number(key.step));
  if (key.move) move(step + Number(key.move));
  if (key.filter) {
    list(Number(key.filter), selected.id);
    $('#filters [aria-pressed="true"]').focus({ preventScroll: true });
  }
  if (button.id === "zoom") $("#photo").showModal();
});
document.addEventListener("keydown", (event) => {
  if (
    !event.target.closest("#walk,#photo") ||
    !["ArrowLeft", "ArrowRight"].includes(event.key)
  )
    return;
  event.preventDefault();
  move(step + (event.key === "ArrowLeft" ? -1 : 1));
  if (event.target.matches("[data-step]"))
    $('[data-step][aria-current="true"]').focus({ preventScroll: true });
});
const states = {
  complete: "탐색 완료",
  running: "탐색 중",
  failed: "탐색 실패",
};
function report(run, id) {
  const running = run?.status === "running";
  current = run;
  selected = null;
  history.replaceState(null, "", link(run?.id, running ? id : null));
  text("#state", states[run?.status] ?? "");
  $("#state").dataset.status = run?.status ?? "";
  text("#scope", run?.mode === "benchmark" ? "비교 실험" :
    run?.checked ? "기능 검사 · 계획 검증" : run?.functional ? "기능 검사" : run?.compiled ? "검증 조건 추출" : run?.scoped ? "영역·계층 확인" : run?.memory ? "이력 기반 복구" : run?.resilient ? "키보드·자동 복구" : run?.separate === true ? "동작·의미 분리" : run?.recovery ? "목적 검증 + 재탐색" : run?.verify_goal ? "목적 검증 사용" : run?.discovery ? "자동 탐색만 사용" : "직접 탐색");
  show("#remove", run && !running);
  const mlflow = run?.mlflow?.url ?? run?.mlflow;
  show(
    "#mlflow",
    /^http:\/\/(?:127\.0\.0\.1|localhost)(?::\d+)?\//.test(mlflow),
  );
  if (!$("#mlflow").hidden) $("#mlflow").href = mlflow;
  show("#notice", !run);
  text(
    "#notice",
    "새 탐색에서 로컬 개발 서버 주소와 확인할 동작을 입력하세요.",
  );
  show("#progress-panel", running);
  const rows = run?.cases ?? [];
  show("#report", !!rows.length && !running);
  if (!run) {
    $("#inspection").replaceChildren();
    $("#case-list").replaceChildren();
    $("#scores").replaceChildren();
    $("#photo img").removeAttribute("src");
    return;
  }
  if (running) {
    text("#counter", run.done + " / " + run.total);
    const phase = {agent:"연속 탐색 중",guided:"지정한 경로 확인 중",single:"단일 클릭 검사 중"}[run.phase];
    text("#progress-heading", phase || run.phase || "다음 화면을 확인하고 있습니다.");
    const replaying = (run.purpose || run.recovery || run.separate === true) && run.phase?.includes("재생");
    if (replaying && run.done < run.total) {
      const examined = (run.total - run.done) % 2 === 0 ? "수정 전" : "수정 후";
      text("#progress-heading", run.phase + " · " + examined);
    }
    $("#progress-bar").max = run.total || 1;
    $("#progress-bar").value = run.done || 0;
    return;
  }
  if (run.status === "failed")
    warning(run.error || "탐색을 끝내지 못했습니다.");
  if (!rows.length) return;
  scores(run.summary);
  text("#count", rows.length + "건");
  $("#review").classList.toggle("single", rows.length === 1);
  list(0, id);
}
async function refresh(
  wanted = pageParams().get("run"),
  row = pageParams().get("case"),
  poll = false,
) {
  const token = ++sequence;
  clearTimeout(timer);
  try {
    const data = await api(endpoint);
    if (token !== sequence) return;
    const target = data.runs.find((r) => r.id === wanted) ?? data.runs[0];
    const active = data.active?.id ?? data.active;
    const keep =
      poll && target?.id === current?.id && current?.status === "complete";
    const run = keep ? current : target ? await api(runPath(target.id)) : null;
    if (token !== sequence) return;
    warning();
    const picker = $("#run");
    picker.replaceChildren(
      ...data.runs.map(
        (r) => new Option(r.title + " · " + when(r.created), r.id),
      ),
    );
    picker.value = run?.id ?? "";
    syncChoice(picker);
    show("#history", !!run);
    $("#new-run").disabled =
      !data.ready || !!active || run?.status === "running";
    show("#availability", !data.ready);
    text(
      "#availability",
      "로컬 AI가 준비되지 않았습니다. 저장된 결과는 볼 수 있습니다.",
    );
    show("#active", active && run?.id !== active);
    if (active) $("#active").href = link(active);
    if (!keep) report(run, row);
    if (active || run?.status === "running")
      timer = setTimeout(() => refresh(undefined, undefined, true), 1500);
  } catch (error) {
    if (token !== sequence) return;
    if (!current) show("#notice", false);
    warning(error.message, true);
  }
}
$("#run").onchange = (event) => refresh(event.target.value, null);
let previewVersion = 0;
function resetPreview() {
  previewVersion++;
  text("#preview-result", "");
  const enabled = !$("#compiled").disabled && $("#compiled").checked;
  show("#preview-tools", enabled && Boolean($("#goal").value.trim()));
  show("#default-probe", $("#discover").checked && !$("#goal").value.trim());
  $("#preview-condition").disabled = false;
}
$("#goal").addEventListener("input", resetPreview);
$("#preview-condition").onclick = async () => {
  const version = ++previewVersion;
  const button = $("#preview-condition");
  button.disabled = true;
  try {
    const {condition} = await api(endpoint+"/preview", "POST", {goal: $("#goal").value.trim()});
    if (version !== previewVersion) return;
    if (condition) $("#preview-result").innerHTML = conditionBlock(condition);
    else text("#preview-result", "기존 영역 탐색을 사용합니다. 조건을 직접 확인하려면 조작과 대상 이름을 구체적으로 적어 주세요. 예를 들어 ‘Tab을 두 번 누르면 도움말 링크에 포커스가 있어야 합니다.’");
  } catch (error) {
    if (version === previewVersion) text("#preview-result",error.message);
  } finally {
    if (version === previewVersion) button.disabled = false;
  }
};
function strategy() {
  const functional=$("#functional").checked;
  const auto=$("#discover").checked;
  $("#goal").required=!auto;
  text("#goal-label", functional ? "검사할 동작과 기대 결과" : auto ? "기대 결과 · 선택" : "기대하는 동작");
  show("#default-probe",auto);
  show("#review-option",auto);
  show("#plan-option",functional);
  const verify = auto && $("#verify-goal").checked;
  show("#recovery-option", verify);
  $("#recovery").disabled = !verify;
  const recovery = verify && $("#recovery").checked;
  show("#separate-option", recovery);
  $("#separate").disabled = !recovery;
  const separate = recovery && $("#separate").checked;
  show("#resilient-option", separate);
  $("#resilient").disabled = !separate;
  const memoryAllowed = separate && $("#resilient").checked;
  show("#memory-option", memoryAllowed);
  $("#memory").disabled = !memoryAllowed;
  const scopedAllowed = memoryAllowed && $("#memory").checked;
  show("#scoped-option", scopedAllowed);
  $("#scoped").disabled = !scopedAllowed;
  const compiledAllowed = scopedAllowed && $("#scoped").checked;
  show("#compiled-option", compiledAllowed);
  $("#compiled").disabled = !compiledAllowed;
  resetPreview();
  text("#strategy-help", functional && $("#check-plan").checked ?
    "AI의 계획을 목표와 대조한 뒤 Playwright가 동작과 결과를 확인합니다. 조건이 다르거나 실행이 막히면 원인에 맞춰 한 번 더 시도합니다. 테스트용 값만 입력하세요." : functional ? "로컬 Qwen이 최대 6단계의 조작과 대상을 고릅니다. Playwright가 입력값, 목록, 선택 상태, 로딩 결과를 확인합니다. 실제 개인정보 대신 테스트 값을 사용하세요. 외부 요청과 POST 요청은 차단합니다." : !auto ? "화면의 버튼 이름과 조작 순서, 확인할 결과를 적으세요. 최대 6단계까지 지원합니다."
    : compiledAllowed && $("#compiled").checked ? "조작 순서와 검증 조건을 미리 확인할 수 있습니다. Playwright가 실행 결과를 대조하고, 의미를 판단해야 할 때 로컬 AI가 탐색을 돕습니다."
    : scopedAllowed && $("#scoped").checked ? "Playwright와 AI가 첫 화면과 조작 이력을 확인합니다. 같은 이름이 여러 곳에 있으면 메뉴·창·본문을 구분하고 회귀 테스트에서도 같은 영역을 찾습니다."
    : memoryAllowed && $("#memory").checked ? "Playwright가 조작을 확인하고 AI가 대상의 의미를 대조합니다. 미판정일 때만 첫 화면과 조작 이력에 따라 한 번 더 검사합니다."
    : separate && $("#resilient").checked ? "Playwright로 키 입력과 포커스를 확인하고, 대상의 의미는 AI로 대조합니다. 판정이 어려우면 한 번 더 확인합니다."
    : recovery && $("#separate").checked ? "Playwright가 메뉴 닫힘이나 초점 이동을 직접 확인합니다. 목적지의 의미를 해석할 때는 AI를 함께 사용합니다."
    : recovery ? "목표에 맞지 않는 경로는 다시 탐색합니다. 필요한 경우 키보드로 조작하고 화면과 브라우저 기록을 대조합니다."
    : verify ? "요청한 대상과 실제 조작을 별도로 확인합니다. 목적이 다르거나 근거가 부족하면 판정과 테스트 생성을 보류합니다."
    : "이번만 목적 검증을 건너뜁니다. 다른 경로에서 발생한 경고도 테스트로 생성될 수 있습니다.");
  $("#goal").placeholder=functional?"예) 검색창에 apple을 입력하면 결과 카드가 3개만 보여야 합니다.":auto?"예) 메뉴를 열고 Tab을 한 번 누르면 설정 링크에 포커스가 이동해야 합니다.":"예) “설정” 버튼을 누르고 Escape 키를 누르세요. 설정 창이 닫혀야 합니다.";
}
for (const input of ["#check-plan", "#functional", "#compiled", "#scoped", "#memory", "#resilient", "#separate", "#recovery", "#verify-goal", "#planned", "#discover"])
  $(input).onchange = strategy;
const openFunctional = new URLSearchParams(location.search).get("mode") === "functional";
if (openFunctional) $("#functional").checked = true;
strategy();
$("#reload").onclick = $("#retry").onclick = () => refresh();
for (const [button, id] of [
  ["#new-run", "#setup"],
  ["#remove", "#confirm"],
]) {
  const dialog = $(id);
  $(button).onclick = () => {
    closeChoice();
    if (id === "#confirm") {
      text(
        "#confirm p",
        current.title + " 기록과 화면을 삭제합니다. 되돌릴 수 없습니다.",
      );
      dialog.dataset.run = current.id;
    }
    $(".form-error", dialog).textContent = "";
    if (id === "#setup") {
      $("#check-plan").checked = true;
      $("#verify-goal").checked = true;
      $("#recovery").checked = true;
      $("#separate").checked = true;
      $("#resilient").checked = true;
      $("#memory").checked = true;
      $("#scoped").checked = true;
      $("#compiled").checked = true;
      strategy();
    }
    dialog.showModal();
  };
  $("form", dialog).onsubmit = async (event) => {
    event.preventDefault();
    const submit = $('button[type="submit"]', dialog);
    if (submit.disabled) return;
    const error = $(".form-error", dialog);
    submit.disabled = true;
    error.textContent = "";
    try {
      let runId = null;
      if (id === "#setup") {
        const goal = $("#goal").value.trim();
        const discover=$("#discover").checked;
        if (!goal && !discover) throw Error("확인할 동작을 입력하세요.");
        if (
          !/^http:\/\/(?:127\.0\.0\.1|localhost):[1-9][0-9]{3,4}(?:[/?#][^\s\\]*)?$/.test(
            $("#url").value.trim(),
          )
        )
          throw Error(
            "http://localhost:3000/처럼 로컬 서버 주소와 포트를 입력하세요.",
          );
        const { id: created } = await api(endpoint, "POST", {
          url: $("#url").value.trim(),
          ...($("#functional").checked ? { functional:true, discover:true } : {}),
          ...($("#functional").checked && !$("#check-plan").checked ? { checked:false } : {}),
          ...(discover ? { discover:true, separate:!$("#separate").disabled && $("#separate").checked } : {}),
          ...(discover && !$("#compiled").disabled && !$("#compiled").checked ? { compiled:false } : {}),
          ...(discover && !$("#scoped").disabled && !$("#scoped").checked ? { scoped:false } : {}),
          ...(discover && !$("#memory").disabled && !$("#memory").checked ? { memory:false } : {}),
          ...(discover && !$("#resilient").disabled && !$("#resilient").checked ? { resilient:false } : {}),
          ...(discover && !$("#verify-goal").checked ? { verify_goal:false } : {}),
          ...(discover && $("#verify-goal").checked && !$("#recovery").checked ? { recovery:false } : {}),
          goal,
          viewport: $("[name=viewport]:checked").value,
        });
        runId = created;
      } else await api(runPath(dialog.dataset.run), "DELETE");
      dialog.close();
      await refresh(runId, null);
    } catch (e) {
      error.textContent = e.message;
    } finally {
      submit.disabled = false;
    }
  };
}
refresh().then(() => {
  if (openFunctional && !$("#new-run").disabled && !$("#setup").open) $("#new-run").click();
});
