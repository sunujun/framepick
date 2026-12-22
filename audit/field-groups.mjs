// A read-only inventory. No page strings, selector paths or field values leave the document.
export function fieldGroups(collect = false) {
  const start = performance.now();
  const facets = [
    /^(filter|filters|refine|narrow|criteria|options|preferences|settings|필터|조건|환경설정|설정)$/,
    /^(category|categories|type|types|genre|topic|topics|subject|subjects|field|fields|department|분류|유형|종류|직종|주제|분야)$/,
    /^(country|region|location|where|destination|city|area|place|distance|nearby|location|도시|위치|지역|장소|목적지)$/,
    /^(dates?|calendar|days?|time|start|end|duration|hours?|months?|year|period|arrival|departure|날짜|기간|시간|일정)$/,
    /^(people|persons?|guests?|travel+ers?|visitors?|adults?|children|participants?|passengers?|occupancy|attendees?|campers?|인원|성인|어린이|인원수)$/,
    /^(languages?|locale|countrycode|언어)$/,
    /^(price|cost|budget|currency|rates?|amount|가격|금액|요금|비용)$/,
    /^(level|levels|difficulty|experience|rating|status|availability|range|level|등급|상태|난이도|수준)$/,
    /^(length|width|height|size|dimensions?|font|color|colour|theme|style|layout|display|형식|크기|색상|너비|높이|글꼴|테마)$/,
    /^(brands?|material|features|amenities|format|platform|industry|model|version|재질|브랜드|플랫폼|버전)$/,
    /^(sort|sorting|order|정렬|정렬순)$/,
    /^(page|pages|pagination|next|previous|페이지|다음|이전)$/,
    /^(search|find|query|results?|검색|찾기)$/,
  ];
  const input =
    "input:not([type=hidden]),select,textarea,[role=combobox],[role=listbox],[role=switch],[role=checkbox],[role=radio],[role=slider]";
  const affordance =
    "button,[role=button],summary,[aria-expanded],[aria-haspopup],[aria-controls],[aria-pressed]";
  const selector =
    input +
    "," +
    affordance +
    ",legend,label,[role=group],h2,h3,h4,[tabindex],a[href],span,div,li,p,strong";
  const items = [];
  const roots = [document];
  const seen = new Set();
  // Compare native group names only in this document. Never serialize names,
  // form identifiers, selected states or values. Keep raw item positions intact.
  const radioSets = new Map();
  let nextSet = 0;
  function choiceGroup(el, root) {
    let owner, key;
    if (el.matches("input[type=radio]")) {
      if (!el.name) return null;
      owner = el.form || root;
      key = el.name;
    } else if (el.matches("[role=radio]")) {
      owner = el.closest("[role=radiogroup]");
      if (!owner) return null;
      key = null;
    } else return null;
    let groups = radioSets.get(owner);
    if (!groups) {
      groups = new Map();
      radioSets.set(owner, groups);
    }
    if (!groups.has(key)) groups.set(key, ++nextSet);
    return groups.get(key);
  }
  const custom = new Set();
  const nativeOrAction =
    input + "," + affordance + ",a[href],textarea,[contenteditable]";
  const panelSelector =
    "aside,[role=complementary],form,fieldset,[role=search],[role=group]";
  const exclude =
    "nav,footer,[role=navigation],[role=contentinfo],[inert],[hidden],[aria-hidden=true],[contenteditable],dialog,[aria-modal=true],[role=dialog],[role=alertdialog]";

  let truncated = false;
  let scanned = 0;
  for (let n = 0; n < roots.length && n < 16; n++) {
    const root = roots[n];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    for (let el = walker.nextNode(); el; el = walker.nextNode()) {
      if (++scanned > 6500 || items.length >= 96) {
        truncated = true;
        break;
      }
      if (el.shadowRoot && roots.length < 16) roots.push(el.shadowRoot);
      if (!el.matches(selector) || el.closest(exclude)) continue;
      if (
        el.matches(
          ":disabled,[aria-disabled=true], input[type=password],input[type=file],input[type=email],input[type=tel],input[type=submit],input[type=reset]",
        )
      )
        continue;
      const native = el.matches(input);
      const interactive = el.matches(affordance);
      const panel = el.closest(panelSelector);
      if (
        custom.size < 384 &&
        !native &&
        !interactive &&
        (el.matches("[tabindex],h2,h3,h4") ||
          (panel && el.matches("div,li,span")))
      )
        custom.add(el);
      const trail = [];
      let ancestor = el;
      for (let k = 0; k < 5 && ancestor; k++, ancestor = ancestor.parentElement)
        trail.push(String(ancestor.className || "").slice(0, 125));
      const hint =
        /(?:filter|facet|refine|criterion|dropdown|accordion|select[-_]|search[-_]form)/i.test(
          trail.join(" "),
        );
      if (
        !native &&
        !interactive &&
        !panel &&
        !hint &&
        !el.matches("label,legend,[tabindex]")
      )
        continue;
      if (
        !native &&
        !interactive &&
        (el.childElementCount > 3 ||
          el.closest(affordance) ||
          (el.matches("a[href]") && !hint))
      )
        continue;
      if (!native && !interactive && el.querySelector(input + "," + affordance))
        continue;
      const b = el.getBoundingClientRect();
      const x = Math.max(0, b.left),
        y = Math.max(0, b.top);
      const w = Math.min(innerWidth, b.right) - x,
        h = Math.min(innerHeight, b.bottom) - y;
      if (w < 8 || h < 8 || h > Math.max(innerHeight * 0.28, 110)) continue;
      const over = root.elementFromPoint(x + w / 2, y + h / 2);
      if (!over || !(el === over || el.contains(over))) continue;
      let front = true;
      for (let p = root.host; p; p = p.getRootNode().host) {
        const hit = p.getRootNode().elementFromPoint(x + w / 2, y + h / 2);
        if (!hit || !(p === hit || p.contains(hit))) front = false;
      }
      const style = getComputedStyle(el);
      if (
        !front ||
        style.visibility !== "visible" ||
        Number(style.opacity) === 0 ||
        (el.checkVisibility &&
          !el.checkVisibility({
            opacityProperty: true,
            visibilityProperty: true,
          }))
      )
        continue;
      const labelled = (el.getAttribute("aria-labelledby") || "")
        .split(/\s+/)
        .slice(0, 3)
        .map((id) => root.getElementById(id)?.textContent?.slice(0, 80))
        .join(" ");
      const label = [
        labelled,
        el.getAttribute("aria-label"),
        el.getAttribute("title"),
        el.labels?.[0]?.textContent?.slice(0, 80),
        native ? "" : el.textContent?.slice(0, 80),
      ]
        .filter(Boolean)
        .join(" ")
        .slice(0, 300);
      const words =
        label
          .normalize("NFKC")
          .toLowerCase()
          .match(/[\p{L}]+/gu) || [];
      const tags = facets
        .flatMap((re, i) => (words.some((word) => re.test(word)) ? [i] : []))
        .slice(0, 4);
      if (!native && !interactive && (!tags.length || words.length > 8))
        continue;
      const expandable = el.matches(
        "[aria-expanded],[aria-haspopup],[aria-controls],summary",
      );
      const kind = el.matches("select,[role=combobox],[role=listbox]")
        ? "select"
        : el.matches(
              "[type=checkbox],[type=radio],[role=checkbox],[role=switch],[role=radio],[aria-pressed]",
            )
          ? "toggle"
          : native
            ? "input"
            : expandable
              ? "disclosure"
              : interactive
                ? "button"
                : "caption";
      const box = [
        x / innerWidth,
        y / innerHeight,
        w / innerWidth,
        h / innerHeight,
      ].map((v) => Math.round(v * 1000));
      const key = [kind, ...box.map((v) => Math.round(v / 12)), ...tags].join(
        "/",
      );
      if (seen.has(key)) continue;
      seen.add(key);
      const choice = kind === "toggle" ? choiceGroup(el, root) : null;
      items.push({
        ...(choice !== null ? { choiceGroup: choice } : {}),
        kind,
        box,
        tags,
        panel: !!panel,
        hint,
        edge: !!el.closest("header,[role=banner]"),
        shadow: !!root.host,
      });
    }
    if (truncated) break;
  }
  // On long documents, a visible sidebar can be after thousands of offscreen rows.
  // Prefer visible panel roots rather than scanning the entire viewport pixel by pixel.
  if (truncated) {
    for (const root of roots) {
      if (custom.size >= 512) break;
      const panels = root.querySelectorAll(panelSelector);
      for (
        let i = 0;
        i < Math.min(32, panels.length) && custom.size < 512;
        i++
      ) {
        const panel = panels[i];
        const box = panel.getBoundingClientRect();
        if (
          box.bottom <= 0 ||
          box.top >= innerHeight ||
          box.right <= 0 ||
          box.left >= innerWidth ||
          box.width < 24
        )
          continue;
        const walker = document.createTreeWalker(
          panel,
          NodeFilter.SHOW_ELEMENT,
        );
        let n = 0;
        for (
          let el = walker.nextNode();
          el && ++n <= 512 && custom.size < 512;
          el = walker.nextNode()
        ) {
          if (el.matches("[tabindex],h2,h3,h4,div,li,span")) custom.add(el);
        }
      }
    }
  }
  // A pointer or a collapsed sibling is a review hint, never a model feature.
  const boxes = [];
  for (const el of custom) {
    if (boxes.length >= 48) break;
    if (
      el.closest(
        exclude +
          "," +
          nativeOrAction +
          ",header,[role=banner],[aria-disabled=true],:disabled",
      ) ||
      el.querySelector(
        "input[type=password],input[type=file],input[type=email],input[type=tel],[contenteditable]",
      )
    )
      continue;
    const b = el.getBoundingClientRect();
    const x = b.x + b.width / 2,
      y = b.y + b.height / 2;
    if (
      b.width < 24 ||
      b.height < 12 ||
      b.height > 105 ||
      x < 0 ||
      y < 0 ||
      x >= innerWidth ||
      y >= innerHeight
    )
      continue;
    const style = getComputedStyle(el);
    if (
      style.visibility !== "visible" ||
      Number(style.opacity) === 0 ||
      (el.checkVisibility &&
        !el.checkVisibility({
          opacityProperty: true,
          visibilityProperty: true,
        }))
    )
      continue;
    const next = el.nextElementSibling;
    const heading =
      el.matches("h2,h3,h4") &&
      next &&
      next.getBoundingClientRect().height === 0 &&
      (next.querySelector(nativeOrAction) || el.querySelector("img,svg"));
    const pointer =
      style.cursor === "pointer" &&
      el.parentElement &&
      getComputedStyle(el.parentElement).cursor !== "pointer";
    if (!heading && !pointer) continue;
    // Composite menus often contain an invisible input in a closed list.
    // Only the outer shell is counted. A visible native control takes precedence.
    const children = el.querySelectorAll(nativeOrAction);
    if (
      children.length > 96 ||
      Array.from(children).some((c) => {
        const r = c.getBoundingClientRect();
        return (
          r.width >= 8 &&
          r.height >= 8 &&
          r.bottom > 0 &&
          r.right > 0 &&
          r.x < innerWidth &&
          r.y < innerHeight &&
          getComputedStyle(c).visibility === "visible" &&
          Number(getComputedStyle(c).opacity) > 0
        );
      })
    )
      continue;
    let front = true;
    for (let p = el; p; p = p.getRootNode().host) {
      if (!p.contains(p.getRootNode().elementFromPoint(x, y))) {
        front = false;
        break;
      }
    }
    if (!front) continue;
    const kind = heading
      ? "collapsed"
      : el.hasAttribute("tabindex")
        ? "focusable"
        : "pointer";
    boxes.push({ kind, x: b.x, y: b.y, w: b.width, h: b.height });
  }
  const targets = [];
  const hints = { collapsed: 0, focusable: 0, pointer: 0 };
  for (const a of boxes) {
    const same = boxes.some(
      (b) =>
        a !== b &&
        b.kind === a.kind &&
        Math.abs(a.w - b.w) <= Math.max(8, a.w * 0.2) &&
        Math.abs(a.h - b.h) <= 8 &&
        ((Math.abs(a.x - b.x) < 10 &&
          Math.abs(a.y - b.y) >= a.h - 2 &&
          Math.abs(a.y - b.y) < 180) ||
          (Math.abs(a.y - b.y) < 10 &&
            Math.abs(a.x - b.x) >= a.w - 2 &&
            Math.abs(a.x - b.x) < a.w + 100)),
    );
    if (same) {
      hints[a.kind]++;
      if (collect === true) targets.push(a);
    }
  }
  return {
    version: 1,
    items,
    truncated,
    hints,
    ...(collect === true ? { targets } : {}),
    ms: Math.round(performance.now() - start),
  };
}
