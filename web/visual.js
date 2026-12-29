const $ = (id) => document.getElementById(id);
const all = (s) => [...document.querySelectorAll(s)];
const icon = (n) =>
  '<svg class="ic" aria-hidden="true"><use href="/line.svg#' +
  n +
  '"></use></svg>';
for (const i of all("[data-i]")) i.outerHTML = icon(i.dataset.i);
const escape = (s) =>
  String(s ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const pct = (n) =>
  n > 0 && n < 0.01 ? "0.01% 미만" : Number(n.toFixed(2)) + "%";
const count = (n) => n.toLocaleString("ko-KR");
const time = (s) =>
  new Date(s).toLocaleString("ko-KR", {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  });
const dims = (r) => r.width + " × " + r.height;
const api = "/api/visual";
let library = [],
  records = [],
  run,
  picked,
  source = "url",
  mode = "pair",
  zoom = false,
  drawing = false;
let drag,
  busy = false,
  timer,
  focused = -1;
const base = $("base"),
  live = $("live"),
  canvas = $("visual"),
  pan = $("pan");
const clip = (n, a, b) => Math.max(a, Math.min(b, n));
const shown = (id, value) => {
  $(id).hidden = !value;
};
const screen = (id) => library.find((r) => r.id === id);
function notice(message = "", error = false) {
  clearTimeout(timer);
  $("message").textContent = message;
  $("message").className = error ? "error" : "";
  shown("message", message);
  if (error) timer = setTimeout(() => notice(), 6000);
}
async function request(path, body) {
  const headers = { "X-Framepick": "local" };
  const options = { cache: "no-store", headers };
  if (body) {
    options.method = "POST";
    if (body instanceof FormData) options.body = body;
    else {
      headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
  }
  const response = await fetch(path, options);
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    const detail = data?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : detail?.[0]?.msg?.replace(/^Value error, /, "");
    throw Error(
      msg || "요청을 처리하지 못했어요. 주소와 캡처 크기를 확인하세요.",
    );
  }
  return data;
}
function closeDialogs() {
  for (const d of all("dialog[open]")) d.close();
}
for (const b of all("[data-close]"))
  b.onclick = () => b.closest("dialog").close();
for (const d of all("dialog"))
  d.oncancel = (e) => {
    if (busy) e.preventDefault();
  };
async function task(label, work) {
  if (busy) return;
  busy = true;
  const setup = $("setup").open;
  $("setup-error").textContent = "";
  if (setup) $("submit").textContent = label;
  else notice(label);
  for (const el of all("main,header,dialog[open]")) el.inert = true;
  try {
    await work();
    notice();
  } catch (error) {
    if ($("setup").open) $("setup-error").textContent = error.message;
    else {
      closeDialogs();
      notice(error.message, true);
    }
  } finally {
    busy = false;
    for (const el of all("main,header,dialog")) el.inert = false;
    $("submit").textContent = "비교 시작";
  }
}
const thumb = (s) =>
  '<img loading="lazy" alt="" src="/media/' +
  s.id +
  '/thumb"><span><b>' +
  escape(s.title) +
  "</b><small>" +
  dims(s) +
  "</small></span>";
async function loadLibrary() {
  library = (await request("/api/library")).items;
}
function choose() {
  const text = $("find").value.normalize().trim().toLowerCase();
  const filtered = library.filter((s) =>
    s.title.normalize().toLowerCase().includes(text),
  );
  $("choices").replaceChildren(
    ...filtered.map((s) => {
      const b = document.createElement("button");
      b.type = "button";
      b.innerHTML = thumb(s);
      b.onclick = () => {
        pick(s);
        if (source === "url") $("url").focus();
      };
      return b;
    }),
  );
  if (!filtered.length)
    $("choices").innerHTML =
      "<p>일치하는 화면이 없어요. 화면 추가로 이미지를 저장하세요.</p>";
}
function align() {
  const w = +$("width").value,
    h = +$("height").value;
  let note = "";
  if (picked && w && h) {
    const adjusted = (picked.height * w) / picked.width;
    if (Math.abs(adjusted - h) > h * 0.01)
      note =
        "화면 비율이 달라요. 너비를 맞춘 뒤 위에서부터 " +
        Math.min(h, Math.max(1, Math.round(adjusted))) +
        "px만 비교해요.";
    else if (w !== picked.width) note = "레퍼런스 너비를 " + w + "px로 맞춰요.";
  }
  $("alignment").textContent = note;
}
function preset(w, h) {
  $("width").value = clip(w, 320, 2560);
  $("height").value = clip(h, 320, 3000);
  align();
}
function pick(s) {
  picked = s;
  shown("picker", !s);
  shown("picked", s);
  $("submit").disabled = !s;
  if (s) {
    $("picked").innerHTML = thumb(s) + "변경" + icon("ChevronDown");
    const scale = Math.min(1, 2560 / s.width);
    preset(Math.round(s.width * scale), Math.round(s.height * scale));
  } else {
    $("find").value = "";
    choose();
    $("alignment").textContent = "";
  }
}
function changeSource(next) {
  source = next;
  const web = source === "url";
  for (const b of all("[data-source]"))
    b.setAttribute("aria-pressed", b.dataset.source === source);
  shown("from-web", web);
  shown("from-file", !web);
  for (const id of ["url", "width", "height"]) {
    $(id).disabled = !web;
    $(id).required = web;
  }
  $("actual").disabled = web;
  $("actual").required = !web;
}
function setup(s, edit = false) {
  $("setup-title").textContent = edit ? "비교 조건 변경" : "새 비교";
  $("setup-error").textContent = "";
  $("actual").value = "";
  $("url").value = edit ? run.url : "";
  pick(s);
  if (edit && run.url) preset(run.width, run.height);
  changeSource(edit && !run.url ? "file" : "url");
  $("setup").showModal();
  if (!picked) $("find").focus();
  else if (source === "url") $("url").focus();
}
$("new").onclick = $("first").onclick = () => setup(null);
$("picked").onclick = () => {
  pick(null);
  $("find").focus();
};
$("find").oninput = choose;
$("find").onkeydown = (e) => {
  if (e.key === "Enter") {
    e.preventDefault();
    $("choices").querySelector("button")?.click();
  }
};
$("add").onclick = () => $("reference-file").click();
$("reference-file").onchange = () => {
  const file = $("reference-file").files[0];
  if (!file) return;
  task("저장 중…", async () => {
    const form = new FormData();
    form.append("file", file);
    const data = await request("/api/import", form);
    await loadLibrary();
    pick(screen(data.id));
    $("reference-file").value = "";
  });
};
$("width").oninput = $("height").oninput = align;
for (const b of all("[data-source]"))
  b.onclick = () => changeSource(b.dataset.source);
for (const b of all("[data-preset]"))
  b.onclick = () => {
    if (b.dataset.preset === "ref") {
      if (picked) pick(picked);
    } else preset(...b.dataset.preset.split(",").map(Number));
  };
function go(id) {
  location.assign("/visual.html?run=" + id);
}
async function present(id) {
  await display(id);
  history.replaceState(null, "", "/visual.html?run=" + id);
  closeDialogs();
}
function runWeb(spec) {
  return task("캡처하고 비교하는 중…", async () => {
    const { id } = await request(api, spec);
    await present(id);
  });
}
$("run-form").onsubmit = (e) => {
  e.preventDefault();
  if (!picked) return;
  if (source === "file") {
    return task("비교 중…", async () => {
      const data = new FormData();
      data.append("screen", picked.id);
      data.append("file", $("actual").files[0]);
      const { id } = await request(api + "/upload", data);
      await present(id);
    });
  }
  let url = $("url").value.trim();
  if (/^(localhost|127\.0\.0\.1):/.test(url)) url = "http://" + url;
  const spec = {
    screen: picked.id,
    width: +$("width").value,
    height: +$("height").value,
    url,
  };
  if (run && Object.keys(spec).every((k) => spec[k] === run[k]))
    Object.assign(spec, run.settings);
  return runWeb(spec);
};
$("history").onclick = () =>
  task("기록 확인 중…", async () => {
    records = await request(api);
    $("logs").replaceChildren(
      ...records.map((r) => {
        const b = document.createElement("button");
        b.innerHTML =
          '<img alt="" loading="lazy" src="/media/' +
          r.screen +
          '/thumb"><span><b>' +
          escape(r.title) +
          "</b><small>" +
          escape(r.url || "이미지") +
          "</small><small>" +
          time(r.created) +
          " · " +
          dims(r) +
          "</small></span><small>" +
          pct(r.changePercent) +
          "</small>";
        b.setAttribute("aria-current", r.id === run?.id);
        b.onclick = () => go(r.id);
        return b;
      }),
    );
    if (!records.length)
      $("logs").innerHTML = "<p>아직 저장한 비교가 없어요.</p>";
    $("log").showModal();
  });
$("configure").onclick = () => setup(screen(run.screen), true);
$("again").onclick = () =>
  runWeb({
    screen: run.screen,
    url: run.url,
    width: run.width,
    height: run.height,
    ...run.settings,
  });
$("delete").onclick = () => $("confirm").showModal();
$("remove").onclick = () =>
  task("삭제 중…", async () => {
    await request(api + "/" + run.id + "/delete", { revision: run.revision });
    closeDialogs();
    records = await request(api);
    if (records.length) return present(records[0].id);
    run = null;
    history.replaceState(null, "", "/visual.html");
    document.title = "구현 비교 · Framepick";
    shown("work", false);
    shown("start", true);
  });
$("prior").onclick = () => go(run.prior.id);
$("options").onclick = () => {
  $("tolerance").value = run.settings.threshold;
  $("tolerance").oninput();
  $("threshold").showModal();
};
$("tolerance").oninput = () => {
  $("value").value = $("tolerance").value;
};
$("default").onclick = () => {
  $("tolerance").value = 26;
  $("tolerance").oninput();
};
$("apply").onclick = () => adjust({ threshold: +$("tolerance").value });
function adjust(patch) {
  return task("다시 계산하는 중…", async () => {
    await request(api + "/" + run.id + "/settings", {
      revision: run.revision,
      ...run.settings,
      ...patch,
    });
    await present(run.id);
  });
}
function mask(r) {
  const x = clip(Math.floor(r.x), 0, run.width),
    y = clip(Math.floor(r.y), 0, run.report.overlapHeight);
  const w = clip(Math.ceil(r.x + r.w), x, run.width) - x,
    h = clip(Math.ceil(r.y + r.h), y, run.report.overlapHeight) - y;
  if (!w || !h) return notice("겹치는 범위 안에서 영역을 선택하세요.", true);
  if (run.settings.masks.length >= 40)
    return notice("영역은 40개까지 제외할 수 있어요.", true);
  return adjust({ masks: [...run.settings.masks, { x, y, w, h }] });
}
function box(el, r) {
  el.style.left = (100 * r.x) / run.width + "%";
  el.style.width = (100 * r.w) / run.width + "%";
  el.style.top = (100 * r.y) / run.height + "%";
  el.style.height = (100 * r.h) / run.height + "%";
}
function size() {
  if (!run) return;
  const pair = mode === "pair",
    small = innerWidth <= 650;
  const width = pan.clientWidth - (small ? 18 : 36);
  const limit = pair ? (width - (small ? 8 : 18)) / 2 : width;
  const scale = zoom
    ? 1
    : Math.min(
        1,
        limit / run.width,
        (pan.clientHeight - (small ? 14 : 20)) / run.height,
      );
  canvas.style.setProperty("--shot", run.width * scale + "px");
  canvas.style.height = run.height * scale + "px";
  $("guide").style.maxWidth = pair
    ? Math.min(pan.clientWidth, 2 * run.width * scale + 50) + "px"
    : "";
  centerSelection();
  $("scale").textContent = Math.round(scale * 100) + "% · " + dims(run) + " px";
  $("size").setAttribute("aria-pressed", zoom);
  $("size").querySelector("span").textContent = zoom
    ? "화면 맞춤"
    : "원본 크기";
}
// Keep a selection visible within the image scrollport without moving the document.
function centerSelection() {
  if (!zoom || $("outline").hidden) return;
  const here = $("outline").getBoundingClientRect(),
    frame = pan.getBoundingClientRect();
  pan.scrollBy(
    here.left - frame.left + (here.width - pan.clientWidth) / 2,
    here.top - frame.top + (here.height - pan.clientHeight) / 2,
  );
}
$("legend").setAttribute("aria-live", "polite");
canvas.setAttribute("aria-describedby", "legend");
function guide() {
  const split = mode === "swipe";
  const partial = mode === "diff" && filter !== "all";
  $("guide").innerHTML =
    mode === "diff"
      ? '<b class="heat">' +
        (partial ? $("count").textContent : "구현 화면 위에 차이 표시") +
        "</b>"
      : '<b>레퍼런스</b><b class="dot">구현 화면</b>';
  $("legend").textContent = drawing
    ? "구현 화면에서 드래그해 제외하세요. Esc로 취소"
    : split
      ? "구분선을 좌우로 움직이세요."
      : partial
        ? categories[filter] + " 영역만 강조 · 전체 수치는 유지됩니다."
        : mode === "diff" && run.review
          ? "강조된 곳을 누르면 차이와 수정 방법이 보여요."
          : run.url
            ? "구현 화면을 누르면 요소의 CSS를 볼 수 있어요."
            : "이미지 비교 · 실제 CSS 정보 없음";
}
function draw(enabled) {
  drag = null;
  drawing = enabled;
  shown("rubber", false);
  canvas.classList.toggle("drawing", drawing);
  $("draw").setAttribute("aria-pressed", drawing);
  guide();
}
function view(next) {
  mode = next;
  canvas.dataset.view = mode;
  for (const b of all("[data-mode]"))
    b.setAttribute("aria-pressed", b.dataset.mode === mode);
  draw(false);
  size();
}
for (const b of all("[data-mode]")) b.onclick = () => view(b.dataset.mode);
$("divider").oninput = () =>
  canvas.style.setProperty("--split", $("divider").value + "%");
$("size").onclick = () => {
  zoom = !zoom;
  size();
  if (!zoom) pan.scrollTo(0, 0);
};
$("draw").onclick = () => {
  if (
    !drawing &&
    (mode === "swipe" ||
      (mode === "pair" && zoom && canvas.offsetWidth > pan.clientWidth))
  )
    view("diff");
  draw(!drawing);
};
new ResizeObserver(size).observe(pan);
function point(e) {
  const rect = live.getBoundingClientRect();
  return {
    x: clip(((e.clientX - rect.left) / rect.width) * run.width, 0, run.width),
    y: clip(((e.clientY - rect.top) / rect.height) * run.height, 0, run.height),
  };
}
function rect(a, b) {
  return {
    x: Math.min(a.x, b.x),
    y: Math.min(a.y, b.y),
    w: Math.abs(a.x - b.x),
    h: Math.abs(a.y - b.y),
  };
}
live.onpointerdown = (e) => {
  if (!drawing || e.button !== 0 || !e.isPrimary) return;
  live.setPointerCapture(e.pointerId);
  drag = point(e);
  drag.id = e.pointerId;
};
live.onpointermove = (e) => {
  if (drag?.id !== e.pointerId) return;
  box($("rubber"), rect(drag, point(e)));
  shown("rubber", true);
};
live.onpointerup = (e) => {
  if (drag?.id !== e.pointerId) return;
  const r = rect(drag, point(e));
  drag = null;
  shown("rubber", false);
  if (r.w > 2 && r.h > 2) {
    draw(false);
    mask(r);
  } else notice("드래그해 영역을 지정해 주세요.", true);
};
live.onpointercancel = () => draw(false);
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && drawing) draw(false);
});
function candidate(x, y) {
  return run.details.elements
    .filter((r) => x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h)
    .sort((a, b) => a.w * a.h - b.w * b.h)[0];
}
const elementName = (el) =>
  ({
    IMG: "이미지",
    BUTTON: "버튼",
    INPUT: "입력란",
    SVG: "아이콘",
    A: "링크",
  })[el.label] || el.label;
