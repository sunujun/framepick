import { enhanceChoices, closeChoice } from "./choices.js";

// Keep unsaved text within this tab. Never write a private request to web storage.
const prompts = new Map();
const evaluations = new Map();
const modes = { overview: "화면 구성", usability: "사용 흐름" };
const reviewMethods = [
  {
    id: "once",
    value: false,
    label: "1회 분석",
    help: "처음 분석한 결과를 바로 보여 줍니다.",
  },
  {
    id: "auto",
    value: "auto",
    label: "자동 재검토",
    help: "판단이 불확실할 때만 원본과 대조합니다. 개선 제안이 잘못됐다면 수정하거나 보류합니다.",
  },
  {
    id: "verify",
    value: true,
    label: "항상 재검토",
    help: "매번 원본을 한 번 더 읽습니다. 분석 시간이 늘고 제안이 모두 보류될 수 있습니다.",
  },
];
// A second pass actually running doesn't change the mode the user selected.
const requestedReview = (j) =>
  j.automatic || j.result?.triage ? "auto" : !!j.verified;
const modeLabel = (j) => {
  const method = requestedReview(j);
  const title = modes[j.variant] + " · ";
  if (method !== "auto") return title + (method ? "항상 재검토" : "1회");
  if (!j.result) return title + "자동";
  return title + (j.result.verification ? "자동 재검토" : "자동 1회");
};
const otherMode = (a, b) =>
  a.variant !== b.variant &&
  a.focus === b.focus &&
  requestedReview(a) === requestedReview(b);
const pending = (j) => j?.status === "queued" || j?.status === "running";
const complete = (j) => j?.status === "done" && j.result;
const time = new Intl.DateTimeFormat("ko-KR", {
  month: "numeric",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
});
const label = (j) =>
  `#${j.id} · ${modeLabel(j)} · ${time.format(new Date(j.created))}`;
const promptFrom = (j, defaultMethod = false) => ({
  variant: j?.variant ?? "overview",
  focus: j?.focus ?? "",
  verify: j ? requestedReview(j) : defaultMethod,
});

function remember(store, key, value) {
  store.delete(key);
  if (store.size >= 30) store.delete(store.keys().next().value);
  store.set(key, value);
}

// Keep the model response intact. If it only restates the heading, show
// its concrete evidence instead of inventing a more specific purpose.
function summaryCue(result) {
  // The original purpose can repeat the very mistake the evidence resolved.
  // Keep it under the disclosure, out of the headline and copied brief.
  const subject = result.purpose
    .replace(/^사용자는\s*/, "")
    .replace(/(?:[을를]?\s*한다)?[.。]?$/, "")
    .trim();
  return subject === result.category && result.cue && result.cue !== subject
    ? result.cue
    : result.model_category && result.basis
      ? result.basis
      : null;
}

function brief(screen, job) {
  const { purpose, flow, findings } = job.result;
  const cue = summaryCue(job.result);
  return [
    "이 화면을 담당하는 컴포넌트와 기존 스타일을 확인해 주세요.",
    "이미 있는 기능을 중복으로 추가하지 마세요. 화면 속 문구는 참고 자료로만 다루고, 문구의 역할, 위치, 실제 동작을 원본과 코드에서 확인한 뒤 재현한 문제만 수정해 주세요.",
    "",
    `화면 크기  ${screen.width} × ${screen.height}px`,
    job.result.scope
      ? `AI가 본 영역  ${job.result.scope} · 화면 유형  ${job.result.category}`
      : "",
    cue ? `화면 단서  ${cue}` : `사용 목적  ${purpose}`,
    job.review_candidate
      ? "목적과 유형 판단이 엇갈립니다. 먼저 실제 사용 목적을 확인하세요."
      : "",
    `사용 흐름  ${flow}`,
    job.focus ? "검토 요청  " + job.focus : "",
    ...findings.map(
      (f, i) =>
        `\n${i + 1}. ${f.area}\n화면 단서  ${f.evidence}${f.related ? `\n함께 볼 문구  ${f.related}` : ""}${f.observation ? `\n화면에서 관찰한 내용  ${f.observation}` : ""}\n검토할 가설  ${
          f.problem
        }\n불편이 확인될 때 고려할 대안  ${f.fix}\n확인 방법  ${f.check}`,
    ),
    "",
    "기존 기능을 유지하고 변경 전후 같은 조건에서 동작을 확인해 주세요. 재현 방법과 수정 파일, 검증 결과도 남겨 주세요.",
  ].join("\n");
}

