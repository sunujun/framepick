import { mountSites } from "./sites.js";
import { attachEvidence, aiReport } from "./ai-inspector.js";
import { mountAI } from "./ai.js";
import { makeAIProposal } from "./ai-proposal.js";
import { enhanceChoices, closeChoice, syncChoice } from "./choices.js";
import { checksTransition, checksStructure, checksFocus, checksRefined, checksSemantic, checksRegion, checksSpatial, integratedReview, regionLabel, reviewEvidence, scansText, validBox } from "./review-evidence.js";
const $ = (s, el = document) => el.querySelector(s);
const h = (s = "") =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const icon = (n) =>
  `<svg class="ic" aria-hidden="true"><use href="/line.svg#${n}"></use></svg>`;
const ib = (n, a, l, c = "") =>
  `<button type="button" class="icon ${c}" data-do="${a}" title="${h(
    l,
  )}" aria-label="${h(l)}">${icon(n)}</button>`;
const btn = (n, a, l, c = "ghost") =>
  `<button type="button" class="${c}" data-do="${a}">${n ? icon(n) : ""}${h(
    l,
  )}</button>`;
const viewer = $("#viewer"),
  modal = $("#modal"),
  search = $("#search");
let lib,
  page =
    new URLSearchParams(location.search).get("page") === "web" ? "web" : "all",
  sort = "최신순",
  cat = "",
  theme = "",
  platform = "",
  filterTag = "",
  matches = new Set(),
  query = "",
  active,
  searchTimer,
  noticeTimer,
  showCount = 36,
  loading = false,
  pending = [],
  requestId = 0,
  showing = "analysis";
let byId = new Map(),
  ordered = [],
  refreshId = 0,
  searchRequest,
  searchId = 0,
  choiceOrigin;
attachEvidence(viewer, () => active);
const writes = new Set(),
  analyzing = new Set();
const normalized = (s) => s.trim().normalize().toLowerCase();
const screen = (id) => byId.get(+id);
const byBoard = () => lib?.boards.find((b) => page === "b" + b.id);
const thumb = (id) => `/media/${id}/thumb`;
const choose = (id, label, arr, val) =>
  `<select id="${id}" aria-label="${label}">${arr
    .map(
      (x) =>
        `<option value="${h(x)}" ${x === val ? "selected" : ""}>${h(
          x || label,
        )}</option>`,
    )
    .join("")}</select>`;
const field = (k, v) => `<label><b>${k}</b>${v}</label>`;
const data = (id) => "/api/screens/" + id;
const showErr = (e) => note(e.message || String(e), true);
async function api(path, body, signal) {
  const form = body instanceof FormData;
  const res = await fetch(
    path,
    body === undefined
      ? { signal }
      : {
          method: "POST",
          headers: {
            "X-Framepick": "local",
            ...(form ? {} : { "Content-Type": "application/json" }),
          },
          body: form ? body : JSON.stringify(body),
        },
  ).catch((e) => {
    if (e.name === "AbortError") throw e;
    throw Error(
      "Framepick 서버와 연결이 끊겼습니다. 서버를 확인한 뒤 다시 시도하세요.",
    );
  });
  const j = await res.json().catch(() => {
    throw Error("서버 응답을 읽지 못했습니다. 다시 시도하세요.");
  });
  if (!res.ok)
    throw Object.assign(
      Error(
        typeof j.detail === "string"
          ? j.detail
          : "요청에 실패했습니다. 입력값과 로컬 서버를 확인하세요.",
      ),
      { status: res.status },
    );
  return j;
}
function note(msg, error = false) {
  const t = $("#toast");
  (modal.open ? modal : viewer.open ? viewer : document.body).append(t);
  t.textContent = msg;
  t.hidden = false;
  t.className = error ? "warn" : "";
  clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => (t.hidden = true), error ? 6500 : 3000);
}
function tidy() {
  const t = $("#toast");
  if (t && t.parentElement !== document.body) {
    t.hidden = true;
    document.body.append(t);
  }
  closeChoice();
}
document
  .querySelectorAll("[data-icon]")
  .forEach((x) => (x.outerHTML = icon(x.dataset.icon)));
const pages = {
  all: ["LayoutGrid", "모든 화면"],
  star: ["Heart", "즐겨찾기"],
  todo: ["ScanLine", "검토 대기"],
  report: ["ChartNoAxesCombined", "분석 리포트"],
  web: ["Globe", "웹 검사"],
};
function nav() {
  const counts = new Map();
  let favorites = 0,
    pendingReview = 0;
  for (const item of lib.items) {
    if (item.favorite) favorites++;
    if (!item.verified) pendingReview++;
    for (const id of item.boards) counts.set(id, (counts.get(id) || 0) + 1);
  }
  const row = (id, ic, t, n, color) =>
    `<button data-page="${id}" ${page === id ? 'aria-current="page"' : ""}>${
      color ? `<i style="--tint:${color}"></i>` : icon(ic)
    }<span>${h(t)}</span><small>${n ?? ""}</small></button>`;
  const a = lib.items;
  $("#nav").innerHTML = `<h4>라이브러리</h4>${Object.entries(pages)
    .map(([id, [ic, t]]) =>
      row(
        id,
        ic,
        t,
        {
          all: a.length,
          star: favorites,
          todo: pendingReview,
        }[id],
      ),
    )
    .join("")}<a class="compare-link" href="/compare.html">${icon(
    "Columns2",
  )}모델 비교</a><h4>내 보드 ${ib("Plus", "board", "보드 만들기")}</h4>${
    lib.boards
      .map((b) =>
        row("b" + b.id, null, b.title, counts.get(b.id) || 0, b.color),
      )
      .join("") || btn("FolderPlus", "board", "첫 보드 만들기")
  }`;
  $("#usage").textContent = `화면 ${a.length}개 · 보드 ${lib.boards.length}개`;
}
let sites;
function changePage(p, fromHistory = false) {
  if (!fromHistory && p !== page && (page === "web" || p === "web")) {
    history.pushState({ page: p }, "", p === "web" ? "/?page=web" : "/");
  }
  ++requestId;
  clearTimeout(searchTimer);
  searchRequest?.abort();
  ++searchId;
  page = p;
  query = search.value = cat = theme = platform = filterTag = "";
  showCount = 36;
  document.body.classList.remove("open");
  window.scrollTo(0, 0);
  render();
}
function render() {
  closeChoice();
  if (!pages[page] && !byBoard()) page = "all";
  nav();
  const checking = page === "web";
  $("#check-site").hidden = checking;
  $("#site-panel").hidden = !checking;
  if (checking) {
    ordered = [];
    $("#heading").replaceChildren();
    $("#filters").replaceChildren();
    $("#cards").replaceChildren();
    sites ??= mountSites($("#site-panel"), {
      api,
      h,
      icon,
      note,
      ask,
      pop,
      async importScreen(item) {
        await refresh();
        if (page !== "web" || viewer.open || modal.open) return;
        await open(item.id, "ai");
        if (item.duplicate) note("이미 저장된 화면의 AI 분석을 열었습니다.");
      },
    });
    sites.resume();
    return;
  }
  sites?.pause();
  $("#filters").innerHTML =
    page === "report"
      ? ""
      : `<div class="filter">${choose(
          "category",
          "화면 유형",
          ["", ...lib.categories],
          cat,
        )}${choose("platform", "기기", ["", "웹", "모바일"], platform)}${choose(
          "theme",
          "테마",
          ["", "라이트", "다크", "혼합"],
          theme,
        )}${filterTag ? btn("X", "clear-tag", filterTag, "chip") : ""}${
          cat || theme || platform || filterTag || query
            ? ib("RotateCcw", "reset", "필터 초기화")
            : ""
        }</div><div class="sort">${icon("ArrowDownUp")}${choose(
          "sort",
          "정렬",
          ["최신순", "오래된순", "이름순"],
          sort,
        )}</div>`;
  enhanceChoices($("#filters"));
  grid();
}
function grid() {
  const b = byBoard(),
    title = b?.title || pages[page]?.[1];
  let a = lib.items.filter(
    (v) =>
      (page !== "star" || v.favorite) &&
      (page !== "todo" || !v.verified) &&
      (!b || v.boards.includes(b.id)) &&
      (!cat || cat === v.category) &&
      (!theme || theme === v.theme) &&
      (!platform || platform === v.platform) &&
      (!filterTag || v.tags.includes(filterTag)) &&
      (!query ||
        matches.has(v.id) ||
        [v.title, v.category, v.theme, v.platform, ...v.tags].some((x) =>
          normalized(x).includes(query),
        )),
  );
  if (sort === "오래된순") a.reverse();
  if (sort === "이름순") a.sort((v, w) => v.title.localeCompare(w.title, "ko"));
  $("#heading").innerHTML = `<h1>${h(title)}</h1>${
    page !== "report" ? `<span>${a.length}</span>` : ""
  }${b ? ib("Pencil", "edit-board", "보드 편집") : ""}<small>${
    page === "all"
      ? "파일을 끌어 놓거나 ⌘V로 붙여넣기"
      : page === "todo"
        ? "유형과 태그를 확인하면 다음 분석에 반영됩니다."
        : ""
  }</small>`;
  const cards = $("#cards");
  cards.className = page === "report" ? "report" : "grid";
  if (page === "report") {
    report(cards);
    return;
  }
  ordered = a.map((v) => v.id);
  const visible = a.slice(0, showCount);
  // Preserve decoded images and focus on cards that didn't change.
  const kept = new Map(
    [...cards.children].map((el) => [Number(el.dataset.screen), el]),
  );
  const ids = new Set(visible.map((v) => v.id));
  for (const el of [...cards.children])
    if (!ids.has(Number(el.dataset.screen))) el.remove();
  const tmpl = document.createElement("template");
  for (const [index, v] of visible.entries()) {
    let el = kept.get(v.id);
    if (!el || el.dataset.rev !== String(v.revision)) {
      tmpl.innerHTML = card(v);
      const next = tmpl.content.firstElementChild;
      el?.replaceWith(next);
      el = next;
    }
    if (cards.children[index] !== el)
      cards.insertBefore(el, cards.children[index] || null);
  }
  if (a.length > showCount)
    cards.insertAdjacentHTML(
      "beforeend",
      btn("Plus", "more", `더 보기 · ${showCount} / ${a.length}`, "ghost full"),
    );
  if (!a.length)
    cards.innerHTML = `<div class="empty full">${icon(
      page === "star" ? "Heart" : "Images",
    )}<h2>${
      query || cat || theme || platform || filterTag
        ? "일치하는 화면이 없습니다"
        : page === "todo"
          ? "검토할 화면이 없습니다"
          : page === "star"
            ? "하트를 눌러 화면을 모아 보세요"
            : "첫 화면을 추가해 보세요"
    }</h2><p>PNG, JPG, WebP · 파일당 최대 20MB</p>${
      query || cat || theme || platform || filterTag
        ? btn("RotateCcw", "reset", "검색 초기화")
        : btn("Plus", "upload", "화면 추가", "primary")
    }</div>`;
}
let statusTimer,
  activityId = 0;