// Show identical crops so small differences remain legible on a scaled-down page.
async function magnify(container, r) {
  const sources = [$("ref-image"), $("live-image")];
  try {
    await Promise.all(sources.map((el) => el.decode()));
  } catch {
    return;
  }
  if (!container.isConnected) return;
  const overlap = run.report.overlapHeight;
  if (r.y >= overlap) return;
  const width = Math.min(run.width, Math.max(104, r.w + 20));
  const visibleHeight = Math.min(overlap, r.y + r.h) - Math.max(0, r.y);
  const height = Math.min(
    overlap,
    Math.max(40, Math.min(width * 0.72, visibleHeight + 20)),
  );
  const left = clip(Math.floor(r.x + (r.w - width) / 2), 0, run.width - width);
  const top = clip(
    Math.floor(Math.max(0, r.y) + (visibleHeight - height) / 2),
    0,
    overlap - height,
  );
  sources.forEach((image, i) => {
    const out = document.createElement("canvas");
    out.width = 480;
    out.height = Math.round((480 * height) / width);
    const context = out.getContext("2d");
    const sx = image.naturalWidth / run.width,
      sy = image.naturalHeight / (i ? run.height : run.report.alignedHeight);
    context.drawImage(
      image,
      left * sx,
      top * sy,
      width * sx,
      height * sy,
      0,
      0,
      out.width,
      out.height,
    );
    const figure = document.createElement("div");
    figure.textContent = i ? "구현 화면" : "레퍼런스";
    figure.append(out);
    container.append(figure);
  });
}
const categories = {
  design: "디자인",
  data: "단순 데이터",
  render: "렌더링 차이",
  uncertain: "확인 필요",
};
let filter = "all";
const finding = (index) =>
  run.review?.items.find((item) => item.region === index + 1);
