(function () {
  "use strict";

  // All page text must cross this boundary. Only validated colors and bounded
  // numbers are passed to the generated stylesheet and SVG attributes.
  const escape = (value) =>
    String(value ?? "").replace(
      /[&<>"']/g,
      (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch],
    );
  const clean = (value) =>
    String(value ?? "")
      .replace(/[\x00-\x1F\u202A-\u202E\u2066-\u2069]/g, " ")
      .replace(/\s+/g, " ")
      .replace(/^[✓•=+●©"·\s]+|[✓•©\s]+$/g, "")
      .trim()
      .slice(0, 120);
  const bodyText = (value) =>
    /[가-힣a-z]{2}/i.test(value) &&
    !/https?:|@|www\.|(?:\d+\.){3}\d+|^\d+[/:-]|월\s*\d+\s*일/i.test(value);
  const short = (v, n) => (v.length > n ? v.slice(0, n - 1) + "…" : v);
  const rgb = (c) => [1, 3, 5].map((i) => parseInt(c.slice(i, i + 2), 16));
  const mix = (a, b, t) => {
    const x = rgb(a),
      y = rgb(b);
    return (
      "#" +
      x
        .map((v, i) =>
          Math.round(v * (1 - t) + y[i] * t)
            .toString(16)
            .padStart(2, "0"),
        )
        .join("")
    );
  };
  function luminance(c) {
    const [r, g, b] = rgb(c).map((v) => (v < 11 ? v / 3294.6 : ((v / 255 + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  const contrast = (a, b) =>
    (Math.max(luminance(a), luminance(b)) + 0.05) / (Math.min(luminance(a), luminance(b)) + 0.05);
  function readable(color, bg, fg) {
    for (let i = 0; i <= 10; i++) {
      const value = mix(color, fg, i / 10);
      if (contrast(value, bg) >= 4.6) return value;
    }
    return fg;
  }
  function theme(colors, dark) {
    const wash = dark ? "#111418" : "#fafafa";
    const paper = dark ? "#20232a" : "#ffffff";
    const source = colors[0] || wash;
    const ink = dark ? "#fafbfc" : "#181a20";
    const page = mix(wash, source, 0.16),
      panel = mix(paper, source, 0.05);
    const saturation = (c) => Math.max(...rgb(c)) - Math.min(...rgb(c));
    const main = [...colors].sort((a, b) => saturation(b) - saturation(a))[0];
    const seed = main && saturation(main) > 18 ? main : dark ? "#8bd9cc" : "#006858";
    const accent = readable(readable(seed, page, ink), panel, ink);
    return [
      ["page", page],
      ["panel", panel],
      ["ink", ink],
      ["accent", accent],
      ["sub", readable(mix(page, ink, 0.58), page, ink)],
      ["line", mix(panel, ink, 0.14)],
      ["wash", mix(panel, accent, 0.09)],
      ["on-accent", contrast(accent, "#ffffff") > 4.5 ? "#ffffff" : "#080b0f"],
      ...colors.map((c, i) => ["source-" + (i + 1), c]),
    ]
      .map(([k, c]) => `--${k}:${c}`)
      .join(";");
  }

  const arrow =
    '<svg width="18" height="18" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><path d="M3 9h11M9 4l5 5-5 5"/></svg>';
  const loupe =
    '<svg width="17" height="17" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" aria-hidden="true"><circle cx="8" cy="8" r="5.5"/><path d="m12 12 4 4"/></svg>';
  const primary = (label) => `<span class="action">${escape(label)}${arrow}</span>`;
  const intro = (kicker, title, detail = "") =>
    `<div class="intro"><small>${escape(kicker)}</small><h1>${escape(title)}</h1>${detail ? `<p>${escape(detail)}</p>` : ""}</div>`;
  const rows = (items, style = "") =>
    items
      .map(
        (s, i) =>
          `<div class="row"><span class="index">${String(i + 1).padStart(2, "0")}</span><b>${escape(s)}</b>${style === "toggle" ? '<span class="switch"></span>' : arrow}</div>`,
      )
      .join("");
  const search = (text) => `<div class="search">${loupe}${escape(text)}</div>`;

  function extract(item) {
    const report = item.report || {};
    const raw =
      Array.isArray(report.regions) && report.regions.length
        ? report.regions
        : String(report.text || "")
            .split(/\n/)
            .map((text) => ({ text }));
    const regions = raw
      .slice(0, 300)
      .map((r) => ({ text: clean(r?.text), x: +r?.x || 0, y: +r?.y || 0, h: +r?.h || 0 }));
    const ordered = regions.filter((r) => bodyText(r.text)).sort((a, b) => b.h - a.h);
    const heading = /^(?:설정|로그인|회원가입|settings|sign in|log in|dashboard|.*목록|.*대시보드)$/i;
    const brand = ordered.find(
      (r) =>
        r.x < 0.14 &&
        r.y < 0.09 &&
        r.text.length < 22 &&
        r.h > 0 &&
        !heading.test(r.text) &&
        !ordered.some((other) => other.y < r.y && heading.test(other.text)),
    );
    const titleRow = ordered.find((r) => r !== brand && r.y < 0.38 && r.text.length < 58) || ordered[0];
    const title = titleRow?.text.replace(/[©|].*$/, "").trim() || clean(item.title) || "새 화면";
    const words = [...new Set(ordered.filter((r) => r !== titleRow && r !== brand).map((r) => r.text))];
    const body = words.filter(
      (s) => s.length >= 5 && !/^\d\s|^[A-Z]\s|^\w+\s+\d+\s*ms|^(\d|\.)/.test(s),
    );
    const labels = [
      ...new Set(
        words
          .filter((s) => s.length < 18 && !/[#@<>{}™©]/.test(s))
          .map((s) => s.replace(/^(?:[A-Z]|\d)\s+(?=[가-힣])|\s+%$/g, "").trim()),
      ),
    ];
    const first = (pattern, fallback) => regions.find((r) => pattern.test(r.text))?.text || fallback;
    const identity = brand?.text || short(clean(item.title), 22);
    return {
      title,
      regions,
      words,
      body,
      labels,
      first,
      brand: identity && identity !== title ? identity : "Framepick",
    };
  }

  function board({ regions, title, first }) {
    const stages = regions
      .filter((r) =>
        /^(할\s?일|진행\s?중|완료|검토\s?중|대기|to do|in progress|done|review)(\s*\d+)?$/i.test(r.text),
      )
      .sort((a, b) => a.x - b.x)
      .slice(0, 4);
    if (stages.length < 2 || stages.at(-1).x - stages[0].x < 0.18) return "";
    const groups = stages.map((stage, i) => {
      const tasks = regions
        .filter(
          (r) =>
            r.y > stage.y + 0.018 && r.x >= stage.x - 0.025 && r.x < (stages[i + 1]?.x ?? 1) - 0.025,
        )
        .filter((r) => bodyText(r.text) && !/추가$|^([₩#]|[a-zA-Z]\s)|오늘|내일/.test(r.text))
        .sort((a, b) => a.y - b.y);
      const entries = tasks.filter((r) => r.text.length >= 6).slice(0, 5);
      const shownCount = Number(stage.text.match(/\d+$/)?.[0]) || 0;
      const missing =
        shownCount > entries.length ? '<small class="omitted">화면에 보이는 작업만 표시</small>' : "";
      return `<section><h2><i></i>${escape(stage.text)}</h2>${entries
        .map((task) => {
          const before = tasks[tasks.indexOf(task) - 1];
          const label =
            before && before.text.length < 6 && task.y - before.y < 0.09
              ? `<small>${escape(before.text)}</small>`
              : "";
          return `<article>${label}<b>${escape(task.text)}</b></article>`;
        })
        .join("")}${missing}<div class="more">＋ 작업 추가</div></section>`;
    });
    const detail = first(/%\s*작업|(?:개|건)\s*중\s*\d+/, "");
    return `${intro("Board", title, detail)}<div class="tools">${search("작업 검색")}${primary("작업 추가")}</div><div class="board" style="--cols:${groups.length}">${groups.join("")}</div>`;
  }

  function dashboard({ title, regions, body, labels }) {
    const sets = new Map();
    for (const { text, x, y } of regions) {
      const m = text.match(
        /^([$₩€])?\s*((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\s*\d+)?)\s*(ms|%|초|분|건|원|명|회|MB|KB|GB)?$/i,
      );
      if (!m || Boolean(m[1]) === Boolean(m[3])) continue;
      const val = Number(m[2].replace(/[\s,]/g, ""));
      if (!Number.isFinite(val)) continue;
      const key = m[1] || m[3];
      if (!sets.has(key)) sets.set(key, []);
      sets.get(key).push({ x, y, val });
    }
    // Different tables or axes can share units. Only compare nearby cells in
    // the same visual column, preferring the longest contiguous run.
    let unit = "",
      data = [];
    for (const [name, items] of sets) {
      for (const origin of items) {
        const column = items
          .filter((r) => Math.abs(r.x - origin.x) < 0.025 && r.y >= origin.y)
          .sort((a, b) => a.y - b.y);
        const values = [column[0].val];
        for (let i = 1; i < column.length; i++) {
          const gap = column[i].y - column[i - 1].y;
          if (gap > 0.17 || gap < 0.006) break;
          values.push(column[i].val);
        }
        if (Math.min(values.length, 8) > data.length) {
          unit = name;
          data = values.slice(0, 8);
        }
      }
    }
    const high = Math.max(0, ...data),
      low = Math.min(...data);
    const label = (v) => v.toLocaleString("ko-KR", { maximumFractionDigits: 4 });
    const horizontal = data.length > 5 || data.some((v) => label(v).length > 4);
    const bars = data
      .map(
        (v, i) =>
          `<div class="bar" style="--size:${Math.max(1, (v / Math.max(high, 0.00001)) * 90).toFixed(3)}%"><strong>${label(v)}</strong><em>${i + 1}</em></div>`,
      )
      .join("");
    const primaryRows = body.filter((s) => s.length > 12);
    const list = primaryRows.length > 1 ? primaryRows : body.length ? body : labels;
    const chart =
      data.length > 1
        ? `<section class="panel"><div class="caption"><h2>${unit === "ms" ? "소요 시간" : "측정값"} <small>(${escape(unit)})</small></h2><span>같은 열 · 위에서 아래로</span></div><div class="number">${low === high ? label(high) : label(low) + "–" + label(high)} <small>${escape(unit)}</small></div><div class="chart${horizontal ? " horizontal" : ""}" role="img" aria-label="${data.map((v) => label(v) + escape(unit)).join(", ")}">${bars}</div></section>`
        : "";
    const right = labels.filter((s) => !list.slice(0, 4).includes(s)).slice(0, 5);
    const sidebar = right.length
      ? `<section class="panel"><h2>바로가기</h2>${rows(right)}</section>`
      : "";
    return `${intro("Overview", title)}<div class="split"><div class="flow">${chart}<section class="panel"><h2>주요 항목</h2>${rows(list.slice(0, 4)) || search("항목 검색")}</section></div>${sidebar}</div>`;
  }

  const styles = `
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--page);color:var(--ink);font:15px/1.6 -apple-system,BlinkMacSystemFont,"Pretendard","Apple SD Gothic Neo","Malgun Gothic",sans-serif;word-break:keep-all;overflow-wrap:anywhere;letter-spacing:-.018em}
header{background:var(--panel);border-bottom:1px solid var(--line)}
nav,main,footer{width:min(1160px,90%);margin:auto}
nav,.tools,.row,.action,.brand,.search,h2,footer,.chips,.caption{display:flex;align-items:center;gap:12px}
nav,.tools,footer,.caption{justify-content:space-between}
nav,footer{min-height:72px;padding:14px 0}
.brand{font-size:19px;line-height:1.2;font-weight:750;letter-spacing:-.04em}
.mark{width:24px;height:24px;flex:none;background:var(--accent);border-radius:5px 14px 5px 14px;transform:rotate(-10deg)}
.section{color:var(--sub);flex:none;font-size:14px;font-weight:600}
main{padding:clamp(26px,5vw,60px) 0 64px;min-height:calc(100vh - 145px)}
.intro{max-width:780px;margin-bottom:32px}
small,.index,footer,.caption span,.bar em{font-size:13px;font-weight:550;color:var(--sub)}
.intro small{text-transform:uppercase;letter-spacing:.14em;color:var(--accent);font:700 12px/1.5 ui-monospace,monospace}
h1,h2,p{margin:0}
h1{font-size:clamp(28px,3.5vw,48px);letter-spacing:-.052em;line-height:1.22;margin-top:8px;font-weight:740}
h2{font-size:18px;letter-spacing:-.03em;line-height:1.4}
p{margin-top:14px;color:var(--sub);font-size:16px}
.tools,.caption{flex-wrap:wrap}.tools{margin-bottom:28px}.omitted{display:block;text-align:center;margin-top:10px}
.action,.search,.field{min-height:46px;padding:10px 16px;border-radius:10px}
.action{display:inline-flex;justify-content:center;gap:16px;color:var(--on-accent);background:var(--accent);font-weight:650}
.search,.field{border:1px solid var(--line);background:var(--panel);color:var(--sub);font-weight:450}
.search{flex:1;max-width:350px;min-width:140px}
.split{display:grid;grid-template-columns:minmax(0,1.9fr) minmax(0,1fr);gap:22px;align-items:start}
.flow{display:grid;gap:22px}
.panel,.board article{padding:clamp(16px,2.6vw,30px);border:1px solid var(--line);border-radius:16px;background:var(--panel)}
.panel h2:first-child{margin-bottom:8px}
.row{min-height:56px;padding:13px 0;gap:15px;line-height:1.4}
.row+.row{border-top:1px solid var(--line)}
.row b{flex:1;font-weight:540}
.row svg,.index{flex:none;color:var(--sub)}
.index{font-family:ui-monospace,monospace;font-variant-numeric:tabular-nums}
.board{display:grid;grid-template-columns:repeat(var(--cols),minmax(0,1fr));gap:18px;align-items:start}
.board h2{font-size:16px;padding:0 4px 14px}
i{display:block;width:9px;height:9px;border-radius:50%;background:var(--accent);flex:none}
.board section:first-child i{background:var(--sub)}
.board section:nth-child(3) i{background:none;border:2px solid var(--accent)}
.board article{margin-bottom:12px;padding:18px;border-radius:12px}
.board article b{display:block;line-height:1.55;font-weight:610}
.board article small{display:block;color:var(--accent);margin-bottom:6px}
.more{padding:12px;text-align:center;color:var(--sub);font-weight:580}
.number{font-size:32px;font-weight:700;letter-spacing:-.04em}
.number small{letter-spacing:0}
.chart{height:146px;display:flex;gap:3%;align-items:end;border-bottom:1px solid var(--line);background:repeating-linear-gradient(0deg,transparent,transparent 31px,var(--line) 31px,var(--line) 32px);padding:0 2%;margin:26px 0 28px;justify-content:center}
.bar{flex:1;max-width:50px;height:var(--size);background:var(--accent);border-radius:5px 5px 0 0;position:relative}
.bar strong{position:absolute;bottom:calc(100% + 4px);width:100%;text-align:center;letter-spacing:0;font-size:12px;line-height:1.1;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.bar em{position:absolute;top:calc(100% + 5px);width:100%;text-align:center;font-weight:480;font-style:normal;font-size:12px}
.chart.horizontal{display:grid;gap:8px;height:auto;background:none;align-items:stretch;padding:0 0 18px;margin-bottom:0}
.horizontal .bar{display:flex;align-items:center;gap:10px;height:auto;min-height:25px;max-width:none;background:none}
.horizontal .bar:before{content:"";order:-1;background:var(--accent);width:calc(var(--size)*.48);height:9px;border-radius:4px;flex:none}
.horizontal .bar em,.horizontal .bar strong{position:static;width:auto;overflow-wrap:anywhere;white-space:normal;overflow:visible}
.horizontal .bar em{order:-2;flex:none;width:14px}
.horizontal .bar strong{margin-left:auto;text-align:right}
.hero{display:grid;grid-template-columns:1fr 1fr;align-items:center;gap:9%;min-height:56vh;margin-bottom:28px}
.hero h1{font-size:clamp(36px,5.3vw,68px)}
.art{margin:auto;width:100%;max-width:480px}
.art svg{width:100%;display:block}
.hero h2{margin-bottom:28px;font-size:26px}
label,.field{display:block}
label{font-weight:620;margin:20px 0}
.field{margin-top:7px}
.body{min-height:200px}
.editor{max-width:740px;margin:auto}
.form{width:100%;max-width:450px;margin:auto}
.form h1{font-size:34px}
.form .action{width:100%}
.form p{text-align:center;font-size:14px}
.switch{width:38px;background:var(--line);padding:3px;border-radius:20px;flex:none}
.switch:after{content:"";display:block;border-radius:50%;width:16px;height:16px;background:var(--panel)}
.days{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));align-items:center;text-align:center;gap:6px 0}
.days span,.days small{padding:12px 0}
.days span:nth-child(7n+1){color:var(--accent);font-weight:650}
footer{border-top:1px solid var(--line)}
.chips{gap:4px;flex:none}
.chips i{width:16px;height:16px;border:1px solid var(--line)}
@media(max-width:900px){.board{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:740px){
.split,.hero{grid-template-columns:1fr;gap:24px}
.art{max-width:300px}
.hero .form+.art{display:none}
.hero{min-height:auto}
.intro{margin-bottom:24px}
nav{min-height:62px}
main{min-height:calc(100vh - 135px)}
}
@media(max-width:520px){
.board{grid-template-columns:1fr;gap:24px}
.board article{padding:14px}
.action,.search{font-size:14px;gap:8px;padding:10px 12px}
.days span,.days small{padding:8px 0}
footer{flex-wrap:wrap}
}
`;
  const artwork = `<div class="art" aria-hidden="true"><svg viewBox="0 0 400 360" fill="none">
    <path d="M335 336C389 293 388 171 332 104 287 50 184 9 98 40 25 66-5 161 28 236 67 323 203 363 335 336Z" fill="var(--wash)"/>
    <g transform="rotate(-28 200 180)" stroke="var(--accent)" stroke-width="2">
    ${Array.from({ length: 13 }, (_, i) => `<ellipse cx="${156 + i * 6}" cy="${120 + i * 10}" rx="${132 - i * 3}" ry="${51 + i * 2}" fill="${i === 0 ? "var(--accent)" : "none"}"/>`).join("")}
    </g><circle cx="334" cy="260" r="26" fill="var(--accent)"/><circle cx="85" cy="93" r="9" fill="var(--ink)"/></svg></div>`;

  function layout(kind, content) {
    const { title, body, labels, first } = content;
    const firstLine = body.find((t) => t.length > 14) || body[0] || "";
    const dated = first(/^\d{4}년\s*\d{1,2}월/, "");
    const list = (body.length > 1 ? body : labels).slice(0, 8);
    const label = (pattern, fallback) => short(first(pattern, fallback), 22);
    const field = (title, placeholder) =>
      `<label>${escape(title)}<span class="field">${escape(placeholder)}</span></label>`;
    switch (kind) {
      case "대시보드":
        return dashboard(content);
      case "목록":
        return (
          board(content) ||
          `${intro("Library", title)}<div class="tools">${search("목록에서 검색")}${primary("필터")}</div><section class="panel">${rows(list) || "등록된 항목이 없습니다."}</section>`
        );
      case "로그인":
        return `<div class="hero"><section class="panel form">${intro("Account", label(/^(로그인|회원가입|Sign in|Log in|Register)$/i, "로그인"))}${field(label(/^(이메일|아이디|email)$/i, "이메일"), "이메일 주소")}${field("비밀번호", "••••••••")}${primary("계속하기")}<p>${escape(label(/비밀번호 찾기|계정 찾기/i, "계정 찾기"))}</p></section>${artwork}</div>`;
      case "설정": {
        const settings = labels.filter((t) =>
          /알림|수신|설정|다크|배경|권한|연결|동기화|사용|자동|notifications|dark mode/i.test(t),
        );
        return `${intro("Preferences", title)}<div class="split"><section class="panel"><h2>환경 설정</h2>${rows(settings.length ? settings : labels.length ? labels.slice(0, 6) : ["알림", "다크 모드", "동기화"], "toggle")}</section><section class="panel"><h2>계정 관리</h2>${rows(
          labels
            .filter((t) => !settings.includes(t))
            .slice(0, 3)
            .concat(["도움말"]),
        )}</section></div>`;
      }
      case "편집":
        return `<section class="editor">${intro("Editor", title)}${field("제목", label(/제목/, "제목 입력"))}<label>내용<span class="field body">${escape(firstLine || "내용을 입력하세요")}</span></label><div class="tools"><span>임시 저장</span>${primary(label(/^저장|완료|저장하기$/, "저장"))}</div></section>`;
      case "캘린더": {
        const match = dated.match(/(\d{4})년\s*(\d{1,2})월/);
        const date = match ? new Date(+match[1], +match[2] - 1, 1) : new Date();
        const skip = date.getDay(),
          count = new Date(date.getFullYear(), date.getMonth() + 1, 0).getDate();
        const days =
          [..."일월화수목금토"].map((d) => `<small>${d}</small>`).join("") +
          Array.from(
            { length: skip + count },
            (_, i) => `<span>${i < skip ? "" : i - skip + 1}</span>`,
          ).join("");
        return `${intro("Calendar", date.toLocaleDateString("ko-KR", { year: "numeric", month: "long" }))}<div class="split"><section class="panel days">${days}</section><section class="panel"><h2>일정</h2>${rows(list.slice(0, 4)) || primary("일정 추가")}</section></div>`;
      }
      case "랜딩":
        return `<div class="hero"><section>${intro("Welcome", title, firstLine)}${primary(label(/^(시작하기|자세히 보기|무료 체험|다운로드|문의하기|get started)$/i, "자세히 보기"))}</section>${artwork}</div>`;
      case "상세": {
        const price = label(/^[\d,]+\s*원$|^[$₩]\d/, "");
        return `<div class="hero reverse">${artwork}<section>${intro("Detail", title, firstLine)}${price ? `<h2>${escape(price)}</h2>` : ""}${primary(label(/^(구매하기|장바구니 담기|공유|다운로드|링크 열기)$/, price ? "구매하기" : "공유"))}</section></div>${rows(list.filter((t) => t !== firstLine).slice(0, 3))}`;
      }
      default:
        return `<div class="hero"><section>${intro("Workspace", title, firstLine)}${list.length ? rows(list.filter((t) => t !== firstLine).slice(0, 4)) : primary("시작하기")}</section>${artwork}</div>`;
    }
  }
  window.makeProposal = function (item = {}) {
    const info = extract(item),
      report = item.report || {};
    const kind = clean(item.category || report.category || "기타");
    const rawColors = Array.isArray(item.colors) ? item.colors : report.colors;
    const colors = (Array.isArray(rawColors) ? rawColors : [])
      .filter((v) => typeof v === "string" && /^#[a-f0-9]{6}$/i.test(v))
      .slice(0, 5);
    const dark = (item.theme || report.theme) === "다크";
    const variables = theme(colors, dark);
    const findings = new Set(
      (Array.isArray(report.suggestions) ? report.suggestions : []).map((s) => s?.title),
    );
    // Map geometry checks to static CSS. OCR content never becomes a selector.
    const adjustments = [
      findings.has("작은 글자의 가독성") &&
        "body{font-size:16px} small,.index,.caption span,.bar strong,.bar em{font-size:14px}",
      findings.has("가장자리 글자 확인") &&
        "nav,main,footer{width:min(1160px,calc(100% - clamp(42px,13vw,180px)))}",
      findings.has("좁은 세로 간격") &&
        ".row{min-height:64px;line-height:1.65}.board article{margin-bottom:16px}.action,.search,.field{min-height:50px}",
      findings.has("어두운 배경의 보조 정보") &&
        "small,.index,.caption span,.bar em,.search{color:color-mix(in srgb,var(--sub),var(--ink) 20%)}",
    ]
      .filter(Boolean)
      .join("\n");
    const chips = colors.map((_, i) => `<i style="background:var(--source-${i + 1})"></i>`).join("");
    return `<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${escape(info.title)} · 디자인 시안</title>
<style>
:root{${variables}}
${styles}
${adjustments}
</style></head>
<body><header><nav><div class="brand"><span class="mark"></span>${escape(info.brand)}</div><span class="section">${escape(kind)}</span></nav></header>
<main>${layout(kind, info)}</main>
<footer><span>Framepick · 정적 시안</span><div class="chips" aria-label="원본 색상">${chips}</div></footer></body></html>`;
  };
})();
