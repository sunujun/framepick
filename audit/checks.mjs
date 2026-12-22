// Run inside the isolated Playwright page. Exclude input values, inline scripts and full logs.
export function inspect(mode = "page") {
  const all = (selector) => Array.from(document.querySelectorAll(selector));
  const compact = (s = "", max = 80) =>
    String(s || "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, max);
  function shown(e) {
    const b = e.getBoundingClientRect(),
      s = getComputedStyle(e);
    return (
      b.width > 0 &&
      b.height > 0 &&
      s.visibility !== "hidden" &&
      s.display !== "none" &&
      e.getAttribute("aria-hidden") !== "true"
    );
  }
  // A wrapping label's innerText includes select options. aria-labelledby
  // can point at the same label, so use one filter for evidence and Tab.
  const privateContent =
    "input,textarea,select,option,[contenteditable]:not([contenteditable=false]),script,style,template,noscript";
  function safeText(e, referenced = false) {
    if (!e || e.closest(privateContent)) return "";
    if (!e.querySelector(privateContent))
      return (referenced ? e.textContent : e.innerText) || "";
    // Skip whole option lists, even if the dropdown has thousands of entries.
    const walker = document.createTreeWalker(
      e,
      NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
      {
        acceptNode(node) {
          if (node.nodeType === Node.TEXT_NODE) return NodeFilter.FILTER_ACCEPT;
          if (
            node.matches(privateContent) ||
            (!referenced && !node.checkVisibility({ visibilityProperty: true }))
          )
            return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_SKIP;
        },
      },
    );
    let text = "",
      node;
    while (text.length < 240 && (node = walker.nextNode()))
      text += node.data + " ";
    return text;
  }
  function label(e) {
    const labelled = (e.getAttribute("aria-labelledby") || "")
      .split(/\s+/)
      .filter(Boolean)
      .map((id) => safeText(document.getElementById(id), true))
      .join(" ");
    return compact(
      labelled.trim() ||
        e.getAttribute("aria-label") ||
        Array.from(e.labels || [])
          .map((n) => safeText(n))
          .join(" ")
          .trim() ||
        e.getAttribute("alt") ||
        safeText(e).trim() ||
        e.getAttribute("title") ||
        e.querySelector("img[alt]")?.alt ||
        safeText(e.querySelector("svg title"), true) ||
        e.getAttribute("placeholder"),
    );
  }
  if (mode === "focus") {
    let e = document.activeElement;
    while (e?.shadowRoot?.activeElement) e = e.shadowRoot.activeElement;
    if (!e || e === document.body || e === document.documentElement)
      return null;
    const b = e.getBoundingClientRect(),
      s = getComputedStyle(e);
    const role = e.getAttribute("role") || e.localName;
    const name = label(e).slice(0, 60);
    const shown =
      b.width > 0 &&
      b.height > 0 &&
      b.top < innerHeight &&
      b.bottom > 0 &&
      b.left < innerWidth &&
      b.right > 0 &&
      s.visibility !== "hidden" &&
      s.opacity !== "0";
    const ring =
      (s.outlineStyle !== "none" &&
        parseFloat(s.outlineWidth) > 0 &&
        s.outlineColor !== "rgba(0, 0, 0, 0)") ||
      s.boxShadow !== "none";
    return { role: role.slice(0, 30), name, visible: shown && ring };
  }
  function selector(e) {
    const path = [];
    while (e && e.nodeType === 1 && path.length < 6) {
      const tag = e.localName;
      const index = Array.from(e.parentNode?.children || [])
        .filter((el) => el.localName === tag)
        .indexOf(e);
      path.unshift(tag + ":nth-of-type(" + (index + 1) + ")");
      e = e.parentElement;
    }
    return path.join(" > ");
  }
  const title = compact(document.title, 140),
    width = document.documentElement.clientWidth;
  const headings = all("h1,h2,h3,h4,h5,h6"),
    buttons = all('button,[role="button"]');
  const fields = all('input:not([type="hidden"]),select,textarea');
  const images = all("img");
  const missing = images.filter((i) => !i.hasAttribute("alt"));
  const dom = {
    lang: compact(document.documentElement.lang, 35),
    headings: headings.length,
    buttons: buttons.length,
    links: all("a[href]").length,
    inputs: fields.length,
    images: images.length,
    missingAlt: missing.length,
    h1: all("h1").length,
    overflow: Math.max(0, document.documentElement.scrollWidth - width),
  };
  const issues = [];
  function add(level, title, detail, fix, count = 1, el = null) {
    issues.push({
      source: "DOM",
      level,
      title,
      detail,
      fix,
      count,
      selector: el ? selector(el) : "",
    });
  }
  // Keep the main-document contract explicit on pages whose UI is embedded.
  const dominantFrame = all("iframe").find((el) => {
    if (!shown(el)) return false;
    const r = el.getBoundingClientRect();
    const w = Math.max(0, Math.min(innerWidth, r.right) - Math.max(0, r.left));
    const h = Math.max(0, Math.min(innerHeight, r.bottom) - Math.max(0, r.top));
    return w * h > innerWidth * innerHeight * 0.5;
  });
  const overlay = document
    .elementsFromPoint(innerWidth * 0.5, innerHeight * 0.75)
    .find((el) => {
      if (el === document.body || el === document.documentElement || !shown(el))
        return false;
      if (
        !el.matches("dialog[open],[aria-modal=true]") &&
        getComputedStyle(el).position !== "fixed"
      )
        return false;
      const b = el.getBoundingClientRect();
      const w = Math.max(
        0,
        Math.min(innerWidth, b.right) - Math.max(0, b.left),
      );
      const h = Math.max(
        0,
        Math.min(innerHeight, b.bottom) - Math.max(0, b.top),
      );
      return (
        w * h >= innerWidth * innerHeight * 0.35 &&
        !el.contains(document.querySelector("main,[role=main]"))
      );
    });
  if (overlay)
    add(
      "info",
      "본문을 가릴 수 있는 고정 영역",
      "화면의 35% 이상을 차지하는 고정 요소나 대화상자가 있습니다.",
      "캡처에서 배너나 로딩 표시가 주요 내용을 덮는지 확인하세요. 자동으로 닫거나 동의하지 않습니다.",
      1,
      overlay,
    );
  if (dominantFrame)
    add(
      "info",
      "화면 대부분이 별도 프레임입니다",
      "DOM 수치와 예상 문구 확인은 기본 문서에 한정됩니다. 프레임 내부의 내용은 빠집니다.",
      "직접 관리하는 프레임이라면 해당 페이지 주소도 따로 검사하세요.",
      1,
      dominantFrame,
    );
  if (!title)
    add(
      "warning",
      "페이지 제목이 비어 있습니다",
      "탭과 방문 기록에서 페이지를 구분하기 어렵습니다.",
      "화면의 주 작업이나 대상을 title에 적어 주세요.",
    );
  if (!dom.lang)
    add(
      "warning",
      "문서 언어 미지정",
      "html 요소의 lang 값이 없습니다.",
      "기본 콘텐츠 언어를 html의 lang 속성에 지정하세요.",
    );
  if (!dom.h1)
    add(
      "info",
      "첫 단계 제목이 없습니다",
      "기본 문서에 h1 태그가 없습니다. 다른 방식으로 제목을 제공했는지 확인하세요.",
      "주제와 제목 구조를 확인하고 필요하면 제목 요소를 사용하세요.",
    );
  if (missing.length)
    add(
      "warning",
      "alt 속성이 없는 이미지",
      "img 요소에 alt 속성이 없습니다. 장식용 이미지인지 먼저 구분하세요.",
      '의미 있는 이미지에는 대체 텍스트를, 장식용에는 alt=""를 지정하세요.',
      missing.length,
      missing[0],
    );
  if (dom.overflow > 1) {
    const over = all("body *")
      .slice(0, 3000)
      .find((e) => e.getBoundingClientRect().right > width + 1 && shown(e));
    add(
      "warning",
      "가로 스크롤 발생",
      width +
        "px 너비에서 문서가 " +
        dom.overflow +
        "px 더 넓습니다. 첫 후보 요소를 확인하세요.",
      "의도한 스크롤 영역인지 확인하고 고정 너비, 긴 문자열과 min-width를 점검하세요.",
      1,
      over,
    );
  }
  const nameless = buttons.slice(0, 300).filter((b) => shown(b) && !label(b));
  if (nameless.length)
    add(
      "warning",
      "버튼 이름 확인",
      "보이는 버튼에서 텍스트나 일반적인 이름 속성을 찾지 못했습니다. 접근성 트리에서 확인이 필요합니다.",
      "동작을 설명하는 버튼 텍스트나 접근 가능한 이름을 제공하세요.",
      nameless.length,
      nameless[0],
    );
  const unlabelled = fields
    .slice(0, 300)
    .filter(
      (f) =>
        !["submit", "button", "reset", "image"].includes(f.type) &&
        shown(f) &&
        !f.labels?.length &&
        !f.getAttribute("aria-label") &&
        !f.getAttribute("aria-labelledby") &&
        !f.getAttribute("title"),
    );
  if (unlabelled.length)
    add(
      "warning",
      "입력 필드의 이름 확인",
      "일반적인 라벨 연결을 확인하지 못한 입력 요소가 있습니다.",
      "화면에 라벨을 두고 for와 id로 연결하거나 이름이 접근성 트리에 표시되는지 확인하세요.",
      unlabelled.length,
      unlabelled[0],
    );
  const main =
    document.querySelector(
      "dialog[open],[role=dialog][aria-modal=true],main,[role=main],article",
    ) || document.body;
  const visible = (selector, n) =>
    Array.from(main.querySelectorAll(selector))
      .slice(0, 180)
      .filter(shown)
      .map(label)
      .filter(Boolean)
      .slice(0, n);
  // Provide structure from the same viewport as the captured pixels. Do
  // not let off-screen menus or clipped panels dominate the task evidence.
  const rect = (el, behind = false) => {
    if (
      !el.checkVisibility({
        opacityProperty: true,
        visibilityProperty: true,
      }) ||
      el.closest(
        behind
          ? "[hidden],template"
          : "[hidden],[aria-hidden=true],template,[inert]",
      )
    )
      return null;
    const b = el.getBoundingClientRect();
    const left = Math.max(0, b.left),
      top = Math.max(0, b.top);
    const width = Math.min(innerWidth, b.right) - left,
      height = Math.min(innerHeight, b.bottom) - top;
    if (width <= 1 || height <= 1) return null;
    return { left, top, width, height, area: width * height };
  };
  const largest = (sel) =>
    all(sel)
      .slice(0, 50)
      .map((el) => ({ el, area: rect(el)?.area || 0 }))
      .filter((x) => x.area > 0)
      .sort((a, b) => b.area - a.area)[0]?.el;
  const scope =
    largest("dialog[open],[role=dialog][aria-modal=true]") ||
    largest("main,[role=main]") ||
    document.body;
  const scan = (root, selector) =>
    Array.from(root.querySelectorAll(selector)).slice(0, 450);
  const nodes = scan(
    scope,
    "h1,h2,h3,[role=heading],a[href],button,[role=button],input,select,textarea,canvas,[contenteditable=true],table,tr,[role=row],[role=grid],article,li,p,iframe",
  );
  const facts = [],
    types = new Map(),
    tags = new Map();
  for (const el of nodes) {
    if (
      el.closest(
        "nav,footer,aside,[role=navigation],[role=banner],[role=contentinfo]",
      )
    )
      continue;
    if (scope === document.body && el.closest("header")) continue;
    const b = rect(el);
    if (!b) continue;
    const over = document.elementFromPoint(
      b.left + b.width * 0.5,
      b.top + b.height * 0.5,
    );
    if (!over || !(el.contains(over) || over.contains(el))) continue;
    const kind = el.matches("a[href]")
      ? "link"
      : el.matches("button,[role=button]")
        ? "action"
        : el.matches("input,textarea,select")
          ? el.type
          : el.matches("[contenteditable=true]")
            ? "editable"
            : el.matches("tr,[role=row]")
              ? "row"
              : el.localName;
    types.set(kind, (types.get(kind) || 0) + 1);
    // Count prose instead of serializing it. Only sample short labels, never values.
    if (kind === "p") continue;
    const group = el.parentElement;
    if (group) {
      if (!tags.has(group)) tags.set(group, new Map());
      const siblings = tags.get(group);
      if (!siblings.has(kind)) siblings.set(kind, []);
      siblings.get(kind).push(el);
    }
    if (facts.length >= 100) continue;
    const txt = el.matches("iframe,canvas,table,[contenteditable=true]")
      ? ""
      : compact(label(el), 52);
    if (txt) facts.push({ kind, txt, el, y: b.top, x: b.left });
  }
  const layout = [];
  if (types.size) {
    layout.push(
      "in view: " + [...types].map(([k, n]) => k + "=" + n).join(", "),
    );
    const keep = new Set();
    function addFact(kind, txt) {
      if (!txt || keep.has(txt)) return;
      keep.add(txt);
      layout.push(kind + " " + txt);
    }
    const ordered = facts.sort((a, b) => a.y - b.y || a.x - b.x);
    for (const f of ordered.filter((f) => /^h[123]$/.test(f.kind)).slice(0, 3))
      addFact(f.kind, f.txt);
    const repeated = [...tags.values()]
      .flatMap((group) => [...group.values()])
      .filter(
        (g) =>
          g.length >= 3 &&
          g.some((el) => el.matches("a,button,li,article,tr,[role=row]")),
      )
      .sort((a, b) => b.length - a.length);
    const lookup = new Map(facts.map((f) => [f.el, f]));
    for (const group of repeated.slice(0, 2)) {
      const entries = group.map((el) => lookup.get(el)).filter(Boolean);
      const peers = [...new Set(entries.map((f) => f.txt))].slice(0, 3);
      if (peers.length)
        addFact(
          group.length + " peer " + entries[0].kind + "s:",
          peers.join(" | "),
        );
    }
    for (const f of ordered.filter((f) =>
      ["link", "action", "row", "li", "article"].includes(f.kind),
    )) {
      if (layout.length >= 12) break;
      addFact(f.kind, f.txt);
    }
    for (const f of ordered) {
      if (layout.length >= 14) break;
      addFact(f.kind, f.txt);
    }
  }

  const evidence = {
    layout,
    title,
    heading: visible("h1,h2,[role=heading]", 6),
    actions: visible("button,[role=button],select", 10),
    fields: visible("label", 6),
    elements: Array.from(
      main.querySelectorAll(
        "input:not([type=hidden]),textarea,select,canvas,[role=grid],form,[role=tablist],[contenteditable=true],table,[role=dialog]",
      ),
    )
      .slice(0, 60)
      .filter(shown)
      .slice(0, 14)
      .map((e) => e.getAttribute("role") || e.type || e.localName),
    samples: visible("a[href],article h3,th", 6),
  };
  // Read only the top surface. Never dismiss a dialog or modify page styles.
  function activeLayer() {
    const w = innerWidth,
      h = innerHeight;
    const dialog =
      'dialog[open],[role="dialog"],[role="alertdialog"],[aria-modal="true"]';
    const primary = document.querySelector("main,[role=main]");
    const candidates = new Set(all(dialog).slice(0, 60));
    const points = [];
    // Hit testing also finds unlabeled layers, including bottom sheets.
    for (const x of [0.12, 0.5, 0.88])
      for (const y of [0.08, 0.3, 0.5, 0.7, 0.92]) {
        const hit = document.elementFromPoint(w * x, h * y);
        points.push({ x: w * x, y: h * y, hit });
        for (
          let el = hit;
          el && el !== document.body && el !== document.documentElement;
          el = el.parentElement
        ) {
          if (["fixed", "absolute"].includes(getComputedStyle(el).position))
            candidates.add(el);
        }
      }
    // A fixed scrim may center a static or relative child using flex/grid.
    for (const shell of [...candidates]) {
      const surface = rect(shell);
      if (
        !surface ||
        surface.area < 0.85 * w * h ||
        shell.contains(primary) ||
        getComputedStyle(shell).position !== "fixed"
      )
        continue;
      for (const child of Array.from(shell.children).slice(0, 12)) {
        if (child.matches("div,section,form,article,iframe,aside"))
          candidates.add(child);
      }
    }
    const score = [];
    for (let el of candidates) {
      const b = rect(el);
      if (!b || b.width < 90 || b.height < 45 || el.closest("[role=tooltip]"))
        continue;
      const native = el.matches("dialog:modal"),
        declared = el.matches("[aria-modal=true]"),
        described = el.matches(dialog);
      if (
        !native &&
        !declared &&
        (el.contains(primary) ||
          el.matches("header,footer,nav,[role=navigation]"))
      )
        continue;
      const at = (x, y) =>
        el.contains(
          document.elementFromPoint(b.left + b.width * x, b.top + b.height * y),
        );
      if (!at(0.5, 0.5) && !at(0.25, 0.35) && !at(0.75, 0.65)) continue;
      const ratio = b.area / (w * h);
      let reason = native ? "native" : declared ? "aria" : "";
      if (!reason) {
        const outside = points.filter(
          (p) =>
            p.hit &&
            (p.x < b.left ||
              p.x > b.left + b.width ||
              p.y < b.top ||
              p.y > b.top + b.height),
        );
        const fixed = getComputedStyle(el).position === "fixed";
        const hasControl =
          el.matches("iframe") ||
          el.querySelector(
            "button,a[href],[role=button],[role=switch],[role=checkbox],[role=radio],input,select,textarea,iframe",
          );
        if (!hasControl || (!described && ratio > 0.92)) continue;
        // A backdrop intercepts pointer hits outside the panel. A normal
        // application shell has its own controls and is not a backdrop.
        const blocked = outside.filter(({ hit }) => {
          if (
            hit === document.body ||
            hit === document.documentElement ||
            hit.contains(primary) ||
            hit.matches("main,[role=main]")
          )
            return false;
          const r = rect(hit);
          if (
            !r ||
            r.area < 0.75 * w * h ||
            !["fixed", "absolute"].includes(getComputedStyle(hit).position)
          )
            return false;
          if (hit.contains(el)) return !primary || !hit.contains(primary);
          return !hit.querySelector("button,input,a[href],main,article");
        });
        if (outside.length >= 2 && blocked.length >= 0.6 * outside.length)
          reason = "backdrop";
        else if (
          (described || fixed) &&
          primary?.closest("[inert],[aria-hidden=true]") &&
          !primary.contains(el)
        )
          reason = "inert";
        else if (
          (described || fixed) &&
          ratio >= 0.08 &&
          ratio < 0.91 &&
          [document.body, document.documentElement].some(
            (e) => getComputedStyle(e).overflowY === "hidden",
          ) &&
          el.contains(document.activeElement)
        )
          reason = "focus-lock";
        if (!reason) continue;
      }
      score.push({
        el,
        b,
        reason,
        priority:
          (native ? 8 : declared ? 6 : described ? 4 : 0) +
          (el.contains(document.activeElement) ? 1 : 0),
      });
    }
    score.sort(
      (a, b) =>
        b.priority - a.priority ||
        (a.el.contains(b.el)
          ? 1
          : b.el.contains(a.el)
            ? -1
            : b.b.area - a.b.area),
    );
    if (!score.length) return;
    const { el, b, reason } = score[0];
    function collect(foreground) {
      const root = foreground
        ? el
        : primary && !el.contains(primary)
          ? primary
          : document.body;
      const items = scan(
        root,
        "h1,h2,h3,[role=heading],button,[role=button],[role=switch],[role=checkbox],[role=radio],a[href],label,input:not([type=hidden]),textarea,select,canvas,table,[role=grid],[contenteditable=true],form,[role=tablist],p,iframe,tr,li",
      );
      const result = {
        title: foreground ? "" : title,
        layout: [],
        heading: [],
        actions: [],
        fields: [],
        elements: [],
        samples: [],
      };
      const counts = new Map();
      for (const node of items) {
        if (!foreground && (el.contains(node) || node.contains(el))) continue;
        const r = rect(node, !foreground);
        if (!r) continue;
        const centerX = r.left + r.width * 0.5,
          centerY = r.top + r.height * 0.5;
        if (foreground) {
          const hit = document.elementFromPoint(centerX, centerY);
          if (!el.contains(hit) || !(node.contains(hit) || hit?.contains(node)))
            continue;
        } else if (
          centerX >= b.left &&
          centerX < b.left + b.width &&
          centerY >= b.top &&
          centerY < b.top + b.height
        )
          continue;
        // A custom toggle often uses a button element. Retain its role only.
        const toggle =
          node.matches("[role=switch],[role=radio],[role=checkbox]") &&
          !node.matches("input[type=password]");
        const key = toggle
          ? ""
          : node.matches("input[type=password]")
            ? ""
            : node.matches("h1,h2,h3,[role=heading]")
              ? "heading"
              : node.matches("button,[role=button]")
                ? "actions"
                : node.matches("label")
                  ? "fields"
                  : node.matches("a[href]")
                    ? "samples"
                    : "";
        const kind = toggle
          ? node.getAttribute("role")
          : key === "actions"
            ? "action"
            : key === "samples"
              ? "link"
              : node.localName === "input"
                ? node.type
                : node.localName;
        counts.set(kind, (counts.get(kind) || 0) + 1);
        if (key && result[key].length < (key === "actions" ? 10 : 6)) {
          const text = compact(label(node), 52);
          if (text) {
            result[key].push(text);
            if (result.layout.length < 13)
              result.layout.push(kind + " " + text);
          }
        } else if (
          !key &&
          result.elements.length < 14 &&
          !node.matches("p,tr,li")
        )
          result.elements.push(kind);
      }
      if (counts.size)
        result.layout.unshift(
          "in view: " + [...counts].map(([k, n]) => k + "=" + n).join(", "),
        );
      if (foreground)
        result.title =
          result.heading[0] || compact(el.getAttribute("aria-label"), 80);
      return result;
    }
    return {
      box: [b.left / w, b.top / h, b.width / w, b.height / h],
      reason,
      foreground: collect(true),
      background: collect(false),
    };
  }
  const active = activeLayer();
  if (active) evidence.focus = active;
  return {
    title,
    dom,
    evidence,
    issues,
    blank:
      !document.body?.innerText?.trim() &&
      !document.querySelector("canvas,svg,img,iframe,video"),
  };
}