// Clip the original transparent heatmap rather than changing scores or masks.
// Coordinates in the unit square follow the picture through zoom and resizing.
const svgNS = "http://www.w3.org/2000/svg";
const svg = document.createElementNS(svgNS, "svg");
svg.setAttribute("aria-hidden", "true");
svg.setAttribute("width", "0");
svg.setAttribute("height", "0");
svg.style.position = "absolute";
const heatClip = document.createElementNS(svgNS, "clipPath");
heatClip.id = "heat-clip";
heatClip.setAttribute("clipPathUnits", "objectBoundingBox");
svg.append(heatClip);
$("heat").after(svg);
function filterHeat() {
  heatClip.replaceChildren();
  $("heat").style.clipPath = filter === "all" ? "" : "url(#heat-clip)";
  if (filter === "all") return;
  for (const [i, r] of run.report.regions.entries()) {
    if (finding(i)?.category !== filter) continue;
    const box = document.createElementNS(svgNS, "rect");
    box.setAttribute("x", r.x / run.width);
    box.setAttribute("y", r.y / run.height);
    box.setAttribute("width", r.w / run.width);
    box.setAttribute("height", r.h / run.height);
    heatClip.append(box);
  }
}
function updateFilter(next) {
  filter = next;
  filterHeat();
  if (
    !$("inspect").hidden &&
    filter !== "all" &&
    finding(focused)?.category !== filter
  )
    inspect(null);
  for (const b of all("#review-filters button"))
    b.setAttribute("aria-pressed", b.dataset.category === filter);
  const buttons = all("#regions button");
  for (const b of buttons)
    b.hidden = filter !== "all" && b.dataset.category !== filter;
  stepControls();
  const visible = buttons.filter((b) => !b.hidden).length;
  $("count").textContent =
    filter !== "all"
      ? categories[filter] + " " + visible + "곳"
      : buttons.length === 20
        ? "차이가 큰 영역 20곳"
        : "차이 영역 " + buttons.length + "곳";
}
function reviewPanel(state = "idle", error = "") {
  const { ai, review, report } = run;
  const visible = !!(ai || review) && report.regions.length > 0;
  shown("review", visible);
  if (!visible) return;
  const button = $("review-run"),
    status = $("review-status"),
    group = $("review-filters");
  const waiting = state === "waiting";
  button.hidden = !!review || !ai?.ready;
  button.disabled = waiting;
  button.innerHTML = waiting
    ? icon("LoaderCircle") + "분석 중"
    : error
      ? "다시 분석"
      : "AI로 분석";
  status.classList.toggle("error", !!error);
  status.title = review?.model || ai?.model || "";
  group.hidden = !review;
  group.replaceChildren();
  if (!review) {
    status.textContent =
      error ||
      (waiting
        ? "이 Mac에서 분석하고 있어요. 다른 영역도 계속 볼 수 있어요."
        : ai.ready
          ? "바뀐 데이터와 디자인 차이를 구분하고 수정 방법을 제안해요."
          : ai.message || "로컬 AI를 사용할 수 없어요.");
    return;
  }
  const counts = { all: report.regions.length };
  for (const item of review.items)
    counts[item.category] = (counts[item.category] || 0) + 1;
  const hasModel = review.items.some((item) => item.source === "qwen");
  status.textContent = [
    hasModel ? review.model.split(" · ")[0] : "이미지 측정",
    Number.isFinite(review.elapsedMs)
      ? review.elapsedMs < 100
        ? "0.1초 미만"
        : (review.elapsedMs / 1000).toFixed(1) + "초"
      : "",
    report.regions.length === 20 ? "상위 20곳" : "",
  ]
    .filter(Boolean)
    .join(" · ");
  for (const [category, label] of Object.entries({
    all: "전체",
    ...categories,
  })) {
    if (!counts[category]) continue;
    const b = document.createElement("button");
    b.dataset.category = category;
    b.setAttribute("aria-controls", "regions visual");
    b.innerHTML = label + " <b>" + counts[category] + "</b>";
    b.onclick = () => {
      updateFilter(category);
      if (category !== "all") view("diff");
      else guide();
    };
    group.append(b);
  }
}
$("review-run").onclick = async () => {
  const current = run;
  if (
    !current?.ai?.ready ||
    current.review ||
    $("review-run").disabled ||
    !current.report.regions.length
  )
    return;
  reviewPanel("waiting");
  try {
    const review = await request(api + "/" + current.id + "/review", {
      revision: current.revision,
    });
    // Capturing or changing a mask replaces the run, even if its id is unchanged.
    if (run !== current) return;
    if (!Array.isArray(review.items) || !review.items.length)
      throw Error("분석 결과를 읽지 못했어요. 다시 시도해 주세요.");
    current.review = review;
    reviewPanel();
    regions();
    guide();
    if (focused >= 0) selectRegion(focused);
  } catch (error) {
    if (run === current) reviewPanel("error", error.message);
  }
};
function showFinding(index) {
  const item = finding(index);
  const detail = $("inspect").querySelector(".review-detail");
  if (!item || !detail) return;
  detail.dataset.category = item.category;
  detail.innerHTML =
    '<div class="line"><b class="review-tag">' +
    escape(categories[item.category]) +
    "</b><small>" +
    (item.source === "qwen" ? "AI + 화면 측정" : "이미지 측정") +
    "</small></div>" +
    "<strong>" +
    escape(item.title) +
    '</strong><p class="reason">' +
    escape(item.reason) +
    "</p>" +
    (item.css
      ? '<p class="css-values">' +
        (item.targetRegion ? escape(String(item.targetRegion)) + "번 영역 " : "") +
        "구현 CSS<code>" +
        escape(item.css) +
        "</code></p>"
      : "") +
    (item.patch
      ? '<p class="css-values">' +
        (item.targetRegion ? escape(String(item.targetRegion)) + "번 영역 " : "") +
        "비교용 제안<code>" +
        escape(item.patch.property + ": " + item.patch.value) +
        "</code></p>"
      : "") +
    (item.suggestion
      ? '<p class="suggestion"><b>' +
        (item.category === "design" ? "수정 제안" : "확인 방법") +
        "</b>" +
        escape(item.suggestion) +
        "</p>"
      : "");
}
function stepControls() {
  const controls = $("steps");
  if (!controls) return;
  const order = all("#regions button:not([hidden])").map(
    (b) => Number(b.dataset.region) - 1,
  );
  controls.hidden = !run.review || focused < 0 || order.length < 2;
  if (controls.hidden) return;
  const i = order.indexOf(focused);
  controls.replaceChildren();
  for (const [dir, label, chevron] of [
    [-1, "이전", "ChevronLeft"],
    [1, "다음", "ChevronRight"],
  ]) {
    const button = document.createElement("button");
    button.setAttribute("aria-label", label + " 차이 영역");
    button.innerHTML = icon(chevron);
    button.onclick = () => {
      const index = order[(i + dir + order.length) % order.length];
      selectRegion(index);
      $("steps")
        .querySelector(dir === 1 ? "button:last-child" : "button:first-child")
        .focus({ preventScroll: true });
    };
    controls.append(button);
  }
}
function selectRegion(index) {
  if (filter !== "all" && finding(index)?.category !== filter) return;
  view("diff");
  inspect(run.report.regions[index], null, index);
}
function inspect(r, element = null, index = -1, from = -1) {
  if (r && mode === "swipe") view("diff");
  if (
    run &&
    new URLSearchParams(location.search).get("run") === String(run.id)
  ) {
    const address = new URL(location.href);
    if (index >= 0) address.searchParams.set("region", index + 1);
    else address.searchParams.delete("region");
    if (address.href !== location.href) history.replaceState(null, "", address);
  }
  focused = index;
  const pane = $("inspect");
  for (const [i, b] of all("#regions button").entries())
    b.setAttribute("aria-pressed", i === index);
  shown("inspect", !!r);
  shown("outline", !!r);
  if (!r) {
    pane.replaceChildren();
    return;
  }
  box($("outline"), r);
  const tag = element
    ? elementName(element)
    : finding(index)?.subject || "차이 영역 " + (index + 1);
  const props = [
    ["위치", r.x + ", " + r.y],
    ["크기", r.w + " × " + r.h + " px"],
  ];
  if (element) {
    props.push(
      ["요소", element.tag],
      [
        "글자",
        element.fontSize +
          " / " +
          element.lineHeight +
          " · " +
          element.fontWeight,
      ],
      ["안쪽 여백", element.padding],
      ["간격", element.gap],
      ["모서리", element.radius],
      ["글자색", element.color],
      ["배경색", element.background],
    );
  } else props.push(["다른 픽셀", count(r.changedPixels) + "개"]);
  const center = element ? null : candidate(r.x + r.w / 2, r.y + r.h / 2);
  pane.innerHTML =
    '<div class="line"><h2>' +
    escape(tag) +
    '</h2><div id="steps" hidden></div><button class="icon" aria-label="선택 해제">' +
    icon("X") +
    "</button></div>" +
    '<div class="crops"></div><article class="review-detail"></article><dl>' +
    props
      .map(([k, v]) => "<dt>" + k + "</dt><dd>" + escape(v) + "</dd>")
      .join("") +
    "</dl>" +
    (element ? "<p>구현 화면에서 측정한 CSS입니다.</p>" : "") +
    (from >= 0
      ? '<button class="css-detail">' +
        icon("ArrowLeft") +
        "차이 영역 " +
        (from + 1) +
        "</button>"
      : "") +
    (center ? '<button class="css-detail">중앙 요소 CSS 보기</button>' : "") +
    '<button class="exclude">' +
    icon("Crop") +
    "이 영역 제외</button>";
  magnify(pane.querySelector(".crops"), r);
  if (index >= 0) {
    stepControls();
    showFinding(index);
  }
  pane.querySelector(".icon").onclick = () => {
    inspect(null);
    if (index >= 0) all("#regions button")[index]?.focus();
  };
  if (center)
    pane.querySelector(".css-detail").onclick = () =>
      inspect(center, center, -1, index);
  if (from >= 0)
    pane.querySelector(".css-detail").onclick = () => selectRegion(from);
  pane.querySelector(".exclude").onclick = () => mask(r);
  centerSelection();
  if (innerWidth > 920) {
    const anchor =
      !run.review && !$("review").hidden && index >= 0 ? $("review") : pane;
    pane.parentElement.scrollTop =
      anchor.offsetTop - pane.parentElement.offsetTop;
  } else pane.scrollIntoView({ block: "nearest" });
}
live.onclick = (e) => {
  if (drawing || busy || mode === "swipe") return;
  const { x, y } = point(e);
  if (run.review && mode === "diff") {
    // Overlapping boxes can include a smaller, more specific change.
    let hit = -1,
      area = Infinity;
    for (const [i, r] of run.report.regions.entries()) {
      if (
        x >= r.x &&
        x < r.x + r.w &&
        y >= r.y &&
        y < r.y + r.h &&
        r.w * r.h < area
      ) {
        hit = i;
        area = r.w * r.h;
      }
    }
    if (hit >= 0) return selectRegion(hit);
  }
  if (!run.url) return;
  const el = candidate(x, y);
  inspect(el, el);
  if (!el)
    notice("측정된 요소가 없는 곳이에요. 글자나 버튼을 선택해 주세요.", true);
};
function showMasks() {
  const masks = run.settings.masks;
  $("markers").replaceChildren(
    ...masks.map((r) => {
      const item = document.createElement("span");
      item.className = "masked";
      box(item, r);
      return item;
    }),
  );
  shown("ignored", masks.length);
  $("ignored").innerHTML =
    "<h2>제외한 영역 " +
    masks.length +
    "개</h2>" +
    masks
      .map(
        (r, i) =>
          '<div class="line"><span>' +
          (i + 1) +
          ". " +
          r.w +
          " × " +
          r.h +
          " px · (" +
          r.x +
          ", " +
          r.y +
          ')</span><button aria-label="' +
          (i + 1) +
          '번 영역 복원">복원</button></div>',
      )
      .join("");
  all("#ignored button").forEach((b, i) => {
    b.onclick = () => adjust({ masks: masks.filter((_, k) => k !== i) });
  });
}
function regions() {
  const { regions: areas, changedPixels } = run.report;
  $("regions").replaceChildren(
    ...areas.map((r, i) => {
      const b = document.createElement("button");
      const item = finding(i);
      b.dataset.region = String(i + 1);
      b.setAttribute("aria-controls", "inspect");
      b.setAttribute("aria-pressed", focused === i);
      if (item) b.dataset.category = item.category;
      const el = candidate(r.x + r.w / 2, r.y + r.h / 2);
      const label =
        el && el.w * el.h < run.width * run.height * 0.15 && el.label
          ? elementName(el)
          : "영역 " + (i + 1);
      b.innerHTML =
        "<small>" +
        String(i + 1).padStart(2, "0") +
        "</small><span><strong>" +
        escape(item?.subject || item?.title || label) +
        "</strong><small>" +
        (item
          ? '<b class="review-tag">' +
            escape(categories[item.category]) +
            "</b>" +
            (item.aspect ? " · " + escape(item.aspect) : "")
          : r.w + " × " + r.h + " px") +
        "</small></span><small>" +
        count(r.changedPixels) +
        " px</small>";
      b.onclick = () => {
        if (focused === i) return inspect(null);
        selectRegion(i);
      };
      return b;
    }),
  );
  updateFilter(filter);
  if (!areas.length)
    $("regions").innerHTML =
      "<p>" +
      (changedPixels
        ? "작은 차이는 차이 강조에서 확인하세요."
        : "현재 기준에서 다른 픽셀이 없어요.") +
      "</p>";
}
function layout() {
  const { details: d, report: r } = run;
  const messages = [];
  if (d.blocked)
    messages.push(
      "외부 연결 또는 쓰기 요청 " +
        d.blocked +
        "건이 차단됐어요. 일부 데이터가 비어 있을 수 있습니다.",
    );
  if (d.unstable.length)
    messages.push(
      "캡처 중 " +
        d.unstable.length +
        "곳이 변했어요. 움직이는 부분은 영역 제외로 가릴 수 있어요.",
    );
  if (r.alignedHeight !== run.height)
    messages.push(
      "위에서 " +
        r.overlapHeight +
        "px까지만 비교했어요. 하단 " +
        Math.abs(r.alignedHeight - run.height) +
        "px는 두 화면이 겹치지 않아요.",
    );
  if (r.referenceWidth !== run.width)
    messages.push(
      "레퍼런스 너비를 " +
        r.referenceWidth +
        "px에서 " +
        run.width +
        "px로 조정했어요. 글자와 배치가 달라질 수 있습니다.",
    );
  $("warnings").textContent = messages.join(" ");
  shown("warnings", messages.length);
  if (d.blocked) {
    const b = document.createElement("button");
    b.textContent = "이미지로 비교";
    b.onclick = () => {
      setup(screen(run.screen), true);
      changeSource("file");
    };
    $("warnings").append(b);
  }
  $("layout").replaceChildren();
  if (!run.url) return;
  const issue = d.overflowX || d.overflow.length;
  $("layout").innerHTML =
    '<h2 class="' +
    (issue ? "warn" : "") +
    '">' +
    icon(issue ? "CircleAlert" : "CircleCheck") +
    (d.overflowX
      ? "가로 넘침 " + d.overflowX + "px"
      : issue
        ? "화면 밖 요소 확인"
        : "가로 넘침 없음") +
    "</h2>" +
    "<p>화면 너비 " +
    run.width +
    "px · 요소 " +
    d.elements.length +
    "개 측정</p>";
  for (const el of d.overflow.slice(0, 5)) {
    const p = document.createElement("p");
    p.textContent = el.label + " · " + el.excess + "px 벗어남";
    $("layout").append(p);
  }
}
async function display(id) {
  const next = await request(api + "/" + id);
  const item = screen(next.screen);
  if (!item) throw Error("레퍼런스를 찾지 못했어요. 목록을 새로고침하세요.");
  const files = {
    "ref-image": "/media/" + next.screen + "/image",
    "live-image": api + "/" + id + "/image",
    heat: api + "/" + id + "/overlay?v=" + next.revision,
  };
  const newFrame =
    !run ||
    run.screen !== next.screen ||
    run.width !== next.width ||
    run.height !== next.height;
  if (newFrame) {
    mode = next.width / next.height > 1.25 ? "swipe" : "pair";
    zoom = false;
    $("divider").value = 50;
  }
  run = next;
  filter = "all";
  const r = run.report;
  for (const [key, src] of Object.entries(files)) {
    $(key).onerror = () =>
      notice("이미지를 불러오지 못했어요. 기록을 다시 열어 주세요.", true);
    if ($(key).getAttribute("src") !== src) $(key).src = src;
  }
  $("ref-image").style.height = (100 * r.alignedHeight) / run.height + "%";
  $("outside").style.top = (100 * r.overlapHeight) / run.height + "%";
  shown("outside", r.overlapHeight < run.height);
  document.title = item.title + " · 구현 비교 · Framepick";
  $("title").textContent = item.title;
  $("title").href = "/?screen=" + item.id;
  $("source").textContent =
    (run.url || "직접 올린 이미지") + " · " + time(run.created);
  $("source").title = $("source").textContent;
  $("save").href = files["live-image"];
  shown("again", run.url);
  $("level").textContent = "기준 " + run.settings.threshold;
  $("percent").textContent = pct(r.changePercent);
  $("total").textContent =
    count(r.comparedPixels) +
    "개 중 " +
    count(r.changedPixels) +
    "개" +
    (r.maskedPixels ? " · " + count(r.maskedPixels) + "개 제외" : "");
  shown("prior", !!run.prior);
  if (run.prior) {
    const diff = r.changePercent - run.prior.changePercent;
    $("prior").textContent =
      "직전 " +
      pct(run.prior.changePercent) +
      " · " +
      (Math.abs(diff) < 0.005
        ? "변화 없음"
        : (diff > 0 ? "+" : "") + diff.toFixed(2) + "%p") +
      " ↗";
  }
  shown("work", true);
  shown("start", false);
  if (newFrame) {
    // Long phone screenshots shrink to unreadable thumbnails on a wide monitor.
    zoom =
      next.height > 3 * next.width && next.width * 2 + 54 <= pan.clientWidth;
    pan.scrollTo(0, 0);
    $("inspect").parentElement.scrollTop = 0;
  }
  $("divider").oninput();
  inspect(null);
  showMasks();
  layout();
  reviewPanel();
  regions();
  view(mode);
}
async function init() {
  const params = new URLSearchParams(location.search);
  try {
    await loadLibrary();
    records = await request(api);
    $("new").disabled = $("history").disabled = false;
    if (params.has("screen")) {
      const item = screen(Number(params.get("screen")));
      shown("start", true);
      setup(item);
      if (!item)
        $("setup-error").textContent =
          "선택한 화면을 찾지 못했어요. 다른 화면을 골라 주세요.";
    } else if (params.has("run")) {
      const id = Number(params.get("run"));
      if (!records.some((r) => r.id === id))
        throw Error("비교 기록을 찾지 못했어요. 다른 기록을 열어 주세요.");
      await display(id);
      const region = Number(params.get("region"));
      if (Number.isInteger(region) && region > 0)
        all("#regions button")[region - 1]?.click();
    } else if (records.length) {
      history.replaceState(null, "", "?run=" + records[0].id);
      await display(records[0].id);
    } else shown("start", true);
  } catch (error) {
    shown("start", true);
    notice(error.message, true);
  }
}
init();
