import { closeChoice, enhanceChoices, syncChoice } from "./choices.js";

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
  // Don't round a routed score up to its cutoff, even if very close.
  const value = Number((100 * n).toFixed(3));
  if (value === 100 && n < 1) return "99.999% 초과";
  return n < threshold && value >= 100 * threshold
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
const sampleName = (s) => s.host || "화면 " + s.id;
const routingNames = {
  cascade: "동시 로드",
  consensus: "불일치 반영",
  lazy: "필요할 때 로드",
  queued: "모아서 재검토",
};
const isRoute = (m) => Object.hasOwn(routingNames, m.id);
const switchesModels = (m) => m.id === "lazy" || m.id === "queued";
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
        (run?.status === "running"
          ? " 마지막 결과를 표시합니다. 자동으로 다시 시도합니다."
          : " 새로고침을 눌러 다시 시도하세요."),
    );
  } finally {
    clearTimeout(timeout);
    if (current === request) {
      $("#refresh").removeAttribute("aria-busy");
      if (
        (run?.status === "running" || waitForTracking()) &&
        !document.hidden
      ) {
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
  warning(
    run.error ||
      (run.status === "failed"
        ? "실험이 중단되어 완료된 결과만 표시합니다."
        : timingInvalid()
          ? "잠자기 또는 시스템 시간 변경이 감지됐습니다. 속도 비교는 다시 실행하세요."
          : ""),
  );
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

function routingSummary(m) {
  const assisted = m.id === "consensus";
  const prefix = m.id === "cascade" ? "" : m.id + "-";
  const count = m.done
    ? `${m.reviewed} / ${m.done}장`
    : run.status === "failed"
      ? "미실행"
      : "대기";
  const rule = assisted
    ? "화면 분류기·SigLIP의 판단에 따라 기준 조정"
    : `4B 선택 점수 ${score(m.threshold)} 미만 또는 확인 불가`;
  const metric = (key) => (m.done && isNumber(m[key]) ? m[key] + "건" : "—");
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
    ${m.id === "queued" ? `<div class="queue-wait"><span>재검토 평균 대기 <b>${time(m.wait_mean_ms)}</b></span><span>처리 시간에서 제외</span></div>` : ""}
  </section>`;
}

function renderRouting() {
  const routes = run.models.filter(isRoute);
  const target = $("#routing");
  target.hidden = $('[data-filter="reviewed"]').hidden = !routes.length;
  target.dataset.count = routes.length;
  const content = routes.map(routingSummary).join("");
  if (target.innerHTML !== content) target.innerHTML = content;
}

function renderMetrics() {
  const allComplete = run.models.every(
    (m) => m.done === run.count && !m.failed,
  );
  function best(key, larger) {
    if (timingInvalid() && key.endsWith("_ms")) return;
    if (!allComplete || !run.models.every((m) => isNumber(m[key]))) return;
    const values = run.models.map((m) => m[key]);
    if (new Set(values).size > 1)
      return (larger ? Math.max : Math.min)(...values);
  }
  const columns = [
    ["macro_f1", percent, "Macro F1"],
    ["median_ms", time, "중앙값"],
    ["mean_ms", time, "평균"],
    ["p90_ms", time, "P90"],
    ["peak_mib", memory, "최대 메모리"],
  ];
  const leaders = Object.fromEntries(
    columns.map(([key]) => [key, best(key, key === "macro_f1")]),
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
      m.id === "queued" &&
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
      ${columns.map(([key, format, title]) => `<td data-title="${title}" class="${isNumber(m[key]) && leaders[key] === m[key] ? "best" : ""}">${format(m[key])}</td>`).join("")}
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
      const key = verdict(s, m) + p?.label + (p?.reviewed ? "-reviewed" : "");
      if (cell.dataset.key !== key) {
        cell.dataset.key = key;
        cell.lastElementChild.innerHTML =
          answer(s, m) +
          (p?.reviewed ? '<small class="review-mark">8B 재검토</small>' : "");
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
  const counts = { all: 0, wrong: 0, different: 0, reviewed: 0, failed: 0 };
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
      different:
        new Set(
          run.models.map((m) => s.predictions?.[m.id]?.label).filter(Boolean),
        ).size > 1,
      failed: results.includes("failed"),
    };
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

function routingDetail(p, m) {
  const threshold = p.effective_threshold ?? m.threshold;
  const signals =
    m.id !== "consensus"
      ? ""
      : isNumber(p.signal_ms)
        ? `<br>화면 분류기 ${h(p.classifier || "확인 불가")} · SigLIP ${h(p.siglip || "확인 불가")}<br>보조 분석 ${time(p.signal_ms)}`
        : "<br>보조 분석 생략";
  const result = p.review_error
    ? `<span class="miss">8B 재검토 실패 · ${h(p.review_error)} · ${time(p.review_ms)}</span>${p.first ? " · 4B 판정 유지" : ""}`
    : p.reviewed
      ? `8B 재검토 · ${h(p.label || "실패")} · ${time(p.review_ms)}`
      : "4B 판정 확정 · 재검토 생략";
  return `<p class="routing-detail">4B 첫 판정 · ${h(p.first || p.first_error || "실패")} · ${time(p.first_ms)}<br>
    선택 점수 ${score(p.confidence, threshold)} (기준 ${score(threshold)})${signals}<br>
    ${result}${switchesModels(m) ? switching(p) : ""}
    ${m.id === "queued" && p.reviewed ? `<br>별도 대기 ${time(p.wait_ms)} · 처리 시간에서 제외` : ""}</p>`;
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
  $("#predictions").innerHTML = run.models
    .map((m) => {
      const p = s.predictions?.[m.id];
      return `<div><div><b>${modelName(m)}</b>${answer(s, m)}</div>${
        p
          ? p.error
            ? `<p class="miss">${h(p.error)}</p>`
            : `<small>${time(p.ms)} · 최대 ${memory(p.peak_mib)}</small>`
          : ""
      }${isRoute(m) && p ? routingDetail(p, m) : ""}</div>`;
    })
    .join("");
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

function criteria() {
  const resident = run.models.some((m) => m.id === "cascade");
  const lazy = run.models.some((m) => m.id === "lazy");
  const queued = run.models.some((m) => m.id === "queued");
  const token = run.models.find((m) => m.id === "cascade" || switchesModels(m));
  const assisted = run.models.some((m) => m.id === "consensus");
  return `<h3>스크린샷의 대표 유형 분류</h3>
    <p>초기 예열 후 동일한 스크린샷을 같은 순서로 분류합니다. 긴 변이 최대 ${h(run.params?.max_edge || 864)}px인 이미지와 질문만 제시합니다. 사이트 주소, 정답, OCR 결과는 별도로 전달하지 않습니다.</p>
    ${
      token || assisted
        ? `<h3>Qwen 4B → 8B 재검토</h3>
    <p>선택 점수는 4B가 화면 유형 이름의 첫 토큰에 부여한 확률입니다. 정답을 맞힐 가능성과는 다릅니다. 점수가 기준 미만이거나 확인할 수 없으면 8B가 같은 이미지를 다시 분류합니다. 8B의 응답을 읽지 못하면 4B의 판정을 유지합니다.</p>
    ${token ? `<p>토큰 점수 방식은 모든 화면에 같은 기준(${score(token.threshold)})을 적용합니다.</p>` : ""}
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
    ${
      queued
        ? `<p>‘모아서 재검토’는 4B로 모든 화면을 분류한 뒤 대기 중인 화면이 있을 때만 8B를 한 번 시작합니다. 첫 재검토에 모델 교체 시간, 마지막 재검토에 8B 종료 시간을 포함합니다.</p>
    <p>다른 화면을 처리하느라 기다린 시간은 평균·중앙값·P90에서 제외합니다. 재검토 평균 대기는 8B로 보낸 화면만 집계하며, 각 화면의 대기 시간은 상세에서 확인할 수 있습니다.</p>`
        : ""
    }
    ${lazy || queued ? `<p>모델을 교체하는 방식은 한 번에 한 모델만 메모리에 둡니다. 첫 4B 로딩과 초기 예열 이후 교체에 걸린 시간과 그때의 메모리를 화면별로 측정합니다. 교체 합계에는 모델 시작과 종료가 포함됩니다. 아래 초기 로딩은 첫 4B 시작 시간입니다.</p>` : ""}`
        : ""
    }
    <h3>정확도와 Macro F1</h3>
    <p>정확도는 처리한 화면 중 정답을 맞힌 비율(%)입니다. 실패는 오답으로 처리하며 대기 중인 화면은 제외합니다. Macro F1은 정답 표본이 있는 각 유형의 F1 점수를 같은 비중으로 평균한 값입니다. 표에서는 백분율로 표시합니다.</p>
    <h3>분석 시간과 메모리</h3>
    <p>준비된 이미지를 분류하고 답을 해석할 때까지 걸린 시간입니다. 사전 해시 검증, 초기 로딩과 예열을 제외하고 정상 응답만 집계합니다. P90은 응답 90%가 이 시간 안에 끝났다는 뜻입니다.</p>
    <p>모델 서버가 차지한 물리 메모리를 평가 중 ${h(run.params?.sample_interval_ms || 25)}ms마다 확인하고, 관측한 최댓값을 표시합니다. 모델 가중치를 포함하며 1 GiB는 1,024 MiB입니다.</p>
    ${assisted ? "<p>불일치 반영의 초기 로딩에는 Qwen 서버 준비 시간과 보조 모델 예열 시간이 포함됩니다. 방식별 속도는 화면당 평균과 P90으로 비교하세요.</p>" : ""}
    <div class="table-wrap"><table>
      <thead><tr><th scope="col">모델</th><th scope="col">초기 로딩</th><th scope="col">실패 포함 평균</th><th scope="col">최대 메모리</th></tr></thead>
      <tbody>${run.models
        .map(
          (m) => `<tr><th scope="row">${modelName(m)}</th>
        <td>${time(m.load_ms)}</td><td>${time(m.mean_all_ms)}</td><td>${isNumber(m.peak_mib) ? m.peak_mib.toFixed(1) + " MiB" : "—"}</td>
      </tr>`,
        )
        .join("")}</tbody>
    </table></div>
    ${
      run.models.some((m) => isNumber(m.batch_wall_ms))
        ? `<h3>전체 처리 시간</h3>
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
  if (!document.hidden && (run?.status === "running" || waitForTracking()))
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
  const another = run.active_id && run.active_id !== run.id;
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