const activityText = (id) =>
  ({ running: "분석 중", done: "AI 결과" })[lib.analysis?.[id]] || "AI 분석";
function showActivity() {
  clearTimeout(statusTimer);
  for (const b of document.querySelectorAll("[data-ai-screen]")) {
    const id = b.dataset.aiScreen;
    const state = lib.analysis?.[id] || "";
    if (b.dataset.state === state) continue;
    b.dataset.state = state;
    b.lastChild.textContent = activityText(id);
  }
  if (Object.values(lib.analysis || {}).includes("running"))
    statusTimer = setTimeout(checkActivity, 2500);
}
async function checkActivity() {
  if (!lib) return;
  const request = ++activityId;
  if (!document.hidden && !(viewer.open && showing === "ai")) {
    try {
      const rows = await api("/api/ai/activity");
      if (request !== activityId) return;
      lib.analysis = rows;
      if (
        page === "report" &&
        $("#vl-report") &&
        !Object.values(rows).includes("running")
      )
        aiReport($("#vl-report"), api, screen);
    } catch {
      /* A temporary disconnect leaves the last known status in place. */
    }
  }
  if (request === activityId) showActivity();
}
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) checkActivity();
});
function card(v) {
  const bg =
    v.theme === "다크"
      ? "#e6e8f1"
      : ["#edf0fa", "#f2eeea", "#e5efed", "#eeecf7"][v.id % 4];
  return `<article data-screen="${v.id}" data-rev="${
    v.revision
  }"><button class="preview" data-do="view:${v.id}" aria-label="${h(
    v.title,
  )} 화면 분석" style="--bg:${bg}"><img loading="lazy" src="${thumb(
    v.id,
  )}" alt=""><span class="open-hint">${icon("Expand")}</span></button>
 <div class="caption"><button class="link" data-do="view:${v.id}">${h(
   v.title,
 )}</button>${
   v.verified ? icon("BadgeCheck") : ""
 }<button type="button" class="ai-shortcut" data-do="ai-view:${
   v.id
 }" data-ai-screen="${v.id}" data-state="${
   lib.analysis?.[v.id] || ""
 }" aria-label="${h(v.title)} AI 분석">${icon("ScanEye")}${activityText(
   v.id,
 )}</button>${ib(
   "Heart",
   "favorite:" + v.id,
   v.favorite ? "즐겨찾기 해제" : "즐겨찾기에 추가",
   v.favorite ? "heart" : "",
 )}</div>
 <div class="meta">${icon(v.platform === "웹" ? "Monitor" : "Smartphone")} ${
   v.category
 }<em></em>${v.tags
   .filter((x) => ![v.category, v.theme, "가로형", "세로형"].includes(x))
   .slice(0, 2)
   .map((t) => `<button data-tag="${h(t)}">${h(t)}</button>`)
   .join("")}<span>${v.width} × ${v.height}</span></div></article>`;
}
function report(el) {
  const unique = new Map();
  for (const f of lib.feedback)
    if (!unique.has(f.screen)) unique.set(f.screen, f);
  const a = [...unique.values()],
    cnt = a.length,
    ok = a.filter((x) => x.predicted === x.actual).length;
  const pairs = a.map((x) => [JSON.parse(x.old_tags), JSON.parse(x.new_tags)]);
  const tp = pairs.reduce(
    (n, [p, t]) => n + p.filter((x) => t.includes(x)).length,
    0,
  );
  const ratio = (a, b) => (b ? Math.round((1000 * a) / b) / 10 + "%" : "—");
  const metric = (k, x) =>
    `<div><small>${k}</small><strong>${x}</strong></div>`;
  el.innerHTML = `<div class="stats">${metric(
    "검토한 화면",
    cnt + " / " + lib.items.length,
  )}${metric("유형 일치율", ratio(ok, cnt))}${metric(
    "태그 정밀도",
    ratio(
      tp,
      pairs.reduce((n, [p]) => n + p.length, 0),
    ),
  )}${metric(
    "태그 재현율",
    ratio(
      tp,
      pairs.reduce((n, [, t]) => n + t.length, 0),
    ),
  )}</div>
 <p>직접 확인한 화면별 마지막 피드백을 기준으로 계산합니다. 태그 정밀도는 자동 태그 중 맞은 비율, 재현율은 확정한 태그 중 자동으로 찾은 비율입니다. 같은 라이브러리에서 얻은 결과로, 독립된 평가 점수와는 차이가 있습니다.</p>
 <div id="vl-report"></div>
 <h2>유형별 분포</h2>${lib.categories
   .map((c) => {
     const l = lib.items.filter((v) => v.category === c);
     return l.length
       ? `<div class="bar"><span>${c}</span><div><i style="width:${
           (100 * l.length) / lib.items.length
         }%"></i></div>${l.length}</div>`
       : "";
   })
   .join("")}
 <h2>최근 검토 내역</h2>${
   a
     .slice(0, 50)
     .map(
       (x) =>
         `<button class="audit" data-do="view:${x.screen}"><img src="${thumb(
           x.screen,
         )}" alt=""><strong>${h(screen(x.screen)?.title)}</strong><span>${h(
           x.predicted,
         )} → ${h(x.actual)}</span><small>${
           x.old_tags === x.new_tags ? "태그 유지" : "태그 수정"
         }</small>${icon("ChevronRight")}</button>`,
     )
     .join("") ||
   `<p>아직 검토 내역이 없습니다. 화면을 열고 ‘검토 완료’를 눌러 분류를 확인하세요.</p>${btn(
     "ScanLine",
     "todo",
     "검토하러 가기",
     "primary",
   )}`
 }`;
  aiReport($("#vl-report", el), api, screen);
}
async function refresh() {
  const stamp = ++refreshId;
  const next = await api("/api/library");
  if (stamp !== refreshId) return;
  lib = next;
  ++activityId;
  showActivity();
  byId = new Map(lib.items.map((v) => [v.id, v]));
  if (query && query === normalized(search.value)) return runSearch(query);
  render();
}
$("#filters").onchange = (e) => {
  requestId++;
  const s = e.target;
  if (s.id === "category") cat = s.value;
  if (s.id === "theme") theme = s.value;
  if (s.id === "platform") platform = s.value;
  if (s.id === "sort") sort = s.value;
  showCount = 36;
  render();
  $("#" + s.id + "-button")?.focus({ preventScroll: true });
};
async function runSearch(value) {
  const seq = ++searchId;
  searchRequest?.abort();
  const controller = (searchRequest = new AbortController());
  try {
    const ids = value
      ? await api(
          "/api/search?q=" + encodeURIComponent(value),
          undefined,
          controller.signal,
        )
      : [];
    if (seq !== searchId || value !== normalized(search.value)) return;
    query = value;
    matches = new Set(ids);
    render();
  } catch (e) {
    if (e.name !== "AbortError" && seq === searchId) showErr(e);
  }
}
search.oninput = (event) => {
  if (event.isComposing) return;
  ++requestId;
  const value = normalized(search.value);
  if (page === "report" || page === "web") {
    const raw = search.value;
    changePage("all");
    search.value = raw;
  }
  clearTimeout(searchTimer);
  searchRequest?.abort();
  showCount = 36;
  searchTimer = setTimeout(() => runSearch(value), value ? 130 : 0);
};
search.addEventListener("compositionend", () =>
  search.oninput({ isComposing: false }),
);

function pop(html, kind = "") {
  tidy();
  modal.className = kind;
  modal.innerHTML = html;
  enhanceChoices(modal);
  if (!modal.open) modal.showModal();
}
function bar(t) {
  return `<div class="row"><h2>${h(t)}</h2>${ib("X", "cancel", "닫기")}</div>`;
}
function ask(title, help, cb, ok = "삭제", resume = null) {
  pop(
    `${bar(title)}<p>${h(help)}</p><footer>${btn(
      "",
      "cancel",
      "취소",
    )}<button id="confirm" class="primary">${ok}</button></footer>`,
  );
  if (resume) {
    // A destructive confirmation temporarily replaces the editor. Reuse the
    // actual form on Escape, cancel or X so its unsaved values survive.
    const events = new AbortController();
    const restore = (e) => {
      e.preventDefault();
      e.stopPropagation();
      events.abort();
      tidy();
      modal.replaceChildren(resume);
      $("input", resume)?.focus();
    };
    modal.addEventListener("cancel", restore, { signal: events.signal });
    modal.addEventListener("close", () => events.abort(), {
      signal: events.signal,
    });
    for (const btn of modal.querySelectorAll('[data-do="cancel"]'))
      btn.addEventListener("click", restore, { signal: events.signal });
  }
  $("#confirm").onclick = async () => {
    modal.close();
    try {
      await cb();
    } catch (e) {
      showErr(e);
    }
  };
}
function boardForm(b, editor = null) {
  pop(
    `<form id="boardForm">${bar(b ? "보드 편집" : "새 보드")}${field(
      "이름",
      `<input name="title" value="${h(
        b?.title,
      )}" maxlength="96" required autofocus placeholder="예를 들어 결제 화면">`,
    )}<div class="tones">${lib.colors
      .map(
        (c, i) =>
          `<label style="--tone:${c}"><input type="radio" value="${c}" aria-label="색상 ${
            i + 1
          }" name="color" ${
            c === (b?.color || lib.colors[0]) ? "checked" : ""
          }>${icon("Check")}</label>`,
      )
      .join("")}</div><footer>${
      b ? btn("Trash2", "delete-board", "보드 삭제", "danger") : ""
    }<button class="primary">저장</button></footer></form>`,
  );
  const boardEditor = $("#boardForm");
  if (b)
    $("[data-do=delete-board]", boardEditor).onclick = (event) => {
      event.stopPropagation();
      const target = b;
      ask(
        "‘" + target.title + "’ 보드를 삭제할까요?",
        "이 보드에 포함된 화면은 라이브러리에 남습니다.",
        async () => {
          try {
            await api("/api/boards/" + target.id + "/delete", {
              revision: target.revision,
            });
          } finally {
            await refresh();
          }
        },
        "삭제",
        boardEditor,
      );
    };
  boardEditor.onsubmit = async (e) => {
    e.preventDefault();
    const form = e.target,
      submit = $(".primary", form);
    if (submit.disabled) return;
    const body = {
      ...Object.fromEntries(new FormData(form)),
      revision: b?.revision,
    };
    const fields = form.querySelectorAll("input, [data-do=delete-board]");
    for (const el of fields) el.disabled = true;
    submit.disabled = true;
    try {
      const { id } = await api("/api/boards" + (b ? "/" + b.id : ""), body);
      const stillHere = form.isConnected && modal.open;
      if (stillHere) modal.close();
      const stamp = requestId;
      await refresh();
      if (stillHere && editor?.isConnected && viewer.open) {
        const picked = new Set(
          new FormData(editor).getAll("boards").map(Number),
        );
        picked.add(id);
        $(".boardlist", editor).innerHTML = boardChecks([...picked]);
        dirty = true;
        note("보드를 만들었습니다. 변경사항을 저장하면 화면이 담깁니다.");
      } else if (
        stillHere &&
        stamp === requestId &&
        !modal.open &&
        !viewer.open
      )
        changePage("b" + id);
    } catch (e) {
      if (b && (e.status === 409 || e.status === 404)) {
        await refresh().catch(showErr);
        if (!form.isConnected || !modal.open) return;
        const latest = lib.boards.find((item) => item.id === b.id);
        if (!latest) {
          form.dataset.deleted = "true";
          return note(
            "다른 창에서 삭제한 보드입니다. 이름을 복사해 새 보드로 저장하세요.",
            true,
          );
        }
        if (latest.revision !== b.revision) {
          const name = form.elements.namedItem("title");
          const colors = form.elements.namedItem("color");
          if (name.value === b.title) name.value = latest.title;
          if (colors.value === b.color) colors.value = latest.color;
          b = latest;
          const info =
            $("#board-conflict", form) || document.createElement("p");
          info.id = "board-conflict";
          info.setAttribute("role", "alert");
          info.textContent =
            "다른 창에서 보드를 변경했습니다. 현재 이름은 ‘" +
            latest.title +
            "’입니다. 이름과 색상을 확인한 뒤 적용하세요.";
          $("footer", form).before(info);
          submit.textContent = "변경사항 적용";
          return;
        }
      }
      showErr(e);
    } finally {
      for (const el of fields) el.disabled = false;
      submit.disabled = form.dataset.deleted === "true";
      if (submit.disabled) $("[data-do=delete-board]", form).disabled = true;
    }
  };
}
function boardChecks(selected) {
  return (
    lib.boards
      .map(
        (b) =>
          `<label><input name="boards" type="checkbox" value="${b.id}" ${
            selected.includes(b.id) ? "checked" : ""
          }>${h(b.title)}</label>`,
      )
      .join("") || "<p>새 보드를 만들어 화면을 모아 보세요.</p>"
  );
}
let dirty = false,
  mode = "fit",
  overlay = false;
function guard(f) {
  if (active && writes.has(active.id)) return note("변경을 저장하고 있습니다.");
  if (dirty)
    ask(
      "수정한 내용을 닫을까요?",
      "저장하지 않은 변경사항이 사라집니다.",
      () => {
        dirty = false;
        return f();
      },
      "저장하지 않고 닫기",
    );
  else return f();
}
function initialTab() {
  return new URLSearchParams(location.search).get("tab") === "ai"
    ? "ai"
    : "analysis";
}
function updateHistory(v, replace = false) {
  const url = "/?screen=" + v.id + (showing === "ai" ? "&tab=ai" : "");
  if (
    !replace &&
    !viewer.open &&
    !new URLSearchParams(location.search).get("screen")
  )
    history.pushState({ fromLibrary: true }, "", url);
  else history.replaceState(history.state, "", url);
}
function closeViewer() {
  if (history.state?.fromLibrary) history.back();
  else {
    history.replaceState(null, "", "/");
    viewer.close();
  }
}
function neighbors(v) {
  const i = ordered.indexOf(v.id);
  if (i < 0 || page === "report" || ordered.length < 2) return "";
  return `<span class="neighbors">${
    i ? ib("ChevronLeft", "previous", "이전 화면 (←)") : "<span></span>"
  }<small>${i + 1} / ${ordered.length}</small>${
    i + 1 < ordered.length
      ? ib("ChevronRight", "next", "다음 화면 (→)")
      : "<span></span>"
  }</span>`;
}
function step(delta) {
  const idx = ordered.indexOf(active?.id);
  if (idx === -1 || page === "report") return;
  const id = ordered[idx + delta];
  if (id != null)
    return guard(() => open(id, showing === "ai" ? "ai" : "analysis"));
}
async function open(id, tab = "analysis", loaded) {
  const stamp = ++requestId;
  let v;
  try {
    v = loaded ?? (await api(data(id)));
  } catch (e) {
    if (stamp !== requestId) return;
    if (e.status === 404) await refresh();
    throw e;
  }
  if (stamp !== requestId) return;
  if (modal.open || dirty) return;
  tidy();
  if (!viewer.open) choiceOrigin = document.activeElement;
  active = v;
  showing = tab;
  updateHistory(v);
  dirty = false;
  mode = v.height > v.width * 2.6 ? "width" : "fit";
  overlay = false;
  viewer.innerHTML = `<div class="titlebar">${ib(
    "ArrowLeft",
    "close",
    "목록으로 돌아가기",
  )}<strong>${h(v.title)}</strong><small>${v.width} × ${v.height} · ${
    v.theme
  } ${v.source === "sample" ? "· 예시 화면" : ""}</small>${ib(
    "Heart",
    "favorite:" + id,
    "즐겨찾기",
    v.favorite ? "heart" : "",
  )}<a class="icon" title="이미지 저장" aria-label="이미지 저장" href="/media/${id}/image" download="screen-${id}.png">${icon(
    "Download",
  )}</a>${ib("Trash2", "delete", "화면 삭제")}</div>
 <div class="split"><div class="stage"><div class="tools">${
   btn("ScanText", "boxes", "문자 영역") +
   btn("Expand", "zoom", "원본 크기") +
   btn("LayoutTemplate", "proposal", "시안 보기", "propose") +
   `<a class="visual-link" href="/visual.html?screen=${id}">${icon("Columns2")}내 구현과 비교</a>`
 }</div>
 <div id="canvas"><div class="canvasinner"><div id="art"><img alt="${h(
   v.title,
 )}" src="/media/${id}/image"><div id="boxes" hidden>${(v.report.regions || [])
   .map(
     (b) =>
       `<i title="${h(b.text)}" style="left:${b.x * 100}%;top:${
         b.y * 100
       }%;width:${b.w * 100}%;height:${b.h * 100}%"></i>`,
   )
   .join("")}</div></div></div></div>
 <div class="related"><strong>유사 화면</strong><small>유사도순 · 눌러서 비교</small><div>${
   v.similar
     .slice(0, 6)
     .map(
       (x) =>
         `<button data-do="compare:${x.id}" title="${h(
           screen(x.id)?.title,
         )}"><img src="${thumb(x.id)}" alt="${h(
           screen(x.id)?.title,
         )}"><span>${Math.round(x.score * 100)}%</span></button>`,
     )
     .join("") || "<p>다른 화면을 올리면 여기에 표시됩니다.</p>"
 }</div></div></div>
 <div class="right"><div id="tabs"></div><div id="panel"></div></div></div>`;
  $(".related>small", viewer).insertAdjacentHTML("afterend", neighbors(v));
  if (mode === "width") {
    $("#canvas").classList.add("width-fit");
    $("[data-do=zoom]", viewer).lastChild.textContent = "전체 보기";
  }
  if (v.width > v.height) $(".stage").classList.add("landscape");
  if (!viewer.open) viewer.showModal();
  viewer.scrollTop = 0;
  panel();
}
function panel() {
  const v = active,
    r = v.report;
  $("#tabs").innerHTML = Object.entries({
    analysis: "빠른 분석",
    ai: "AI 분석",
    edit: "분류 · 보드",
    text: "인식 텍스트",
  })
    .map(([id, t]) => btn("", "tab:" + id, t, showing === id ? "on" : ""))
    .join("");
  const el = $("#panel");
  el.scrollTop = 0;
  $(".vl-pin", viewer)?.remove();
  clearRegions();
  $("[data-do=proposal]", viewer).lastChild.textContent =
    showing === "ai" ? "기본 시안" : "시안 보기";
  if (showing === "ai") {
    mountAI(el, v, {
      api,
      note,
      h,
      icon,
      pop,
      categories: lib.categories,
      preview: (job) => proposal(job),
      onState: (state) => {
        if (v !== active) return;
        ++activityId;
        lib.analysis ||= {};
        if (state) lib.analysis[v.id] = state;
        else delete lib.analysis[v.id];
        showActivity();
      },
    });
    return;
  }
  if (showing === "analysis") {
    el.innerHTML = `<div class="row"><h2>${h(v.category)}</h2>${btn(
      v.verified ? "BadgeCheck" : "Pencil",
      "tab:edit",
      v.verified ? "검토됨 · 편집" : "분류 수정",
      "sub",
    )}</div><div class="tags">${v.tags
      .map((t) => `<span>${h(t)}</span>`)
      .join("")}</div>
 <details><summary>${h(v.engine)} · 판단 근거</summary>${(r.evidence || [])
   .map((t) => `<p>${h(t)}</p>`)
   .join("")}${
   v.verified ? `<p>검토 전 분석 결과 · ${h(r.category)}</p>` : ""
 }</details>
 ${
   lib.cascadeReady
     ? `<div class="row"><h3>대표 유형</h3>${btn(
         "ScanEye",
         "classify",
         "Qwen으로 확인",
         "sub",
       )}</div>
       ${reviewOption("calibrated", "유형별 오답 기록으로 높은 점수도 재검토")}
       ${reviewOption("evidence", "근거 비교 · 4B와 8B의 판단 근거 확인")}
       ${reviewOption("fused", "통합 판정 · 4B가 유형과 단서를 한 번에 확인")}
       ${reviewOption("banner", "배너 판정 · 화면 형태와 기기 내 OCR 활용")}
       ${reviewOption("search", "검색창 판정 · 열린 검색창과 일반 입력란 구분")}
       ${reviewOption("surface", "검색창·작업 분리 · 검색어 입력과 결과 탐색 구분")}
       ${reviewOption("pixel", "아이콘·입력 영역 탐지 · 돋보기와 입력란 윤곽 확인")}
       ${reviewOption("detector", "학습형 영역 탐지 · 검색창과 배너의 위치 확인")}
       ${reviewOption("spatial", "영역 관계·선택 확대 · 입력란과 결과 위치 비교")}
       ${reviewOption("refined", "영역 보정·판정 조정 · 경계와 최종 유형 확인")}
       ${reviewOption("semantic", "UI 의미·추가 확인 · 요소의 역할과 재추론 결과 확인")}
       ${reviewOption("utility", "오류 예측·비용 고려 · 4B 오답 가능성과 재검토 시간 반영")}
       ${reviewOption("focus", "창 내부·변경 근거 · 창 안의 작업과 추가 질문 비용 확인")}
       ${reviewOption("results", "검색 결과 구분·목록 교정 · 추천 검색어와 실제 결과 구분")}
       ${reviewOption("stable", "검색·배너 경합과 유형 보호 · OCR 재시도 결과 확인")}
       ${reviewOption("veto", "후보별 제외·검색 결과 구분 · 제외 점수와 실제 제외 여부 확인")}
       ${reviewOption("contest", "다중 후보·입력란 변화 · 네 가지 상태 후보와 입력란 내부 변화 비교")}
       ${reviewOption("locality", "검색 영역·화면 변화 · 영역 안팎의 변화를 따로 확인")}
       ${reviewOption("motion", "변화 기반 판정 유지 · 조작 전후 상태를 비교해 변경 여부 확인")}
       ${reviewOption("transition", "판정 유지·화면 변화 · 상태 후보 비교와 검색창 열림 확인")}
       <div id="before-frame" hidden></div>
       ${reviewOption("joint", "상태 재판정·근거 통합 · 검색창과 배너를 구분하고 화면 유형 후보 비교")}
       ${reviewOption("structure", "모달 경계·반복 구조 · 창 윤곽과 반복 항목으로 재검토하고 최종 유형 확인")}
       ${reviewOption("purpose", "활성 점수·모달 작업 · 놓친 창 재검토와 설정 작업 확인")}
       ${reviewOption("layers", "활성 상태·배너 탐지 · 열린 검색창과 일반 입력란 구분")}
       ${reviewOption("origin", "요소 소속·첫 답 보호 · 검색 결과의 위치와 4B 답을 바꿀 위험 확인")}
       <div id="cache-option" hidden><label class="consensus-check"><input id="refresh-semantic" type="checkbox"> 저장한 결과를 건너뛰고 새로 분석</label></div>
       ${lib.consensusReady ? reviewOption("consensus", "화면 분류기와 SigLIP의 판단도 반영") : ""}
       <div id="routing-result" role="status"></div>`
     : ""
 }
 ${
   lib.multiReady
     ? `<div class="row"><h3>유형 추정</h3>${btn(
         "Layers",
         "multi-label",
         "다중 유형 분석",
         "sub",
       )}</div><div id="multi-result" role="status"></div>
 <small>저장한 분류와 태그는 바뀌지 않습니다.</small>`
     : ""
 }
 <div class="row"><h3>주요 색상</h3>${btn(
   "Copy",
   "tokens",
   "CSS 복사",
   "sub",
 )}</div><div class="colors">${v.colors
   .map(
     (c) =>
       `<button style="--tone:${c}" data-do="color:${c}" title="${c} 복사">${h(
         c,
       )}</button>`,
   )
   .join("")}</div>
 <div class="row"><h3>개선 제안</h3>${btn(
   "Clipboard",
   "brief",
   "개발 요청서",
   "sub",
 )}</div>${r.suggestions
   .map(
     (s, i) =>
       `<div class="idea"><b>${i + 1}</b><div><strong>${h(
         s.title,
       )}</strong><p>${h(s.detail)}</p></div></div>`,
   )
   .join("")}${v.notes ? `<h3>메모</h3><p class="wrap">${h(v.notes)}</p>` : ""}
 <footer>${
   btn("RefreshCw", "rerun", "다시 분석") +
   btn(
     v.verified ? "Pencil" : "Check",
     v.verified ? "tab:edit" : "verify",
     v.verified
       ? "분류 편집"
       : page === "todo" && ordered.length > 1
         ? "검토 후 다음"
         : "검토 완료",
     "primary",
   )
 }</footer>`;
    if (lib.cascadeReady) showClassification();
    const rerun = $("[data-do=rerun]", el);
    if (analyzing.has(v.id)) {
      rerun.disabled = true;
      rerun.textContent = "분석 중…";
    }
  } else if (showing === "edit") {
    el.innerHTML = `<form id="editForm">${field(
      "화면 이름",
      `<input name="title" required maxlength="96" value="${h(v.title)}">`,
    )}${field(
      "화면 유형",
      choose("kind", "화면 유형", lib.categories, v.category),
    )}${field(
      "태그 · 쉼표로 구분",
      `<textarea name="tags" rows="3">${h(v.tags.join(", "))}</textarea>`,
    )}<div class="row"><h3>내 보드</h3>${btn(
      "Plus",
      "add-board",
      "새 보드",
      "sub",
    )}</div><div class="boardlist">${boardChecks(v.boards)}</div>${field(
      "메모",
      `<textarea rows="3" name="notes" maxlength="3000" placeholder="참고할 부분이나 변경할 내용">${h(
        v.notes,
      )}</textarea>`,
    )}<p>유형이나 태그를 수정하면 검토한 화면으로 저장합니다.</p><footer><button class="primary">변경사항 저장</button></footer></form>`;
    enhanceChoices(el);
    $("#editForm").oninput = () => {
      dirty = true;
      ++requestId;
    };
    $("#editForm").onsubmit = async (e) => {
      e.preventDefault();
      const f = new FormData(e.target);
      try {
        await save({
          title: f.get("title"),
          category: $("#kind").value,
          notes: f.get("notes"),
          tags: f
            .get("tags")
            .split(/[,，\n]/)
            .map((t) => t.trim())
            .filter(Boolean),
          boards: f.getAll("boards").map(Number),
        });
      } catch (e) {
        showErr(e);
      }
    };
  } else
    el.innerHTML = `<div class="row"><h3>문자 영역 ${
      r.regions?.length || 0
    }개</h3>${
      r.text ? btn("Copy", "copy-text", "복사", "sub") : ""
    }</div><p class="wrap">${h(r.text || "텍스트를 인식하지 못했습니다.")}</p>`;
}
// Keep one read-only suggestion across tab changes. Do not attach a late
// response to another screen, a changed revision or the user's saved label.
let classification, reviewMode = "";
function reviewOption(mode, label) {
  return `<label class="consensus-check"><input id="use-${mode}" data-review="${mode}" type="checkbox" ${reviewMode === mode ? "checked" : ""}> ${h(label)}</label>`;
}
function selectedMode() {
  return $("input[data-review]:checked", viewer)?.dataset.review || "";
}
// The prior screen belongs to one exact current screen. Never silently compare
// an unrelated item after the user navigates to another screen in the viewer.
let comparisonPair;
function previousScreen(mode) {
  return checksTransition(mode) && active?.id === comparisonPair?.id
    && active?.revision === comparisonPair?.revision ? comparisonPair.before : "";
}
function previousChooser(mode, busy) {
  const box = $("#before-frame", viewer);
  box.hidden = !checksTransition(mode);
  if (box.hidden) return;
  let select = $("#before-screen", box);
  if (!select) {
    const options = lib.items.filter((v) =>
      v.id !== active.id && v.width === active.width && v.height === active.height);
    const caption = options.length
      ? "같은 장면에서 조작하기 직전의 화면을 선택하세요."
      : "같은 크기로 찍은 다른 화면이 없습니다. 현재 화면만 분석합니다.";
    const selected = previousScreen(mode);
    box.innerHTML = `<label><b>조작 전 화면 (선택)</b>
        <select id="before-screen" aria-label="조작 전 화면">
          <option value="">이전 화면 없이 분석</option>
          ${options.map((v) => `<option value="${h(v.id)}" ${String(v.id) === selected ? "selected" : ""}>${h(v.title)} · #${h(v.id)}</option>`).join("")}
        </select></label>
        <img hidden alt="선택한 조작 전 화면">
        <small>${caption}</small>`;
    select = $("#before-screen", box);
    if (!select.value) comparisonPair = undefined;
    select.onchange = () => {
      comparisonPair = { id: active.id, revision: active.revision, before: select.value };
      $("#refresh-semantic", viewer).checked = false;
      showClassification();
    };
    enhanceChoices(box);
  }
  const image = $("img", box);
  image.hidden = !select.value;
  if (select.value && image.getAttribute("src") !== thumb(select.value)) image.src = thumb(select.value);
  select.disabled = busy || select.options.length < 2;
  syncChoice(select);
}
function clearRegions() {
  viewer.querySelectorAll("#art .learned-box").forEach((el) => el.remove());
}
function markBox(position, name, label, style, controls, hidden = false) {
  if (!validBox(position)) return;
  const box = document.createElement("div");
  box.id = "learned-" + name;
  box.className = "learned-box " + style;
  box.hidden = hidden;
  box.setAttribute("aria-hidden", "true");
  const [left, top, width, height] = position.map((v) => v * 100 + "%");
  Object.assign(box.style, { left, top, width, height });
  $("#art", viewer).append(box);
  const toggle = document.createElement("button");
  toggle.type = "button";
  toggle.className = "sub";
  toggle.setAttribute("aria-controls", box.id);
  const render = () => { toggle.textContent = label + (box.hidden ? " 표시" : " 숨기기"); };
  render();
  toggle.onclick = () => {
    box.hidden = !box.hidden;
    render();
  };
  controls.append(toggle);
}
function markRegions(r, result) {
  const controls = document.createElement("div");
  controls.className = "learned-controls";
  markBox(r.input_box, "input", "비교한 입력란", "used", controls);
  markBox(r.vicinity_box, "vicinity", "검색 영역", "field", controls);
  if (validBox(r.panel_box))
    markBox(r.panel_box, "panel", "모달 경계 후보", "ignored", controls);
  if (validBox(r.strip_box))
    markBox(r.strip_box, "strip", r.strip_selected ? "배너" : "배너 후보", r.strip_selected ? "used" : "ignored", controls, !r.strip_selected);
  if (regionLabel(r)) {
    const adjusted = r.box_adjusted && validBox(r.pre_box);
    markBox(r.region_box, "region", adjusted ? "보정 후" : "탐지 영역", r.region_used ? "used" : "ignored", controls);
    if (adjusted) markBox(r.pre_box, "pre", "보정 전", "pre", controls, true);
  }
  if (r.focus_reason) {
    markBox(r.field_box, "field", "입력란", "field", controls, validBox(r.input_box));
    markBox(r.result_box, "result", "결과", "result", controls);
    if (r.review_view === "interior")
      markBox(r.interior_box, "focus", "창 내부", "focus", controls, true);
    else if (r.focus_reason === "detail")
      markBox(r.modal_box, "focus", "확대 범위", "focus", controls, true);
  }
  if (controls.childElementCount) result.prepend(controls);
}
function showClassification() {
  const result = $("#routing-result", viewer);
  const button = $("[data-do=classify]", viewer);
  if (!result || !button || !active) return;
  clearRegions();
  const job = classification;
  const options = viewer.querySelectorAll("input[data-review]");
  const mode = selectedMode();
  previousChooser(mode, !!job?.pending);
  const refresh = $("#refresh-semantic", viewer);
  $("#cache-option", viewer).hidden = !checksSemantic(mode);
  if (!checksSemantic(mode)) refresh.checked = false;
  refresh.disabled = !!job?.pending;
  const calibrated = mode === "calibrated" || mode === "evidence";
  const fused = integratedReview(mode);
  for (const option of options) {
    option.disabled = !!job?.pending;
    option.onchange = () => {
      refresh.checked = false;
      reviewMode = option.checked ? option.dataset.review : "";
      for (const other of options) if (other !== option) other.checked = false;
      showClassification();
    };
  }
  const same =
    job?.id === active.id &&
    job.revision === active.revision &&
    job.mode === mode && job.before === previousScreen(mode);
  button.disabled = !!job?.pending;
  if (button.disabled) {
    result.textContent = same
      ? "로컬 모델이 유형을 확인하고 있습니다."
      : "다른 화면을 분석하고 있습니다.";
    return;
  }
  button.innerHTML = icon("ScanEye") + (same ? "다시 확인" : "Qwen으로 확인");
  if (!same) {
    const hints = {
      surface: "검색창이 열렸는지 먼저 살피고, 창 안의 항목이 검색어인지 탐색할 결과인지 구분합니다. 실제 입력 포커스는 확인할 수 없습니다.",
      pixel: "글자를 읽을 수 없어도 돋보기나 입력란 윤곽에 닫기 표시, 배경 가림 등 단서가 함께 보이면 열린 검색창으로 판단합니다.",
      detector: "학습한 모델이 찾은 검색창과 배너 후보를 원본에 표시합니다. 실선은 판정에 쓴 영역, 점선은 쓰지 않은 후보입니다.",
      results: "검색창에 보이는 실제 결과, 추천 검색어, 결과 없음, 빈 검색창을 구분합니다. 4B가 목록 여부를 잘못 판단했을 가능성과 교정 전후 유형을 표시합니다.",
      stable: "검색창과 배너가 겹칠 때 두 후보를 비교하고 기존 대표 유형의 보호 여부와 화면별 OCR 시도 횟수를 표시합니다.",
      veto: "조작 전 화면이 있으면 검색 결과 목록 점수와 네 가지 상태 후보를 각각 제외할 근거를 확인합니다.",
      contest: "조작 전 화면을 선택하면 입력란 안의 변화량과 검색창·다른 창·일반 배너·본문의 점수를 비교합니다.",
      locality: "조작 전 화면을 선택하면 검색 영역 안팎의 변화와 전체·영역·결합 점수를 비교합니다.",
      motion: "검색창과 배너의 변화를 구분해 기존 판정을 유지할지 확인합니다. 조작 전 화면을 선택하면 각 변화 유형의 점수도 표시합니다.",
      transition: "상태 후보가 다를 때 직전 판정을 유지할지 결정합니다. 조작 전 화면을 선택하면 같은 위치에 검색창이 새로 나타났는지도 확인합니다.",
      joint: "검색창이 실제로 열렸는지, 배너가 별도로 보이는지 다시 확인합니다. 창 안의 작업과 본문을 구분해 두 모델이 제시한 유형을 비교합니다.",
      structure: "열린 창의 경계나 반복되는 카드가 보이면 8B에 재검토를 요청할 수 있습니다. 화면 구조와 8B의 단서를 종합해 최종 유형을 정합니다.",
      purpose: "4B 분석 직후 검색창과 다른 창의 활성 점수를 구해 재검토할 화면을 추가합니다. 창 내부의 선택지가 설정 작업인지도 확인합니다.",
      layers: "검색창이나 설정 창이 열렸는지 판단합니다. 배너 후보 위치와 채택 여부를 확인할 수 있습니다.",
      origin: "목록이 검색창 안에 속하는지 확인하고 4B의 답을 바꿀 위험을 추정합니다. 이전 사례에서 얻은 효과와 시간을 고려해 8B에 추가로 질문합니다.",
      focus: "창 경계가 뚜렷하면 8B가 내부만 살핍니다. 판정 변경 근거와 추가 질문의 예상 효과를 확인하고 같은 설정의 결과는 다시 사용합니다.",
      utility: "4B가 틀렸을 가능성과 재검토에 걸릴 시간을 함께 고려합니다. 같은 입력과 설정으로 분석한 결과가 있으면 다시 사용합니다.",
      semantic: "영역 안의 요소가 어떤 역할을 하는지 살펴봅니다. 판정 후보가 부족하면 8B가 한 번 더 확인합니다. 같은 입력과 설정으로 분석한 결과가 있으면 다시 사용합니다.",
      refined: "화면에서 찾은 영역 경계를 보정합니다. 여러 후보가 다른 유형을 가리키면 조정 전 판정과 최종 선택을 함께 보여 줍니다.",
      spatial: "입력란과 결과 목록의 위치를 살핍니다. 8B가 다시 볼 때는 원본을 축소해서 보내고 필요할 때만 확대 영역을 추가합니다.",
      search: "추천 목록이나 닫기 버튼 등 화면에 보이는 단서로 검색창이 열렸는지 판단합니다. 실제 입력 포커스는 확인할 수 없습니다.",
      banner: "이 기기에서 글자를 읽고 화면의 형태와 함께 살펴 배너와 모달을 구분합니다. 필요한 화면만 8B에 보냅니다.",
      fused: "본문·배너·모달을 구분하고 필요한 화면만 8B가 다시 봅니다. 재검토한 화면에서는 입력 방식과 판단 근거를 볼 수 있습니다.",
      evidence: "유형별 점수와 모달 단서로 재검토 대상을 고릅니다. 두 모델의 판단과 최종 선택의 근거를 확인할 수 있습니다.",
      calibrated: "점수가 높아도 같은 유형에서 오답이 잦았던 구간은 8B가 다시 봅니다.",
    };
    const hint = hints[mode] || "4B의 판단이 불확실할 때만 8B로 다시 봅니다.";
    result.innerHTML = `<small>${hint} 저장한 분류는 그대로 유지됩니다.</small>`;
    return;
  }
  const r = job.response;
  if (job.error || r?.error) {
    result.innerHTML = `<p class="danger">${h(job.error || r.error)}</p>`;
    return;
  }
  let outcome;
  if (mode === "evidence" || fused) {
    outcome = reviewEvidence(r, h, mode) + (r.reviewed ? "" : "<p>8B 재검토 생략</p>");
  } else {
    const steps = r.review_error
      ? "8B 응답 오류로 4B 판정 유지"
      : r.reviewed
        ? `4B ${r.first || "판단 보류"} → 8B ${r.predicted}`
        : "4B 판정 확정 · 8B 생략";
    outcome = `<p><strong>${h(r.predicted)}</strong> · ${h(steps)}</p>`;
  }
  const threshold = r.effective_threshold ?? r.threshold;
  const asPercent = (value) => {
    if (!Number.isFinite(value)) return "확인 불가";
    if (calibrated || fused) {
      const precise = Number((value * 100).toFixed(6));
      return precise === 100 && value < 1 ? "99.999999% 초과" : precise + "%";
    }
    const shown = Number((value * 100).toFixed(3));
    return shown === 100 && value < 1 ? "99.999% 초과" : shown + "%";
  };
  const thresholdText = asPercent(threshold);
  const scoreText =
    r.confidence != null &&
    r.confidence < threshold &&
    asPercent(r.confidence) === thresholdText
      ? thresholdText + " 미만"
      : asPercent(r.confidence);
  let signals = "";
  if (checksSpatial(mode)) {
    signals = "<p>검색창이나 배너 후보를 채택해도 원본만 축소해 보낼 수 있습니다. 확대 재검토를 선택한 경우 ‘확대 범위 표시’로 실제로 확대한 위치를 확인할 수 있습니다. 입력란과 결과 위치가 표시되면 각 영역을 따로 숨길 수 있습니다.</p>";
    if (checksRefined(mode))
      signals += "<p>후보 점수는 판정 조정 모델의 선택 기준입니다. 정답 확률과는 다릅니다. 화면의 영역과 작업 단서는 조정 전 관찰입니다.</p>";
    if (checksFocus(mode))
      signals = "<p>창 내부만 분석한 경우 창 내부 표시를 눌러 8B의 입력 범위를 확인하세요. 시간은 대기를 제외한 예상 처리 시간입니다. 추가 질문은 근거가 부족하고 시간 대비 개선 가능성이 충분할 때 실행합니다.</p>";
    if (checksTransition(mode))
      signals += "<p>변경 점수는 직전 판정과 후보가 다를 때만 계산합니다. 조작 전 화면이 있으면 두 이미지의 밝기가 바뀐 영역과 현재 검색 단서를 확인합니다.</p>";
    if (mode === "joint" || checksTransition(mode))
      signals += "<p>활성 상태 재판정은 검색창과 배너 단서를 함께 확인합니다. 근거 통합에서는 후보 간 점수 차이가 작거나 뒷받침할 단서가 부족하면 직전 판정을 유지합니다.</p>";
    if (checksStructure(mode))
      signals += "<p>모달 경계 후보는 원본 위의 점선으로 표시합니다. 이 영역을 잘라서 8B에 보내지는 않습니다. 반복 구조 점수는 소개 화면이 목록인지 한 번 더 살피는 데 사용합니다.</p>";
    if (mode === "utility")
      signals += "<p>첫 판정의 오답 가능성은 과거 화면을 바탕으로 추정합니다. 재검토에 걸릴 시간도 8B 호출 여부에 반영합니다.</p>";
    if (mode === "semantic")
      signals += "<p>후보 부족 점수가 높거나 요소 역할과 유형이 어긋날 때, 또는 모델 간 합의가 약할 때는 8B에 별도로 작업과 유형을 묻습니다.</p>";
  } else if (mode === "detector") {
    signals = "<p>탐지 점수는 4B의 유형 선택 점수와 별개입니다. 열린 검색창은 4B 점수가 높아도 8B가 다시 확인합니다. 배너는 기존 재검토 기준을 따릅니다. 채택한 영역을 재검토할 때는 원본과 해당 영역의 확대 이미지를 함께 보냅니다. 영역 탐지와 이미지 탐지 모두 문자·이미지 분석 시간에 포함됩니다.</p>";
  } else if (mode === "pixel") {
    signals = "<p>돋보기나 입력란만 보일 때는 열린 창으로 확정하지 않습니다. 열린 검색창은 4B 점수가 높아도 8B가 다시 확인합니다. 이미지 탐지 시간과 4B 동시 처리 시간은 문자·이미지 분석 시간에 포함됩니다.</p>";
  } else if (scansText(mode)) {
    signals = "<p>4B가 유형과 단서를 함께 판단합니다. 화면 형태와 기기 내 OCR을 참고하며, 점수가 높아도 8B가 다시 볼 수 있습니다. OCR 시간에는 4B와 동시에 처리한 시간이 포함됩니다.</p>";
  } else if (fused) {
    signals = "<p>4B가 한 요청에서 유형과 단서를 함께 판단합니다. 점수가 높아도 화면 단서에 따라 8B가 다시 볼 수 있습니다.</p>";
  } else if (calibrated) {
    signals = "<p>이전 250장의 유형별 오답 기록으로 기준을 보정했습니다.</p>";
  } else if (Number.isFinite(r.signal_ms)) {
    signals = `<p>화면 분류기 ${h(r.classifier)} · SigLIP ${h(r.siglip)} · ${Math.round(r.signal_ms)}ms</p>`;
  } else if (r.effective_threshold != null) {
    signals = "<p>보조 분석을 생략했습니다.</p>";
  }
  const cached = checksSemantic(mode) && r.cache_hit;
  const duration = (ms) => !Number.isFinite(ms) ? "확인 불가" :
    ms < 1 ? "1ms 미만" : ms < 1000 ? Math.round(ms) + "ms" : (ms / 1000).toFixed(1) + "초";
  const reuse = cached
    ? `<p><strong>저장한 결과 사용</strong><br>아래 판정과 근거는 이전 분석 기록입니다.</p>`
    : "";
  result.innerHTML = `${reuse}${outcome}
    ${!fused && r.modal_trigger
      ? "<p>점수 기준을 통과했지만 모달로 보이는 창에서 4B가 작업 단서를 찾아 8B에 추가 검토를 요청했습니다.</p>"
      : !fused && r.high_review ? "<p>기본 기준을 통과했지만 이 유형에서 오답이 잦았던 점수라 8B에 추가 검토를 요청했습니다.</p>" : ""}
    ${mode !== "evidence" && !fused && r.high_review && !r.review_error && r.first !== r.predicted
      ? "<p>두 모델의 판단이 다릅니다. 저장하기 전에 원본 화면의 주된 용도를 확인하세요.</p>"
      : ""}
    ${r.signal_error ? `<p class="danger">${h(r.signal_error)}</p>` : ""}
    ${
      Number.isFinite(threshold)
        ? `<details><summary>8B 재검토 기준</summary>
      <p>4B 첫 판정 · ${h(r.first || "판단 보류")}<br>선택 점수 ${scoreText} · 적용 기준 ${thresholdText}</p>
      ${signals}<p>선택 점수는 유형 이름의 첫 토큰에 부여한 확률입니다.
      ${mode === "utility" || checksFocus(mode) ? "이 기준에 오류 예측과 예상 시간을 더해 8B로 보낼 화면을 정합니다." : "점수가 기준보다 낮거나 확인되지 않으면 8B가 다시 분류합니다."}</p>
      ${mode === "evidence" ? "<p>4B는 첫 판정과 별도로 작업 단서를 확인합니다. 모달 후보에서 단서가 보이면 점수가 높아도 8B가 다시 봅니다.</p>" : ""}</details>`
        : ""
    }
    <small>${cached ? "조회 " + duration(r.cache_ms) : "준비 포함 " + duration(r.wall_ms)} · 분류를 바꾸려면 ‘분류 · 보드’에서 저장하세요.</small>`;
  if (checksRegion(mode)) markRegions(r, result);
}
async function classifyPrimary() {
  if (!lib.cascadeReady || !active || classification?.pending) return;
  const { id, revision } = active;
  const mode = selectedMode();
  const refresh = checksSemantic(mode) && $("#refresh-semantic", viewer).checked;
  const before = previousScreen(mode);
  const job = (classification = { id, revision, pending: true, mode, before });
  showClassification();
  try {
    job.response = await api(
      data(id) + "/classify",
      mode ? { revision, [mode]: true, ...(before ? { before_id: before } : {}),
               ...(refresh ? { refresh: true } : {}) } : { revision },
    );
  } catch (e) {
    job.error = e.message;
  } finally {
    job.pending = false;
    if (viewer.open) showClassification();
  }
}

async function analyzeTypes(button) {
  const v = active,
    revision = v.revision,
    result = $("#multi-result", viewer);
  if (!lib.multiReady || button.disabled) return;
  button.disabled = true;
  button.textContent = "분석 중…";
  result.textContent = "";
  try {
    const { category, categories } = await api(data(v.id) + "/multi-label", {
      revision,
    });
    if (!viewer.open || active !== v || !button.isConnected) return;
    if (v.revision !== revision)
      throw Error("화면 정보가 변경됐습니다. 다시 분석하세요.");
    const extra = categories.filter((name) => name !== category);
    result.innerHTML = `<p><strong>대표 유형</strong>　${h(category)}</p>
      <p><strong>부가 유형</strong>　${h(extra.join(" · ") || "없음")}</p>`;
  } catch (e) {
    if (viewer.open && active === v && button.isConnected)
      result.innerHTML = `<p class="danger">${h(e.message)}</p>`;
  } finally {
    button.disabled = false;
    button.innerHTML = icon("Layers") + "다중 유형 분석";
  }
}
async function save(body) {
  const v = active;
  if (writes.has(v.id)) return;
  if (analyzing.has(v.id))
    return note("분석이 끝난 뒤 저장하세요. 입력한 내용은 그대로 유지됩니다.");
  const form = $("#editForm");
  const changed = Object.fromEntries(
    Object.entries(body).filter(
      ([k, value]) => JSON.stringify(v[k]) !== JSON.stringify(value),
    ),
  );
  if (changed.tags?.length > 24 || changed.tags?.some((t) => t.length > 36))
    return note("태그는 최대 24개, 하나당 36자까지 입력할 수 있습니다.", true);
  const todoIndex = page === "todo" && body.verify ? ordered.indexOf(v.id) : -1;
  writes.add(v.id);
  if (form) form.inert = true;
  try {
    const res = await api(data(v.id), { revision: v.revision, ...changed });
    if (active === v) {
      dirty = false;
      v.revision = res.revision ?? v.revision + 1;
    }
    const [next] = await Promise.all([api(data(v.id)), refresh()]);
    if (active !== v || !viewer.open) return;
    if (todoIndex !== -1 && ordered.length) {
      await open(ordered[todoIndex] ?? ordered[0]);
      note(`검토 완료 · ${ordered.length}개 남음`);
      return;
    }
    active = next;
    $(".titlebar strong").textContent = next.title;
    $(".neighbors")?.remove();
    $(".related>small", viewer).insertAdjacentHTML("afterend", neighbors(next));
    showing = "analysis";
    panel();
    note(body.verify ? "검토를 마쳤습니다." : "저장했습니다.");
  } catch (e) {
    if (e.status !== 409 || active !== v) throw e;
    const latest = await api(data(v.id));
    if (active !== v || !viewer.open) return;
    if (!form) {
      await refresh();
      await open(v.id);
      return note(
        "다른 창의 변경을 불러왔습니다. 내용을 확인한 뒤 다시 시도하세요.",
        true,
      );
    }
    ask(
      "다른 창에서 수정된 화면입니다",
      "지금 편집한 항목만 최신 버전에 덮어씁니다. 취소하면 작성 중인 내용을 계속 볼 수 있습니다.",
      async () => {
        if (active !== v) return;
        v.revision = latest.revision;
        await save(changed);
      },
      "편집한 항목 적용",
    );
  } finally {
    writes.delete(v.id);
    if (form) form.inert = false;
  }
}
async function copy(s) {
  await navigator.clipboard.writeText(s);
  note("클립보드에 복사했습니다.");
}
function brief() {
  const v = active;
  const content = [
    "수정 전 이 화면에 해당하는 컴포넌트와 기존 스타일을 먼저 확인해 주세요.",
    "화면 분석에서 추정한 내용입니다. 실제 코드와 브라우저로 확인한 문제만 수정해 주세요.",
    "",
    `화면 크기  ${v.width} × ${v.height}px`,
    `화면 유형  ${v.category} · ${v.theme} · ${v.platform} 추정`,
    `추출 색상  ${v.colors.join("  ")}`,
    "",
    ...v.report.suggestions.map(
      (s, i) =>
        `${i + 1}. ${s.title}\n   ${s.detail.replace(/‘[^’]+’/g, "해당")}`,
    ),
    "",
    "기존 디자인과 동작을 유지하고 변경 전후 화면을 같은 조건으로 비교해 주세요.",
    "키보드 포커스, 긴 문구, 가로 넘침을 확인하고 수정한 파일과 테스트 결과를 알려주세요.",
  ].join("\n");
  pop(
    `${bar(
      "개발 요청서",
    )}<p>원본 이미지와 메모는 포함하지 않습니다. 복사 전에 내용을 검토하고 편집하세요.</p><textarea rows="14" id="brief" aria-label="개발 요청서 내용">${h(
      content,
    )}</textarea><footer>${btn(
      "Copy",
      "copyBrief",
      "요청서 복사",
      "primary",
    )}</footer>`,
    "brief",
  );
}

function proposal(job = null) {
  if (!job && !window.makeProposal)
    throw Error("시안을 불러오지 못했습니다. 새로고침 후 다시 시도하세요.");
  const html = job ? makeAIProposal(active, job) : window.makeProposal(active);
  pop(
    `${bar(job ? "AI 개선 시안" : "대안 레이아웃")}<div class="row"><p>${
      job
        ? "Qwen이 제안한 순서와 문구로 구성한 정적 HTML입니다."
        : "인식한 문구와 색상을 적용한 HTML 초안입니다."
    } 저장 전 수치와 개인정보를 확인하세요.</p>${ib(
      "Smartphone",
      "narrow",
      "보기 폭 전환",
    )}${btn(
      "Download",
      "export",
      "HTML 저장",
      "primary",
    )}</div><iframe sandbox title="레이아웃 제안"></iframe>`,
    "design",
  );
  $("iframe", modal).srcdoc = html;
  $("[data-do=export]").onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob([html], { type: "text/html;charset=utf-8" }),
    );
    a.download =
      "framepick-" + active.id + (job ? "-ai-" + job.id : "") + ".html";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  };
}
function compare(id) {
  const other = screen(id);
  pop(
    `${bar("화면 비교")}<div class="twins">${[active, other]
      .map(
        (v) =>
          `<div><strong>${h(v.title)}</strong><small>${v.width} × ${
            v.height
          } · ${v.category}</small><img src="/media/${v.id}/image" alt="${h(
            v.title,
          )}"></div>`,
      )
      .join("")}</div><footer>${btn(
      "ArrowRight",
      "visit:" + id,
      "비교한 화면 열기",
      "primary",
    )}</footer>`,
    "design",
  );
}
async function action(a, el) {
  const [k, x] = a.split(":");
  const b = byBoard();
  if (k === "brief") return brief();
  if (k === "copyBrief") return copy($("#brief").value);
  if (k === "view") return open(x);
  if (k === "ai-view") return open(x, "ai");
  if (k === "todo") changePage("todo");
  if (k === "previous" || k === "next") return step(k === "next" ? 1 : -1);
  if (k === "close") return guard(closeViewer);
  if (k === "cancel") modal.close();
  if (k === "tab" && showing !== x)
    return guard(() => {
      showing = x;
      updateHistory(active, true);
      panel();
    });
  if (k === "boxes") {
    $("#boxes").hidden = !(overlay = !overlay);
    el.classList.toggle("selected", overlay);
  }
  if (k === "zoom") {
    const long = active.height > active.width * 2.6;
    mode =
      mode === "width"
        ? "fit"
        : mode === "fit"
          ? "actual"
          : long
            ? "width"
            : "fit";
    $("#canvas").classList.toggle("width-fit", mode === "width");
    $("#canvas").classList.toggle("actual", mode === "actual");
    $("#canvas").scrollTo(0, 0);
    el.classList.toggle("selected", mode === "actual");
    el.lastChild.textContent =
      mode === "width"
        ? "전체 보기"
        : mode === "actual"
          ? long
            ? "너비 맞춤"
            : "화면 맞춤"
          : "원본 크기";
  }
  if (k === "proposal") return proposal();
  if (k === "narrow") $("iframe", modal).classList.toggle("narrow");
  if (k === "compare") return compare(x);
  if (k === "visit") {
    modal.close();
    return guard(() => open(x));
  }
  if (k === "verify") return save({ verify: true });
  if (k === "classify") return classifyPrimary();
  if (k === "multi-label") return analyzeTypes(el);
  if (k === "tokens")
    return copy(
      ":root {\n" +
        active.colors
          .map((c, i) => "  --color-" + (i + 1) + ": " + c + ";")
          .join("\n") +
        "\n}",
    );
  if (k === "copy-text") return copy(active.report.text);
  if (k === "color") return copy(x);
  if (k === "board") boardForm();
  if (k === "add-board") boardForm(null, $("#editForm"));
  if (k === "edit-board") boardForm(b);
  if (k === "favorite") {
    const v = viewer.open ? active : screen(x);
    if (!v || writes.has(v.id)) return;
    if (analyzing.has(v.id))
      return note("다시 분석하는 동안 잠시 기다려 주세요.");
    writes.add(v.id);
    const favorite = !v.favorite;
    try {
      const res = await api(data(x), { revision: v.revision, favorite });
      const revision = res.revision ?? v.revision + 1;
      const row = screen(x);
      if (!row || row.revision > revision) return refresh();
      for (const item of [row, active?.id === v.id ? active : null]) {
        if (item) {
          item.favorite = Number(favorite);
          item.revision = revision;
        }
      }
      const label = favorite ? "즐겨찾기 해제" : "즐겨찾기에 추가";
      document.querySelectorAll(`[data-do="favorite:${v.id}"]`).forEach((b) => {
        b.classList.toggle("heart", favorite);
        b.title = label;
        b.setAttribute("aria-label", label);
        const card = b.closest("article");
        if (card) card.dataset.rev = String(revision);
      });
      const count = $("[data-page=star] small");
      if (count) count.textContent = lib.items.filter((i) => i.favorite).length;
      if (page === "star") grid();
    } catch (e) {
      if (e.status === 409) {
        await refresh();
        if (viewer.open && active === v && !dirty) await open(x, showing);
      }
      throw e;
    } finally {
      writes.delete(v.id);
    }
    return;
  }
  if (k === "rerun") {
    const v = active;
    if (analyzing.has(v.id) || writes.has(v.id)) return;
    analyzing.add(v.id);
    el.disabled = true;
    el.textContent = "분석 중…";
    try {
      await api(data(v.id) + "/reanalyze", { revision: v.revision });
      const [fresh] = await Promise.all([api(data(v.id)), refresh()]);
      if (!viewer.open || active !== v) return;
      if (showing === "edit") {
        // Keep any text typed while Vision ran and only advance our own revision.
        if (fresh.revision === v.revision + 1) v.revision = fresh.revision;
        v.report = fresh.report;
        return note("재분석을 마쳤습니다. 편집 중인 내용은 유지했습니다.");
      }
      await open(v.id, showing, fresh);
      note("다시 분석했습니다. 검토한 유형과 태그는 유지됩니다.");
    } finally {
      analyzing.delete(v.id);
      if (viewer.open && active?.id === v.id) {
        const current = $("[data-do=rerun]", viewer);
        if (current) {
          current.disabled = false;
          current.innerHTML = icon("RefreshCw") + " 다시 분석";
        }
      }
    }
  }
  if (k === "delete") {
    const v = active;
    ask(
      "화면을 삭제할까요?",
      "저장한 이미지, 분류, 검토 내역과 이 화면의 구현 비교 기록이 함께 삭제됩니다.",
      async () => {
        await api(data(v.id) + "/delete", { revision: v.revision });
        if (active === v) {
          dirty = false;
          closeViewer();
        }
        await refresh();
      },
    );
  }
  if (k === "clear-tag") {
    filterTag = "";
    render();
  }
  if (k === "reset") changePage(page);
  if (k === "more") {
    showCount += 36;
    grid();
  }
  if (k === "upload") $("#files").click();
}
document.onclick = async (e) => {
  const el = e.target.closest("[data-do],[data-page],[data-tag]");
  if (!el || el.disabled) return;
  if (el.dataset.do === "reload") return location.reload();
  if (!lib) return;
  try {
    if (el.dataset.page) return changePage(el.dataset.page);
    if (el.dataset.tag) {
      ++requestId;
      filterTag = el.dataset.tag;
      render();
      return;
    }
    await action(el.dataset.do, el);
  } catch (e) {
    showErr(e);
  }
};
viewer.oncancel = (e) => {
  e.preventDefault();
  guard(closeViewer);
};
viewer.onclose = () => {
  if (viewer.open) return;
  requestId++;
  tidy();
  active = null;
  if (page === "report" && $("#vl-report"))
    aiReport($("#vl-report"), api, screen);
  dirty = false;
  choiceOrigin?.focus?.({ preventScroll: true });
};
modal.onclose = () => {
  if (modal.open) return;
  tidy();
  modal.replaceChildren();
};
window.onpopstate = () => {
  const id = Number(new URLSearchParams(location.search).get("screen"));
  if (viewer.open && !id) {
    if (dirty || writes.has(active.id)) {
      history.pushState({ fromLibrary: true }, "", "/?screen=" + active.id);
      if (modal.open) modal.close();
      guard(closeViewer);
    } else {
      if (modal.open) modal.close();
      viewer.close();
    }
  } else if (!id && lib) {
    const onSites = new URLSearchParams(location.search).get("page") === "web";
    if (onSites || page === "web") {
      if (modal.open) modal.close();
      changePage(onSites ? "web" : history.state?.page || "all", true);
    }
  } else if (id && screen(id)) open(id, initialTab()).catch(showErr);
  else if (id) history.replaceState(null, "", "/");
};
window.addEventListener("beforeunload", (e) => {
  if (dirty || loading) {
    e.preventDefault();
    e.returnValue = true;
  }
});
$("#menu").onclick = () => document.body.classList.toggle("open");
$("#veil").onclick = () => document.body.classList.remove("open");
document.onkeydown = (e) => {
  if (e.isComposing || modal.open || e.defaultPrevented) return;
  if (viewer.open) {
    if (
      (e.metaKey || e.ctrlKey) &&
      e.key.toLowerCase() === "s" &&
      $("#editForm")
    ) {
      e.preventDefault();
      $("#editForm").requestSubmit();
      return;
    }
    if (
      !e.metaKey &&
      !e.ctrlKey &&
      !e.altKey &&
      !e.shiftKey &&
      !e.target.closest(
        'input,textarea,select,[role="combobox"],[contenteditable]',
      ) &&
      mode !== "actual" &&
      ["ArrowLeft", "ArrowRight"].includes(e.key)
    ) {
      e.preventDefault();
      Promise.resolve(step(e.key === "ArrowLeft" ? -1 : 1)).catch(showErr);
    }
    return;
  }
  if (e.key === "Escape") document.body.classList.remove("open");
  if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
    e.preventDefault();
    search.focus();
    search.select();
  }
};

// Keep file handles in this tab only, even when an editor covers the list.
let batch;
const failures = [];
function showFailures() {
  const host = $("#import-issues");
  host.hidden = !failures.length;
  host.replaceChildren();
  if (host.hidden) return;
  host.innerHTML = `<details><summary>추가 실패 ${
    failures.length
  }개</summary><div>${failures
    .map(({ file, message, boardId }) => {
      const board = lib?.boards.find((b) => b.id === boardId);
      return `<p>${h(file.name)}${board ? " · " + h(board.title) : ""} · ${h(
        message,
      )}</p>`;
    })
    .join("")}</div></details><div>${btn(
    "RefreshCw",
    "retry-import",
    "실패한 파일 재시도",
    "sub",
  )}${ib("X", "clear-import", "실패 목록 지우기")}</div>`;
  $("[data-do=retry-import]", host).onclick = () => {
    const entries = failures
      .splice(0)
      .map(({ file, boardId }) => [file, boardId]);
    showFailures();
    enqueue([], entries);
  };
  $("[data-do=clear-import]", host).onclick = () => {
    failures.length = 0;
    showFailures();
  };
}
function stopBatch() {
  if (!batch) return;
  batch.skipped += pending.length;
  pending.length = 0;
  progressText();
}
function progressText() {
  const b = batch;
  $("#batch-label").textContent = b.skipped
    ? `남은 파일 중지 · 분석 중 ${b.running}개`
    : `스크린샷 분석　${b.finished} / ${b.total}`;
  $("#batch-progress").value = b.finished + b.skipped;
  $("#batch-progress").max = b.total;
  $("#stop-batch").hidden = !pending.length;
}
async function importWorker(b) {
  while (pending.length) {
    const [file, boardId] = pending.shift();
    b.running++;
    progressText();
    try {
      if (file.size > 20 * 1024 * 1024) throw Error("20MB 이하로 줄여주세요.");
      const f = new FormData();
      f.append("file", file);
      if (boardId) f.append("boardId", boardId);
      const result = await api("/api/import", f);
      b.last = result;
      if (result.duplicate) b.duplicates++;
    } catch (e) {
      b.errors.push({ file, boardId, message: e.message });
    } finally {
      b.finished++;
      b.running--;
      progressText();
    }
  }
}
async function enqueue(files, retry) {
  const target = byBoard()?.id;
  const entries = retry || Array.from(files, (file) => [file, target]);
  if (!entries.length) return;
  pending.push(...entries);
  if (loading) {
    batch.total += entries.length;
    progressText();
    return;
  }
  loading = true;
  const stamp = requestId;
  const p = $("#progress");
  p.innerHTML = `<div><span id="batch-label"></span><progress id="batch-progress"></progress></div><button id="stop-batch" data-do="stop-batch" title="분석 중인 파일은 저장하고 대기 중인 파일만 중지합니다.">대기 중지</button>`;
  $("#stop-batch").onclick = stopBatch;
  p.hidden = false;
  const b = (batch = {
    total: pending.length,
    finished: 0,
    skipped: 0,
    running: 0,
    duplicates: 0,
    errors: [],
    last: null,
  });
  // Bound decoding memory and Vision usage, including files added mid-batch.
  while (pending.length) await Promise.all([importWorker(b), importWorker(b)]);
  p.hidden = true;
  loading = false;
  batch = null;
  const count = b.finished - b.errors.length;
  const summary = `${count - b.duplicates}개 추가 · ${b.duplicates}개 중복${
    b.skipped ? " · " + b.skipped + "개 중지" : ""
  }`;
  if (b.errors.length) {
    failures.push(...b.errors);
    showFailures();
  }
  try {
    if (count) await refresh();
    if (b.errors.length) {
      note(
        summary +
          ` · ${b.errors.length}개 실패. 목록에서 재시도할 수 있습니다.`,
        true,
      );
    } else if (
      b.total === 1 &&
      b.last &&
      !viewer.open &&
      !modal.open &&
      stamp === requestId
    ) {
      await open(b.last.id);
      if (b.last.duplicate)
        note("이미 저장한 화면입니다. 기존 분석을 열었습니다.");
    } else note(summary);
  } catch (e) {
    showErr(e);
  }
}
$("#files").onchange = (e) => {
  enqueue([...e.target.files]);
  e.target.value = "";
};
$("#check-site").onclick = () => {
  if (lib) changePage("web");
};
$("#upload").onclick = () => $("#files").click();
document.onpaste = (e) => {
  if (!modal.open && !viewer.open && e.clipboardData.files.length) {
    e.preventDefault();
    enqueue(e.clipboardData.files);
  }
};
document.ondragover = (e) => {
  if (e.dataTransfer.types.includes("Files")) {
    e.preventDefault();
    if (!modal.open && !viewer.open) document.body.classList.add("drag");
  }
};
document.ondragleave = (e) => {
  if (e.relatedTarget === null) document.body.classList.remove("drag");
};
document.ondrop = (e) => {
  e.preventDefault();
  document.body.classList.remove("drag");
  if (!modal.open && !viewer.open) enqueue(e.dataTransfer.files);
};
refresh()
  .then(async () => {
    const id = new URLSearchParams(location.search).get("screen");
    if (id && /^\d+$/.test(id)) {
      if (screen(id)) await open(id, initialTab());
      else {
        history.replaceState(null, "", "/");
        note("저장된 화면이 없습니다.", true);
      }
    }
  })
  .catch((e) => {
    if (lib) return showErr(e);
    $("#cards").innerHTML =
      '<div class="empty"><h2>라이브러리를 열 수 없습니다</h2><p>Framepick 서버가 실행 중인지 확인하세요.</p>' +
      btn("RefreshCw", "reload", "다시 연결", "primary") +
      "</div>";
  });
