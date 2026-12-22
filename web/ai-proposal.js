// The vision model selects the content and order, never markup or CSS.
// Keep the downloaded document independent of the viewer and its assets.
const clean = (value, limit = 160) =>
  typeof value === "string"
    ? Array.from(
        value
          .slice(0, limit * 2)
          .normalize()
          .replace(/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/g, " ")
          .replace(/\s+/g, " ")
          .trim(),
      )
        .slice(0, limit)
        .join("")
    : "";
const escape = (s) =>
  s.replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const array = (v) => (Array.isArray(v) ? v : []);
const kinds = new Set(["metrics", "list", "form", "tabs", "notice", "actions"]);

const rgb = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
function blend(a, b, t) {
  const y = rgb(b);
  return (
    "#" +
    rgb(a)
      .map((x, i) =>
        Math.round(x + (y[i] - x) * t)
          .toString(16)
          .padStart(2, "0"),
      )
      .join("")
  );
}
function lightness(c) {
  const [r, g, b] = rgb(c)
    .map((x) => x / 255)
    .map((x) => (x <= 0.04045 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
function ratio(a, b) {
  const x = lightness(a),
    y = lightness(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
function palette(image) {
  const dark = image?.theme === "다크";
  const colors = array(image?.colors)
    .slice(0, 8)
    .filter((c) => typeof c === "string" && /^#[0-9a-f]{6}$/i.test(c));
  const neutral = dark ? "#16181e" : "#fafafa";
  const source = colors[0] || neutral;
  const base = blend(
    neutral,
    source,
    dark
      ? lightness(source) < 0.07
        ? 0.65
        : 0.06
      : lightness(source) > 0.74
        ? 0.48
        : 0.04,
  );
  const ink = dark ? "#f6f7fc" : "#191b21";
  const panel = dark ? blend(base, ink, 0.045) : "#ffffff";
  const warning = blend(panel, dark ? "#f05569" : "#ee4a43", 0.08);
  const readable = (initial) => {
    for (let i = 0; i < 20; i++) {
      const c = blend(initial, ink, i / 20);
      if ([base, panel, warning].every((surface) => ratio(c, surface) >= 4.6))
        return c;
    }
    return ink;
  };
  // Dominant swatches are often white or nearly black. Prefer a chromatic
  // swatch that still resembles the capture after contrast correction.
  const chroma = (c) => Math.max(...rgb(c)) - Math.min(...rgb(c));
  const strongest = colors
    .sort((a, b) => chroma(b) - chroma(a))
    .find((c) => chroma(c) > 24);
  const accent = readable(strongest || (dark ? "#a5c9ff" : "#3554a3"));
  const tokens = {
    page: base,
    panel,
    ink,
    accent,
    inverse: ratio(accent, "#ffffff") >= 4.5 ? "#ffffff" : "#000000",
    sub: readable(blend(panel, ink, 0.61)),
    line: blend(panel, ink, 0.15),
    wash: blend(panel, accent, 0.085),
    warn: readable(dark ? "#ffa59a" : "#a52a32"),
    good: readable(dark ? "#91dcb8" : "#00653f"),
    warning,
  };
  return Object.entries(tokens)
    .map(([key, c]) => "--" + key + ":" + c)
    .join(";");
}

const arrow =
  '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M2 8h12M9 3l5 5-5 5"/></svg>';
const info =
  '<svg width="19" height="19" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M10 9v5M10 5.8v1.7"/></svg>';
const action = (text, primary = false) =>
  text
    ? `<button type="button" disabled${
        primary ? ' class="primary"' : ""
      }><span>${escape(text)}</span>${primary ? arrow : ""}</button>`
    : "";

// A metric without a value should stay a label. Inventing screen data here
// could make a static sketch look like a measured benchmark.
function status(label) {
  if (/실패|오류|실행 불가|\b(fail(ed)?|error)\b/i.test(label)) return "warn";
  if (/성공|통과|완료|\b(pass(ed)?|success|done)\b/i.test(label)) return "good";
  return "";
}
function metric(text) {
  const pair =
    text.match(/^(.{1,60}?)\s*(?:[|：]|:(?!\d{2}(?:$|\s)))\s*(.+)$/u) ||
    text.match(
      /^(.+?)\s+([+−-]?\s*[$₩€]?\d[\d,.]*(?:\s*\/\s*\d+)?\s*(?:ms|s|kb|mb|gb|%|원|건|회|명|개|분|초|시간|일|점)?)$/iu,
    );
  if (!pair) return `<div><dt>${escape(text)}</dt><dd>—</dd></div>`;
  const [, label, value] = pair;
  const fraction = /^\d{1,3}(?:\.\d+)?\s*%$/.test(value)
    ? parseFloat(value)
    : NaN;
  const progress =
    fraction >= 0 && fraction <= 100
      ? `<i aria-hidden="true" style="--fraction:${fraction}%"></i>`
      : "";
  const tone =
    /^\d[\d,.]*\s*(?:%|개|건|회)?$/.test(value) &&
    parseFloat(value.replaceAll(",", "")) > 0
      ? status(label)
      : "";
  return `<div${tone ? ' class="' + tone + '"' : ""}><dt>${escape(
    label,
  )}</dt><dd>${escape(value)}${progress}</dd></div>`;
}
function field(value) {
  const [label, hint] = value.split(/\s*[|：:]\s*/, 2);
  const icon = /검색|search/i.test(label)
    ? '<svg width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.6" viewBox="0 0 20 20" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="m12 12 6 6"/></svg>'
    : "";
  const placeholder = /비밀번호|password/i.test(label)
    ? "••••••••"
    : hint || "";
  return `<label>${escape(
    label,
  )}<span>${icon}<input type="text" autocomplete="off" disabled placeholder="${escape(
    placeholder,
  )}"></span></label>`;
}
// Allow long code identifiers to wrap at a meaningful boundary on phones.
function identifier(text) {
  return escape(text).replace(/[a-zA-Z0-9_./-]{16,}/g, (word) =>
    word.replace(/[_./-](?=[A-Za-z])/g, "$&<wbr>"),
  );
}
function listRow(text) {
  const statusSuffix = text.match(
    /^(.+?)\s*(?:\(|\[|\s[-·|]\s)(실패|통과|성공|오류|완료|passed|failed|error|done)\s*[)\]]?$/i,
  );
  if (statusSuffix) {
    const [, name, outcome] = statusSuffix;
    return `<li><span>${identifier(name)}</span><small class="${status(
      outcome,
    )}">${escape(outcome)}</small></li>`;
  }
  const record = text.match(/^([^:：]{1,18})[:：]\s+(.+)$/);
  if (record)
    return `<li class="record"><span>${escape(
      record[1],
    )}</span><strong>${identifier(record[2])}</strong></li>`;
  const [name, ...details] = text.split(/\s*\|\s*/);
  const extra = details.length
    ? `<small>${escape(details.join(" · "))}</small>`
    : "";
  return `<li><span>${identifier(name)}</span>${extra}${arrow}</li>`;
}
function render({ kind, title, items }, heading) {
  const h = title && title !== heading ? `<h2>${escape(title)}</h2>` : "";
  let body = "";
  switch (kind) {
    case "metrics":
      body = "<dl>" + items.map(metric).join("") + "</dl>";
      break;
    case "list":
      body = "<ul>" + items.map(listRow).join("") + "</ul>";
      break;
    case "form":
      body = items.map(field).join("");
      break;
    case "tabs":
      body =
        "<ul>" + items.map((s) => `<li>${escape(s)}</li>`).join("") + "</ul>";
      break;
    case "actions":
      body = "<div>" + items.map((s) => action(s)).join("") + "</div>";
      break;
    case "notice":
      body =
        info +
        "<div>" +
        h +
        items.map((text) => `<p>${escape(text)}</p>`).join("") +
        "</div>";
      break;
  }
  return `<section class="${kind}"${
    kind === "notice" && status(title) === "warn" ? ' data-alert="true"' : ""
  }>${kind === "notice" ? "" : h}${body}</section>`;
}

const style = `
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--page);color:var(--ink);font:500 15px/1.55 -apple-system,BlinkMacSystemFont,Pretendard,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;-webkit-font-smoothing:antialiased;word-break:keep-all;overflow-wrap:anywhere;letter-spacing:-.018em}
main{width:min(1040px,90%);margin:clamp(28px,5vw,64px) auto;display:grid;gap:var(--space)}
h1,h2,dl,dd,ul,p{margin:0}
ul{list-style:none;padding:0}
header,.actions>div,.tabs ul,button,li,.notice,.form span{display:flex;align-items:center}
header,.actions>div,.tabs ul{flex-wrap:wrap}
header{justify-content:space-between;gap:18px}
h1{font-size:clamp(26px,3.1vw,38px);line-height:1.25;font-weight:730;letter-spacing:-.05em;max-width:30ch;text-wrap:balance}
h2{font-size:18px;line-height:1.4;font-weight:680;letter-spacing:-.035em;margin-bottom:14px}
button,input{font:inherit;letter-spacing:inherit;color:inherit;opacity:1;background:none;border:0}
button{display:inline-flex;justify-content:center;gap:12px;max-width:100%;min-height:var(--hit);padding:10px 16px;background:var(--panel);font-weight:620;border-radius:9px;border:1px solid var(--line)}
button.primary{background:var(--accent);color:var(--inverse);border-color:transparent}
svg{flex:none}
section,.lists{display:grid;align-content:start}
.tabs ul{column-gap:clamp(15px,3vw,36px);border-bottom:1px solid var(--line)}
.tabs li{font-weight:590;color:var(--sub);padding:10px 0;min-height:var(--hit);border-bottom:2px solid transparent}
.tabs li:first-child{color:var(--accent);border-color:currentColor}
.metrics dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:12px}
.metrics dl>div{padding:clamp(16px,2.1vw,22px);background:var(--panel);border:1px solid var(--line);border-radius:13px}
dt,small{font-size:var(--small);font-weight:540;color:var(--sub)}
dd{margin-top:7px;font-size:clamp(21px,2.25vw,29px);font-variant-numeric:tabular-nums;letter-spacing:-.045em;font-weight:690;line-height:1.3}
dd i,dd i:before{display:block;border-radius:9px;height:5px}
dd i{margin-top:13px;background:var(--line)}
dd i:before{content:"";width:var(--fraction);background:var(--accent)}
.lists{gap:var(--space);grid-template-columns:repeat(auto-fit,minmax(min(290px,100%),1fr))}
.list h2{margin-bottom:6px}
.list li{gap:14px;min-height:calc(var(--hit) + 12px);padding:12px 2px;border-bottom:1px solid var(--line)}
.list li span{flex:1;text-wrap:pretty}
.list li small{max-width:48%;text-align:right}
.list li svg{color:var(--sub)}
.list li.record{display:grid;grid-template-columns:minmax(110px,20%) minmax(0,1fr);gap:12px}
.list li.record span{color:var(--sub);font-size:var(--small)}
.record strong{font-weight:590}
.warn dd,.list li small.warn,.notice[data-alert] svg{color:var(--warn)}
.good dd,.list li small.good{color:var(--good)}
.metrics .warn,.notice[data-alert]{background:var(--warning)}
.list li small:is(.good,.warn){display:inline-flex;align-items:center;gap:8px;font-weight:620}
.list li small:is(.good,.warn):before{content:"";width:7px;height:7px;background:currentColor;border-radius:50%;flex:none}
.actions>div{gap:10px}
.form label{font-weight:610}
.form label+label{margin-top:18px}
.form span{margin-top:8px;gap:10px;min-height:var(--hit);padding:10px 13px;border:1px solid var(--line);border-radius:9px;background:var(--panel);color:var(--sub)}
input{width:100%;padding:0;font-weight:450}
::placeholder{color:var(--sub);opacity:1}
.notice{gap:12px;padding:16px 20px;align-items:start;background:var(--wash);border-radius:11px}
.notice svg{margin-top:3px;color:var(--ink)}
.notice h2{font-size:16px;margin-bottom:6px}
.notice p{font-weight:440;line-height:1.65}
.notice p+p{margin-top:5px}
.editor{max-width:640px}
.account{max-width:410px}
.account h1{width:100%;text-align:center}
.account .actions>div{justify-content:center}
.account .actions button{background:none;border-color:transparent;padding:4px 8px;color:var(--sub)}
.account .actions h2{text-align:center;font-size:var(--small)}
.landing header{flex-direction:column;gap:24px;text-align:center;margin:3vw auto}
.landing h1{font-size:clamp(34px,5vw,60px)}
footer{color:var(--sub);font-size:var(--small);font-weight:450;padding-top:12px}
@media(max-width:560px){
  .metrics dl{grid-template-columns:1fr;gap:8px}
  .metrics dl>div{display:flex;align-items:center;justify-content:space-between;gap:12px;padding:14px}
  dd{text-align:right;margin-top:0;font-size:18px}
  dd i{margin-top:7px}
  header button,.actions button{flex:auto}
  .notice{padding:14px}
  .list li.record{grid-template-columns:1fr;gap:4px}
}
`;

export function makeAIProposal(v, job) {
  const result = job?.result;
  const design = result?.design;
  const heading =
    clean(design?.title, 96) || clean(result?.category, 32) || "화면 시안";
  const cta = clean(design?.cta, 72);
  const sections = [];
  for (const block of array(design?.sections).slice(0, 8)) {
    const kind = block?.kind;
    if (!kinds.has(kind)) continue;
    const title = clean(block.title, 96);
    const items = [
      ...new Set(
        array(block.items)
          .slice(0, 12)
          .map((s) => clean(s))
          .filter((s) => s && !(kind === "actions" && s === cta)),
      ),
    ];
    if (items.length) sections.push({ kind, title, items });
  }
  // Only map fixed layout decisions to styling. Never copy the model's
  // reasoning, the source image, its OCR or the user's notes to the file.
  const intent = [
    clean(result?.layout),
    ...array(result?.findings)
      .slice(0, 8)
      .map((f) => clean(f?.fix)),
  ].join(" ");
  const spacious = /간격|여백|밀도|터치|누르기|클릭|공간/.test(intent);
  const large = /가독|대비|크기|텍스트|글자|폰트|크게|확대/.test(intent);
  const hasForm = sections.some((s) => s.kind === "form");
  const mode =
    result?.category === "로그인"
      ? "account"
      : result?.category === "랜딩"
        ? "landing"
        : result?.category === "편집" ||
            (hasForm &&
              sections.every((s) => s.kind !== "metrics" && s.kind !== "list"))
          ? "editor"
          : "";
  const below = hasForm && ["account", "editor"].includes(mode);
  const button = action(cta, true);
  const blocks = sections.map((s, i) => {
    const html = render(s, heading);
    if (s.kind !== "list") return html;
    return (
      (sections[i - 1]?.kind !== "list" ? '<div class="lists">' : "") +
      html +
      (sections[i + 1]?.kind !== "list" ? "</div>" : "")
    );
  });
  if (below)
    blocks.splice(
      sections.map((s) => s.kind).lastIndexOf("form") + 1,
      0,
      button,
    );
  return `<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>${escape(heading)} · 디자인 시안</title>
<style>
:root{${palette(v)};--hit:${spacious ? 50 : 44}px;--small:${
    large ? 15 : 14
  }px;--space:${spacious ? "clamp(24px,3.8vw,38px)" : "clamp(18px,2.8vw,28px)"}}
${style}
</style>
</head>
<body>
<main class="${mode}">
<header><h1>${escape(heading)}</h1>${below ? "" : button}</header>
${
  blocks.join("\n") || "<p>표시할 화면 구성이 없습니다. 다시 분석해 주세요.</p>"
}
<footer>Framepick · 정적 시안</footer>
</main>
</body>
</html>`;
}