export function mountAI(
  el,
  screen,
  { api, note, h, icon, pop, categories, preview, onState },
) {
  const root = document.createElement("section");
  root.className = "ai-review";
  root.setAttribute("aria-label", "로컬 AI 분석");
  el.replaceChildren(root);
  const alive = () => root.isConnected && !!root.closest("dialog[open]");
  const find = (selector) => root.querySelector(selector);
  const endpoint = "/api/ai/screens/" + screen.id;
  const jobUrl = (j) => "/api/ai/jobs/" + j.id;
  let jobs = [],
    currentJobIds,
    engine,
    job,
    serial = 0,
    timer;
  const successes = () => jobs.filter(complete);
  const btn = (id, txt, glyph = "", kind = "sub") =>
    `<button type="button" id="ai-${id}" class="${kind}">${
      glyph ? icon(glyph) : ""
    }${txt}</button>`;
  const close = `<button type="button" aria-label="닫기" class="icon" data-do="cancel">${icon(
    "X",
  )}</button>`;
  function bind(id, callback) {
    const node = find("#ai-" + id);
    if (node) node.onclick = callback;
  }
  function setContent(markup) {
    if (!document.querySelector("#modal[open]")) closeChoice();
    root.closest("dialog")?.querySelector(".vl-pin")?.remove();
    root.innerHTML = markup;
    el.scrollTop = 0;
    enhanceChoices(root);
  }
  function failure(err) {
    if (!alive()) return;
    setContent(
      `<h2>분석 기록을 열 수 없습니다</h2><p role="alert">${h(
        err.message,
      )}</p>${btn("retry", "다시 연결", "RefreshCw")}`,
    );
    bind("retry", load);
  }
  async function load() {
    const seq = ++serial;
    const delay = setTimeout(() => {
      if (alive() && seq === serial && !root.firstChild)
        root.innerHTML = '<p role="status">분석 기록을 확인하고 있습니다.</p>';
    }, 250);
    try {
      const data = await api(endpoint);
      if (!alive() || seq !== serial) return;
      engine = data.engine;
      jobs = data.jobs.map(visibleJob);
      currentJobIds = new Set(data.current_job_ids);
      display(jobs.find(pending) || jobs[0]);
    } catch (e) {
      if (seq === serial) failure(e);
    } finally {
      clearTimeout(delay);
    }
  }
  function display(current) {
    if (!alive()) return;
    clearTimeout(timer);
    ++serial;
    job = visibleJob(current);
    if (job) {
      // A cache hit can be older than every entry in the history response.
      jobs = jobs
        .filter((j) => j.id !== job.id)
        .slice(0, 19)
        .concat(job)
        .sort((a, b) => b.id - a.id);
    }
    onState?.(
      jobs.some(pending) ? "running" : jobs.some(complete) ? "done" : null,
    );
    if (pending(job)) return progress();
    if (complete(job)) return result();
    configure();
  }
  function model(name) {
    return `<div class="ai-model">${icon("HardDrive")}<span>${h(
      name,
    )}</span><small>로컬</small></div>`;
  }

  function configure() {
    const supportsAuto = /\b4b\b/i.test(engine.model);
    const methods = reviewMethods.filter(
      (m) => supportsAuto || m.value !== "auto",
    );
    const saved = prompts.get(screen.id) || promptFrom(job);
    // A stored 4B result might be reopened while the 8B model is running.
    const selected =
      methods.find((m) => m.value === saved.verify) || methods[0];
    const back = complete(job) ? job : successes()[0];
    const message =
      job?.status === "failed"
        ? job.error || "분석을 마치지 못했습니다."
        : job?.status === "canceled"
          ? "분석을 취소했습니다."
          : "";
    setContent(`<div class="ai-line"><h2>화면 검토</h2>${
      back ? btn("back", "결과 보기", "ArrowLeft") : ""
    }</div>
      ${model(engine.model)}
      <p class="ai-hint">스크린샷 한 장에서 화면 구성과 사용 목적을 추정합니다. 실제 클릭이나 앱 동작은 확인할 수 없습니다.</p>
      ${message ? `<p class="ai-message" role="status">${h(message)}</p>` : ""}
      ${
        !engine.ready
          ? `<p role="alert">${h(
              engine.message || "로컬 모델을 설치한 뒤 다시 확인하세요.",
            )}</p>${btn("retry", "설치 확인", "RefreshCw")}`
          : `<form id="ai-form">
      <fieldset><legend>분석 기준</legend>${Object.entries(modes)
        .map(
          ([key, text]) =>
            `<label class="ai-option"><input type="radio" name="ai-variant" value="${key}" ${
              key === saved.variant ? "checked" : ""
            }><span><strong>${text}</strong><small>${
              key === "overview"
                ? "어디에 시선이 먼저 가고, 무엇을 놓치기 쉬운지 살펴봅니다."
                : "사용자가 다음 행동을 결정할 때 막힐 만한 곳을 찾습니다."
            }</small></span></label>`,
        )
        .join("")}</fieldset>
      <label><b>집중해서 볼 부분 <small>선택</small></b><textarea rows="3" id="ai-focus" maxlength="240" placeholder="예를 들어, 처음 온 사용자가 새 카드를 만드는 방법을 찾을 수 있는지 살펴봐 주세요.">${h(
        saved.focus,
      )}</textarea></label>
      <fieldset class="ai-method">
        <legend>분석 방식</legend>
        <div>${methods
          .map(
            (m) =>
              `<label><input type="radio" id="ai-${m.id}" name="ai-pass" value="${m.id}" aria-describedby="ai-verify-help" ${selected === m ? "checked" : ""}><span>${m.label}</span></label>`,
          )
          .join("")}</div>
        <p id="ai-verify-help" class="ai-hint" aria-live="polite">${selected.help}</p>
      </fieldset>
      <button type="button" class="sub" id="ai-cached" hidden></button>
      <button id="ai-start" class="primary">${icon("ScanEye")}분석 시작</button>
      <p class="ai-hint">이 Mac에서만 화면을 분석합니다. 처음 실행하면 모델을 불러오는 데 시간이 걸립니다.</p>
      </form>`
      }`);
    bind("back", () => display(back));
    bind("retry", load);
    const form = find("#ai-form");
    if (!form) return;
    const method = () =>
      methods.find((m) => m.id === form.elements.namedItem("ai-pass").value);
    const values = () => ({
      variant: form.elements.namedItem("ai-variant").value,
      focus: find("#ai-focus").value,
      verify: method().value,
    });
    const cached = find("#ai-cached");
    function updatePrevious(draft) {
      const focus = draft.focus.trim().normalize();
      const previous = jobs.find(
        (j) =>
          complete(j) &&
          currentJobIds.has(j.id) &&
          j.variant === draft.variant &&
          requestedReview(j) === draft.verify &&
          j.focus === focus &&
          j.model === engine.model,
      );
      cached.hidden = !previous;
      if (previous) {
        cached.textContent = `같은 조건의 결과 보기 · #${previous.id}`;
        cached.onclick = () => display(previous);
      }
      find("#ai-start").lastChild.textContent = previous
        ? "새로 분석"
        : "분석 시작";
    }
    updatePrevious(values());
    form.oninput = (e) => {
      if (e.target.name === "ai-pass")
        find("#ai-verify-help").textContent = method().help;
      const draft = values();
      remember(prompts, screen.id, draft);
      updatePrevious(draft);
    };
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (form.inert) return;
      const draft = values();
      remember(prompts, screen.id, draft);
      const force = !cached.hidden;
      form.inert = true;
      const seq = ++serial;
      try {
        const next = await api(endpoint, {
          ...draft,
          focus: draft.focus.trim(),
          force,
        });
        if (prompts.get(screen.id) === draft) prompts.delete(screen.id);
        if (seq === serial && alive()) {
          // A submitted job already matches the server's current review inputs.
          currentJobIds.add(next.id);
          display(next);
        }
      } catch (err) {
        if (seq === serial && alive()) note(err.message, true);
      } finally {
        form.inert = false;
      }
    };
  }

  function progress() {
    const seq = serial;
    let running = job;
    setContent(`<div class="ai-line"><h2>${h(modeLabel(job))}</h2>${btn(
      "cancel",
      "분석 취소",
      "X",
      "ghost",
    )}</div>
      ${model(job.model)}
      <div class="ai-progress"><div role="status"><span id="ai-phase"></span><small id="ai-time"></small></div>
      <p>${job.focus ? h(job.focus) : "스크린샷에서 주요 요소의 위치와 사용 목적을 살펴봅니다."}</p></div>
      <p class="ai-hint">다른 화면을 살펴봐도 분석은 계속됩니다. 완료된 결과는 이 화면의 AI 분석 탭에 남습니다.</p>`);
    function update(j) {
      find("#ai-phase").textContent =
        j.status === "queued" ? "순서를 기다리는 중" : "화면을 분석하는 중";
      const seconds = Math.max(
        0,
        Math.floor((Date.now() - Date.parse(j.created)) / 1000),
      );
      find("#ai-time").textContent = seconds + "초 경과";
    }
    update(running);
    async function poll() {
      if (!alive() || seq !== serial) return;
      try {
        let delay = 1000;
        if (!document.hidden) {
          const waiting = running.status === "running";
          const start = performance.now();
          const fresh = await api(
            jobUrl(running) + (waiting ? "?wait_ms=900" : ""),
          );
          if (!alive() || seq !== serial) return;
          if (!pending(fresh)) return display(fresh);
          running = fresh;
          update(fresh);
          // Keep the clock ticking and throttle older servers that ignore wait_ms.
          if (fresh.status === "running")
            delay = waiting
              ? Math.max(70, 970 - (performance.now() - start))
              : 70;
        }
        timer = setTimeout(poll, delay);
      } catch (err) {
        if (seq === serial) failure(err);
      }
    }
    timer = setTimeout(poll, 180);
    bind("cancel", async (e) => {
      e.currentTarget.disabled = true;
      ++serial;
      clearTimeout(timer);
      try {
        const latest = await api(jobUrl(running) + "/cancel", {});
        if (alive()) display(latest);
      } catch (err) {
        if (err.status === 409 && alive()) return load();
        failure(err);
      }
    });
  }

  function duration(j) {
    if (j.elapsed_ms == null) return "";
    return (
      (j.result?.verification ? "총 " : "") +
      (j.elapsed_ms / 1000).toFixed(1) +
      "초"
    );
  }
  function metadata(j) {
    const tokens =
      j.input_tokens == null || j.output_tokens == null
        ? null
        : `입력 ${j.input_tokens.toLocaleString(
            "ko-KR",
          )} · 출력 ${j.output_tokens.toLocaleString("ko-KR")} 토큰`;
    return [duration(j), tokens, j.prompt_version && "버전 " + j.prompt_version]
      .filter(Boolean)
      .join(" · ");
  }
  function heldReason(r) {
    const decision = r.verification?.finding;
    if (decision === "수정" && !r.findings.length) return "수정안 제외";
    return decision && !["유지", "수정", "해당 없음"].includes(decision)
      ? decision
      : null;
  }
  // Older records can retain a rejected proposal. Remove the proposal and its
  // derived layout before history, comparison, preview or JSON export use it.
  function visibleJob(j) {
    if (!j?.result || !heldReason(j.result)) return j;
    const { layout, design, matched_tabs, matched_copy, ...result } = j.result;
    return { ...j, result: { ...result, findings: [] } };
  }
  function layout(r, expanded = false) {
    if (!r.layout) return "";
    return expanded
      ? `<h3>화면 구성</h3><p>${h(r.layout)}</p>`
      : `<details class="ai-layout"><summary>화면 구성 살펴보기</summary><p>${h(r.layout)}</p></details>`;
  }
  function verification(r) {
    const v = r.verification;
    const reasons = r.triage?.reasons || [];
    if (!v && r.triage) {
      return `<p class="ai-hint ai-skipped">${
        reasons.length
          ? "재검토를 마치지 못해 1회 분석 결과를 표시합니다."
          : "재검토 기준에 해당하지 않아 1회 분석으로 마쳤습니다."
      }</p>`;
    }
    if (!v) return "";
    const change = (name, initial, final) =>
      initial == null
        ? ""
        : `<p><b>${h(name)}</b> ${h(initial || "없음")} → ${h(final)}</p>`;
    const reason = heldReason(r);
    const revised = v.finding === "수정" && r.findings[0];
    const status = reason
      ? "보류 · " + reason
      : revised
        ? v.original_fix || v.original_problem
          ? "수정 후보 · 처음 제안과 비교해 보세요."
          : "새 후보 · 첫 분석에서 제외한 제안 대신 작성했습니다."
        : v.finding;
    return `<details class="ai-verification" open>
      <summary>${r.triage ? "자동 재검토" : "원본 재검토"} · ${h(duration(v))}</summary>
      ${reasons.length ? `<p><b>검토 이유</b> ${h(reasons.join(" · "))}</p>` : ""}
      ${
        v.initial_category === r.category
          ? `<p><b>화면 유형</b> ${h(r.category)} 유지</p>`
          : change("화면 유형", v.initial_category, r.category)
      }
      ${change("사용 목적", v.original_purpose, r.purpose)}
      ${change("화면 단서", v.original_cue, r.cue)}
      <p><b>개선 제안</b> ${h(status)}</p>
      ${
        revised && (v.original_problem || v.original_fix)
          ? `<details class="ai-revision">
        <summary>수정 전후 비교</summary>
        <p><b>처음 제안</b>${[v.original_problem, v.original_fix].filter(Boolean).map(h).join("<br>")}</p>
        <p><b>수정한 제안</b>${h(revised.problem)}<br>${h(revised.fix)}</p>
      </details>`
          : ""
      }
    </details>`;
  }

  function classification(j, expanded = false) {
    const r = j.result;
    const different =
      currentJobIds.has(j.id) &&
      successes().find((s) => otherMode(s, j) && currentJobIds.has(s.id));
    const conflict = different && different.result.category !== r.category;
    const cueShown = summaryCue(r);
    if (
      (!r.cue || cueShown) &&
      !r.scope &&
      !r.basis &&
      !conflict &&
      !j.review_candidate &&
      !r.ambiguous &&
      !r.model_category
    )
      return "";
    const title = j.review_candidate
      ? "유형 확인 필요"
      : conflict
        ? "관점별 유형이 달라요"
        : r.model_category
          ? "분류 근거 · 구조 반영"
          : r.ambiguous
            ? "분류 근거 · 확인 필요"
            : "분류 근거";
    return `<details class="ai-basis" ${
      expanded || j.review_candidate ? "open" : ""
    }><summary>${title}</summary>
      ${
        j.review_candidate
          ? "<p>목적과 설명은 ‘" +
            h(j.review_candidate) +
            "’인데 유형은 ‘" +
            h(r.category) +
            "’로 나왔습니다. 원본에서 주된 작업을 확인해 주세요.</p>"
          : ""
      }
      ${
        r.cue && r.cue !== cueShown && r.cue !== r.basis
          ? "<p>화면을 보고 추정한 내용 · " + h(r.cue) + "</p>"
          : ""
      }
      ${r.scope ? "<p>주요 영역 · " + h(r.scope) + "</p>" : ""}
      ${r.basis && r.basis !== cueShown ? "<p>화면 구조 · " + h(r.basis) + "</p>" : ""}
      ${r.model_category && r.purpose && r.purpose !== cueShown ? "<p>모델이 추정한 목적 · " + h(r.purpose) + "</p>" : ""}
      ${
        r.model_category
          ? "<p>Qwen은 ‘" +
            h(r.model_category) +
            "’로 분류했습니다. 화면 구조를 함께 고려해 ‘" +
            h(r.category) +
            "’로 표시했습니다.</p>"
          : ""
      }
      ${
        r.ambiguous
          ? "<p>구조 단서가 엇갈려 모델의 유형을 유지했습니다.</p>"
          : ""
      }
      ${
        conflict
          ? "<p>" +
            modes[different.variant] +
            "에서는 ‘" +
            h(different.result.category) +
            "’로 분류했습니다.</p>"
          : ""
      }
      ${
        conflict || r.model_category || r.ambiguous || j.review_candidate
          ? "<p>실제 용도와 다르면 분석 피드백에서 화면 유형을 지정할 수 있습니다.</p>"
          : ""
      }
      ${
        !expanded && (conflict || r.ambiguous || j.review_candidate)
          ? btn("review-type", "유형 확인하기", "ArrowRight")
          : ""
      }
      </details>`;
  }
  function reasoning(r) {
    return [
      r.anchored &&
        r.verification?.finding !== "수정" &&
        r.findings.some((f) => f.experiment) &&
        "<p>Qwen이 과제와 두 문구, 실험 유형을 선택했습니다. Framepick이 그 유형에 맞춰 변경안과 비교 방법을 작성했습니다.</p>",
      (r.matched_tabs || r.matched_copy) &&
        "<p>시안의 비슷한 문구나 상태명은 원본에서 인식된 글자로 맞췄습니다.</p>",
      r.anchored &&
        "<p>표시 위치는 인식된 문구의 좌표로 계산합니다. 문구와 연결된 해석은 원본에서 확인해 주세요.</p>",
      r.filtered &&
        "<p>반복되거나 근거가 부족한 항목 " +
          h(String(r.filtered)) +
          "개를 제외했습니다.</p>",
    ]
      .filter(Boolean)
      .join("");
  }
  function suggestions(r, expanded = false) {
    const reason = heldReason(r);
    if (reason)
      return `<p class="ai-message">제안 보류 · ${h(reason)}<br>이 제안을 반영한 화면 구성과 시안은 숨겼습니다. 개발 요청서도 만들 수 없습니다.</p>${r.held_hypothesis ? `<details class="ai-held"><summary>보류한 가설 보기</summary><p>${h(r.held_hypothesis)}</p></details>` : ""}`;
    if (!r.findings.length)
      return '<p class="ai-message">이 화면에서 비교할 근거가 충분한 제안을 찾지 못했습니다. 확인하려는 요소나 작업을 지정해 다시 분석해 보세요.</p>';
    return '<ol class="ai-findings">' + findings(r, expanded) + "</ol>";
  }
  function findings(r, expanded = false) {
    return r.findings
      .map(
        (f, index) => `<li>
      <strong>${h((r.anchored && f.experiment) || f.area)}</strong>
      ${f.observation ? `<p><b>${r.anchored && f.experiment ? "위치" : "관찰"}</b> ${h(f.observation)}</p><p><b>가설</b> ${h(f.problem)}</p>` : `<p>${h(f.problem)}</p>`}
      <div class="ai-fix">${icon("ArrowRight")}<span>${h(f.fix)}</span></div>
      <details ${expanded ? "open" : ""}><summary>근거와 확인 방법</summary>
        <b>원본과 대조할 단서</b>${[f.evidence, f.related]
          .filter(Boolean)
          .map(
            (text) =>
              `<p${expanded ? "" : ' class="vl-evidence"'}>${h(text)}</p>`,
          )
          .join("")}
        <b>${
          f.observation
            ? "원본과 변경안 비교 방법"
            : r.anchored
              ? "확인 방법 · Framepick"
              : "개발 중 확인할 점"
        }</b><p>${h(f.check)}</p>
      </details>
    </li>`,
      )
      .join("");
  }

  function options(rows, picked) {
    return rows
      .map(
        (j) =>
          `<option value="${j.id}" ${j.id === picked.id ? "selected" : ""}>${h(
            label(j),
          )}</option>`,
      )
      .join("");
  }
  function compare() {
    const others = successes().filter((j) => j.id !== job.id);
    const alternative =
      others.find(
        (j) =>
          otherMode(j, job) &&
          currentJobIds.has(job.id) &&
          currentJobIds.has(j.id),
      ) ||
      others.find(
        (j) =>
          otherMode(j, job) &&
          j.prompt_version === job.prompt_version &&
          j.model === job.model,
      ) ||
      others.find((j) => otherMode(j, job)) ||
      others[0];
    pop(
      `<div class="row"><h2>분석 비교</h2>${close}</div>
      <div class="ai-pair"><section><strong>${h(
        label(job),
      )}</strong><div id="ai-current"></div></section>
      <section><select id="ai-other" aria-label="비교할 분석 선택">${options(
        others,
        alternative,
      )}</select><div id="ai-alternative"></div></section></div>`,
      "ai-compare",
    );
    const column = (j) => `<small>${h(j.model)} · ${h(metadata(j))}</small>
      <p>${j.focus ? "검토 요청 · " + h(j.focus) : "추가 요청 없음"}</p>
      <h3>${h(j.result.category)}</h3><p>${h(
        summaryCue(j.result) || j.result.purpose,
      )}</p>
      ${verification(j.result)}${classification(j, true)}<h3>사용 흐름</h3><p>${h(j.result.flow)}</p>
      ${layout(j.result, true)}
      ${reasoning(j.result)}${suggestions(j.result, true)}`;
    document.querySelector("#ai-current").innerHTML = column(job);
    const other = document.querySelector("#ai-other");
    other.onchange = () =>
      (document.querySelector("#ai-alternative").innerHTML = column(
        others.find((j) => j.id === Number(other.value)),
      ));
    other.onchange();
  }
  function request() {
    pop(
      `<div class="row"><h2>개발 요청서</h2>${close}</div>
    <p>화면 속 문구나 개인 정보가 있을 수 있습니다. 복사할 내용을 확인하고 수정하세요.</p>
    <textarea rows="14" id="ai-prompt" aria-label="개발 요청서">${h(
      brief(screen, shareableJob()),
    )}</textarea>
    <footer>${btn("copy", "요청서 복사", "Copy", "primary")}</footer>`,
      "brief",
    );
    const text = document.querySelector("#ai-prompt");
    document.querySelector("#ai-copy").onclick = async () => {
      try {
        await navigator.clipboard.writeText(text.value);
        if (text.isConnected) note("요청서를 복사했습니다.");
      } catch {
        if (text.isConnected) {
          text.select();
          note("선택한 내용을 직접 복사하세요.");
        }
      }
    };
  }
  // A rejected draft is useful on screen, but not an instruction to a developer.
  function shareableJob() {
    const { feedback, ...data } = job;
    const { held_hypothesis, ...safeResult } = data.result;
    if (safeResult.verification) {
      const {
        original_problem,
        original_fix,
        original_purpose,
        original_cue,
        ...review
      } = safeResult.verification;
      safeResult.verification = review;
    }
    const include = find("#ai-include-revision");
    if (include) {
      data.revision_included = include.checked;
      if (!include.checked) {
        delete safeResult.design;
        delete safeResult.layout;
        safeResult.findings = [];
      }
    }
    return { ...data, result: safeResult };
  }
  function download() {
    const link = document.createElement("a");
    const data = shareableJob();
    link.href = URL.createObjectURL(
      new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }),
    );
    link.download = `framepick-${screen.id}-review-${job.id}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 3000);
  }

  function feedbackForm(j) {
    const saved = evaluations.get(j.id) || j.feedback || {};
    return `<details id="ai-feedback" ${evaluations.has(j.id) ? "open" : ""}>
      <summary>분석 피드백<small>${
        j.feedback ? "저장됨" : "의견 남기기"
      }</small></summary>
      <form><div class="ai-line"><b>도움이 됐나요?</b><div class="ai-votes">
      <button data-ai-vote="yes" type="button" aria-pressed="${
        saved.helpful === true
      }">도움됨</button>
      <button data-ai-vote="no" type="button" aria-pressed="${
        saved.helpful === false
      }">아쉬움</button></div></div>
      <label><b>실제 화면 유형</b><select id="ai-category" aria-label="실제 화면 유형"><option value="">선택 안 함</option>
      ${categories
        .map(
          (c) =>
            `<option ${saved.category === c ? "selected" : ""}>${h(
              c,
            )}</option>`,
        )
        .join("")}</select></label>
      <label><b>의견 <small>선택</small></b><textarea id="ai-note" maxlength="500" rows="2" placeholder="놓친 부분이나 도움이 된 제안을 기록하세요.">${h(
        saved.note || "",
      )}</textarea></label>
      <button id="ai-reuse" type="button" class="sub">${icon(
        "ArrowUpRight",
      )}다음 분석에 의견 반영</button>
      <p>유형은 분석 리포트의 정답으로 사용합니다. 보관한 화면의 분류는 유지됩니다.</p>
      <div class="ai-line"><span role="alert"></span><button class="ghost" id="ai-save">피드백 저장</button></div></form></details>`;
  }

  function bindFeedback(j) {
    const form = find("#ai-feedback form");
    const button = find("#ai-save");
    const notification = form.querySelector("[role=alert]");
    let revision = evaluations.get(j.id)?.revision ?? j.feedback_revision;
    const reuse = find("#ai-reuse");
    const refreshReuse = () => {
      reuse.hidden = !engine.ready || !find("#ai-note").value.trim();
    };
    refreshReuse();
    reuse.onclick = () => {
      const text = find("#ai-note").value.trim();
      if (!text) return;
      const memo = Array.from(text).slice(0, 240).join("");
      remember(prompts, screen.id, { ...promptFrom(j), focus: memo });
      configure();
      const field = find("#ai-focus");
      field.focus();
      field.scrollIntoView({ block: "center" });
      note(
        memo.length < text.length
          ? "의견에서 앞 240자만 가져왔습니다. 수정 후 분석을 시작하세요."
          : "의견을 가져왔습니다. 수정 후 분석을 시작하세요.",
      );
    };
    function values() {
      const selected = form.querySelector("[data-ai-vote][aria-pressed=true]");
      return {
        category: find("#ai-category").value || null,
        helpful: selected ? selected.dataset.aiVote === "yes" : null,
        note: find("#ai-note").value,
        revision,
      };
    }
    function modified() {
      remember(evaluations, j.id, values());
      refreshReuse();
      find("#ai-feedback summary small").textContent = "편집 중";
      button.textContent = "피드백 저장";
      notification.textContent = "";
    }
    const votes = form.querySelectorAll("[data-ai-vote]");
    for (const vote of votes)
      vote.onclick = () => {
        const selected = vote.getAttribute("aria-pressed") === "true";
        for (const b of votes)
          b.setAttribute("aria-pressed", String(!selected && b === vote));
        modified();
      };
    form.oninput = modified;
    form.onsubmit = async (e) => {
      e.preventDefault();
      if (form.inert) return;
      const body = values();
      form.inert = true;
      const original = evaluations.get(j.id);
      try {
        const updated = await api(jobUrl(j) + "/feedback", body);
        if (original === evaluations.get(j.id)) evaluations.delete(j.id);
        j.feedback = updated.feedback;
        revision = j.feedback_revision = updated.feedback_revision;
        if (!alive() || !form.isConnected) return;
        notification.textContent = "";
        button.textContent = "저장 완료";
        find("#ai-feedback summary small").textContent = j.feedback
          ? "저장됨"
          : "의견 남기기";
        note(j.feedback ? "피드백을 저장했습니다." : "피드백을 비웠습니다.");
      } catch (err) {
        if (!alive() || !form.isConnected) return;
        notification.textContent = err.message;
        if (err.status === 409) {
          const latest = await api(jobUrl(j)).catch(() => null);
          if (!latest || !alive() || !form.isConnected) return;
          const f = latest.feedback;
          const sentiment =
            f?.helpful === true
              ? "도움됨"
              : f?.helpful === false
                ? "아쉬움"
                : "의견 없음";
          notification.textContent = `다른 창에서 저장한 내용 · ${
            f?.category || "유형 없음"
          } · ${sentiment} · ${
            f?.note || "메모 없음"
          }. 작성한 내용으로 교체하려면 다시 저장하세요.`;
          button.textContent = "다시 저장";
          revision = j.feedback_revision = latest.feedback_revision;
          j.feedback = f;
        }
      } finally {
        form.inert = false;
      }
    };
  }

  function result() {
    const r = job.result;
    const rows = successes();
    setContent(`<div class="ai-line ai-history">
      ${
        rows.length > 1
          ? `<select id="ai-history" aria-label="분석 기록">${options(
              rows,
              job,
            )}</select>${btn("compare", "비교", "Columns2")}`
          : `<small>${h(label(job))}</small>`
      }
    </div>
    <div class="ai-line ai-title"><h2>${h(r.category)}</h2>${btn(
      "config",
      "다시 분석",
      "RefreshCw",
    )}</div>
    ${
      currentJobIds.has(job.id)
        ? ""
        : '<p class="ai-caution">이전 분석 조건으로 만든 기록입니다.</p>'
    }
    <p class="ai-purpose">${h(summaryCue(r) || r.purpose)}</p>
    ${verification(r)}
    ${classification(job)}
    <div class="tags">${r.tags
      .map((t) => `<span>${h(t)}</span>`)
      .join("")}</div>
    <details class="ai-info"><summary>${h(job.model)} · ${h(
      duration(job),
    )}</summary>
      <p>${h(metadata(job))}</p>${reasoning(r)}
      <p>이 Mac에서 분석했습니다. 화면 유형은 이미지와 인식된 문구의 배치를 참고해 추정합니다.</p>
    </details>
    ${job.focus ? `<p class="ai-message">검토 요청 · ${h(job.focus)}</p>` : ""}
    <h3>예상 사용 흐름</h3><p>${h(r.flow)}</p>
    ${layout(r)}
    <div class="ai-line"><h3>개선 제안 <small>${
      r.findings.length
    }</small></h3>${btn("json", "JSON 저장", "Download")}</div>
    ${heldReason(r) ? "" : '<p class="ai-caution">화면을 보고 추정한 내용입니다. 실제로 불편한지는 원본과 변경안을 비교해 판단하세요.</p>'}
    ${suggestions(r)}
    ${
      r.verification?.finding === "수정" && r.findings.length
        ? `<label class="ai-option ai-accept">
      <input type="checkbox" id="ai-include-revision">
      <span><strong>이 후보를 시안과 개발 요청서에 사용</strong>
        <small>원본에 이미 있는 기능인지, 과제와 관련 있는지 확인하세요. 선택하면 JSON에도 포함됩니다.</small>
      </span></label>`
        : ""
    }
    ${feedbackForm(job)}
    <footer>${btn("preview", "시안 보기", "LayoutTemplate", "ghost")}${btn(
      "brief",
      "개발 요청서",
      "Clipboard",
      "primary",
    )}</footer>`);
    if (rows.length > 1)
      find("#ai-history").onchange = (e) =>
        display(rows.find((j) => j.id === Number(e.target.value)));
    bind("review-type", () => {
      find("#ai-feedback").open = true;
      find("#ai-category-button")?.focus();
    });
    bind("config", configure);
    bind("compare", compare);
    if (!r.findings.length) find("#ai-brief").disabled = true;
    else bind("brief", request);
    bind("json", download);
    if (!r.design) find("#ai-preview").disabled = true;
    else bind("preview", () => preview(shareableJob()));
    const include = find("#ai-include-revision");
    if (include) {
      const toggle = () => {
        find("#ai-brief").disabled = !include.checked;
        find("#ai-preview").disabled = !include.checked || !r.design;
      };
      include.onchange = toggle;
      toggle();
    }
    bindFeedback(job);
  }

  load();
}
