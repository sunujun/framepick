// This pass is observational. It reads viewport geometry and structural roles,
// never text, labels, field values, URLs, attributes containing IDs or cookies.
const budget = 360,
  maxFrames = 12,
  maxItems = 24;
const kinds = new Set([
  "header",
  "main",
  "aside",
  "footer",
  "dialog",
  "frame",
  "shadow",
]);
const roles = new Set(
  "h1 h2 h3 link action checkbox radio switch select text password email search number textarea editable form grid table tablist tab row article li p canvas iframe label".split(
    " ",
  ),
);

// Execute in the *parent* window for each frame. The frame's content rect
// can extend beyond the visible viewport, so retain both it and its clip.
function frameBounds(el) {
  if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true }))
    return null;
  const b = el.getBoundingClientRect();
  const sx = b.width / Math.max(1, el.offsetWidth),
    sy = b.height / Math.max(1, el.offsetHeight);
  const left = b.left + el.clientLeft * sx,
    top = b.top + el.clientTop * sy;
  const width = el.clientWidth * sx,
    height = el.clientHeight * sy;
  let l = Math.max(0, left),
    t = Math.max(0, top),
    r = Math.min(innerWidth, left + width),
    d = Math.min(innerHeight, top + height);
  let covers = getComputedStyle(el).position === "fixed";
  for (let p = el.parentElement; p; p = p.parentElement) {
    const style = getComputedStyle(p);
    covers ||= style.position === "fixed";
    if (style.overflowX === "visible" && style.overflowY === "visible")
      continue;
    const m = p.getBoundingClientRect();
    if (style.overflowX !== "visible") {
      l = Math.max(l, m.left);
      r = Math.min(r, m.right);
    }
    if (style.overflowY !== "visible") {
      t = Math.max(t, m.top);
      d = Math.min(d, m.bottom);
    }
  }
  if (r - l < 28 || d - t < 20) return null;
  const root = el.getRootNode();
  const hit = (u, v) =>
    root.elementFromPoint(l + (r - l) * u, t + (d - t) * v) === el;
  if (
    !hit(0.5, 0.5) &&
    !hit(0.12, 0.12) &&
    !hit(0.88, 0.88) &&
    !hit(0.12, 0.88) &&
    !hit(0.88, 0.12)
  )
    return null;
  return [
    left / innerWidth,
    top / innerHeight,
    width / innerWidth,
    height / innerHeight,
    l / innerWidth,
    t / innerHeight,
    r / innerWidth,
    d / innerHeight,
    Number(covers && (r - l) * (d - t) > 0.7 * innerWidth * innerHeight),
  ];
}

function scanRegions({ child, clip, covers }) {
  const w = innerWidth,
    h = innerHeight,
    start = performance.now();
  const stop = () => performance.now() - start > 45;
  const [x0, y0, x1, y1] = clip;
  const topAt = (x, y) => {
    let hit = document.elementFromPoint(x, y);
    for (let i = 0; i < 5 && hit?.shadowRoot; i++) {
      const next = hit.shadowRoot.elementFromPoint(x, y);
      if (!next || hit === next) break;
      hit = next;
    }
    return hit;
  };
  function contains(node, hit) {
    // A slotted descendant lives in a different DOM tree than the button
    // rendering it. Walk the composed ancestors without reading any text.
    for (let i = 0; i < 28 && hit; i++) {
      if (node.contains(hit)) return true;
      hit = hit.assignedSlot || hit.parentElement || hit.getRootNode().host;
    }
    return false;
  }
  function rect(el) {
    if (
      !el.checkVisibility({
        opacityProperty: true,
        visibilityProperty: true,
      }) ||
      el.closest("[hidden],template")
    )
      return;
    const r = el.getBoundingClientRect();
    const x = Math.max(x0 * w, r.left),
      y = Math.max(y0 * h, r.top),
      width = Math.min(x1 * w, r.right) - x,
      height = Math.min(y1 * h, r.bottom) - y;
    if (width < 2 || height < 2) return;
    return {
      x,
      y,
      width,
      height,
      area: (width * height) / (w * h),
      box: [x / w, y / h, width / w, height / h],
    };
  }
  function onTop(el, b) {
    for (const [u, v] of [
      [0.5, 0.5],
      [0.2, 0.2],
      [0.8, 0.8],
      [0.2, 0.8],
      [0.8, 0.2],
    ]) {
      if (contains(el, topAt(b.x + b.width * u, b.y + b.height * v)))
        return true;
    }
    return false;
  }
  const dialog =
    "dialog[open],[aria-modal=true],[role=dialog],[role=alertdialog]";
  const controls =
    "button,[role=button],[role=switch],input:not([type=hidden]),select,textarea,a[href],[contenteditable=true]";
  const priorities = new Map();
  const roots = [document],
    items = [];
  let shadows = 0,
    visited = 0;
  function role(el) {
    const aria = el.getAttribute("role");
    if (
      ["switch", "checkbox", "radio", "grid", "row", "tablist", "tab"].includes(
        aria,
      )
    )
      return aria;
    if (aria === "button" || el.localName === "button") return "action";
    if (aria === "link" || el.matches("a[href]")) return "link";
    if (aria === "heading") return "h2";
    if (el.localName === "input") {
      if (["submit", "button", "reset", "image"].includes(el.type))
        return "action";
      return [
        "checkbox",
        "radio",
        "password",
        "email",
        "search",
        "number",
      ].includes(el.type)
        ? el.type
        : "text";
    }
    if (el.matches("[contenteditable=true]")) return "editable";
    if (el.localName === "tr") return "row";
    return el.localName;
  }
  function describe(container) {
    const counts = {};
    const selector =
      "h1,h2,h3,a[href],button,label,input:not([type=hidden]),textarea,select,table,tr,canvas,iframe,li,p,article,form,[role],[contenteditable=true]";
    const points = Array.from(container.querySelectorAll(selector)).slice(
      0,
      320,
    );
    // Assigned nodes are absent from the shadow tree's querySelectorAll.
    if (container.host) {
      for (const slot of Array.from(container.querySelectorAll("slot")).slice(
        0,
        24,
      )) {
        for (const assigned of slot
          .assignedElements({ flatten: true })
          .slice(0, 32)) {
          if (points.length >= 320 || stop()) break;
          if (assigned.matches(selector)) points.push(assigned);
          if (!assigned.shadowRoot)
            points.push(
              ...Array.from(assigned.querySelectorAll(selector)).slice(
                0,
                320 - points.length,
              ),
            );
        }
      }
    }
    for (let i = 0; i < Math.min(320, points.length) && !stop(); i++) {
      const el = points[i],
        k = role(el);
      if (
        !/^(h[123]|link|action|checkbox|radio|switch|select|text|password|email|search|number|textarea|editable|form|grid|table|tablist|tab|row|article|li|p|canvas|iframe|label)$/.test(
          k,
        )
      )
        continue;
      const b = rect(el);
      if (!b) continue;
      const hit = topAt(b.x + b.width / 2, b.y + b.height / 2);
      if (!contains(el, hit)) {
        // Slotted text can retarget the center hit to the host. Require an
        // unobstructed hit on the actual control elsewhere in its rectangle.
        const root = el.getRootNode();
        if (!root.host || hit !== root.host || !onTop(el, b)) continue;
      }
      counts[k] = (counts[k] || 0) + 1;
    }
    if (container.host) {
      // Some controls expose their role directly on the host. Do not count
      // an equivalent internal control a second time.
      const key = role(container.host);
      if (
        [
          "action",
          "link",
          "switch",
          "checkbox",
          "radio",
          "tab",
          "tablist",
          "grid",
        ].includes(key) &&
        !counts[key]
      )
        counts[key] = 1;
    }
    return counts;
  }
  function add(el, b, kind, shadow, blocking = false, body = el) {
    if (items.length >= 36 || !b || b.width < 45 || b.height < 20) return;
    if (!onTop(el, b)) return;
    items.push({ kind, shadow, box: b.box, counts: describe(body), blocking });
  }
  // Prefer the real panel when the accessibility node is a full-window wrapper.
  function panel(el, b) {
    if (b.area < 0.8) return [el, b];
    let parent = el;
    for (let depth = 0; depth < 4; depth++) {
      const options = [];
      for (let i = 0; i < Math.min(24, parent.children.length); i++) {
        const c = parent.children[i],
          r = rect(c);
        if (
          !r ||
          r.width < 90 ||
          r.height < 48 ||
          !c.querySelector(controls) ||
          !onTop(c, r)
        )
          continue;
        options.push([c, r]);
      }
      if (options.length !== 1) break;
      const [c, r] = options[0];
      if (
        r.area < 0.8 &&
        c.matches("div,section,aside,main,article,form,dialog,[role=dialog]")
      )
        return [c, r];
      parent = c;
    }
    return [el, b];
  }
  function blocked(el, b) {
    if (el.matches("dialog:modal,[aria-modal=true]")) return true;
    if (!el.querySelector(controls)) return false;
    if (covers && el.matches(dialog)) return true;
    let count = 0,
      hits = 0;
    for (const u of [0.08, 0.92])
      for (const v of [0.08, 0.92]) {
        if (
          w * u >= b.x &&
          w * u <= b.x + b.width &&
          h * v >= b.y &&
          h * v <= b.y + b.height
        )
          continue;
        const hit = topAt(w * u, h * v);
        if (!hit || hit === document.body || hit === document.documentElement)
          continue;
        count++;
        if (
          (rect(hit)?.area || 0) > 0.7 &&
          ["fixed", "absolute"].includes(getComputedStyle(hit).position) &&
          !hit.matches("main,[role=main]") &&
          (!hit.querySelector("main,article") || hit.contains(el))
        )
          hits++;
      }
    return count >= 2 && hits >= count * 0.6;
  }
  for (let n = 0; n < roots.length && !stop(); n++) {
    const root = roots[n],
      shadow = n > 0;
    const candidates = root.querySelectorAll(dialog);
    for (let i = 0; i < Math.min(12, candidates.length) && !stop(); i++) {
      const el = candidates[i],
        b = rect(el);
      if (!b || !onTop(el, b)) continue;
      const [target, r] = panel(el, b);
      add(target, r, "dialog", shadow, blocked(el, b) || blocked(target, r));
    }
    // Unlabelled fixed shells in embedded documents and open shadow roots.
    if (child || shadow) {
      const seen = new Set();
      for (const v of [0.25, 0.5, 0.85]) {
        let el = root.elementFromPoint(w * 0.5, h * v);
        for (let j = 0; j < 9 && el && !stop(); j++, el = el.parentElement) {
          if (
            seen.has(el) ||
            el.matches("body,html," + dialog) ||
            el.closest(dialog) ||
            el.querySelector(dialog)
          )
            continue;
          seen.add(el);
          if (
            getComputedStyle(el).position !== "fixed" ||
            el.querySelector("main,[role=main]")
          )
            continue;
          const b = rect(el);
          if (!b) continue;
          const [target, r] = panel(el, b);
          if (r.area < 0.9 && blocked(target, r))
            add(target, r, "dialog", shadow, true);
        }
      }
    }
    if (shadow) {
      const host = root.host,
        box = rect(host);
      if (box && onTop(host, box)) {
        shadows++;
        add(host, box, "shadow", true, false, root);
      } else {
        const child = Array.from(root.children)
          .slice(0, 16)
          .find((el) => {
            const b = rect(el);
            return b && onTop(el, b);
          });
        if (child) {
          shadows++;
          add(child, rect(child), "shadow", true, false, root);
        }
      }
    } else if (child && document.body) {
      items.push({
        kind: "frame",
        shadow: false,
        box: [x0, y0, x1 - x0, y1 - y0],
        counts: describe(document.body),
        blocking: false,
      });
    }
    const regions = root.querySelectorAll(
      "header,main,aside,footer,[role=main],[role=banner],[role=complementary],[role=contentinfo]",
    );
    for (let i = 0; i < Math.min(24, regions.length) && !stop(); i++) {
      const el = regions[i];
      if (
        el.closest(dialog) ||
        el.parentElement?.closest("article,section,header,aside,footer")
      )
        continue;
      const kind = el.matches("main,[role=main]")
        ? "main"
        : el.matches("aside,[role=complementary]")
          ? "aside"
          : el.matches("header,[role=banner]")
            ? "header"
            : "footer";
      add(el, rect(el), kind, shadow);
    }
    if (
      !shadow &&
      !child &&
      !root.querySelector("main,[role=main]") &&
      !stop()
    ) {
      const alternatives = Array.from(
        root.querySelectorAll("article,form,[role=application],canvas"),
      )
        .slice(0, 24)
        .filter((node) => !node.closest(dialog))
        .map((el) => ({ el, b: rect(el) }))
        .filter((c) => c.b?.area > 0.33)
        .sort((a, b) => b.b.area - a.b.area);
      const candidate = alternatives[0];
      if (candidate) add(candidate.el, candidate.b, "main", false);
    }
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    let el;
    const pending = [];
    let checked = 0;
    while (visited++ < 5000 && (el = walker.nextNode())) {
      if (visited % 128 === 0 && stop()) break;
      if (!el.shadowRoot) continue;
      if (++checked > 200 || stop()) break;
      const b = rect(el);
      // Prefer visible controls over decorative icons and offscreen hosts.
      // Keep display:contents wrappers as a fallback for nested open roots.
      const visible = b && onTop(el, b);
      if (!visible && b) continue;
      const control =
        el.matches(
          "[role=button],[role=tab],[role=switch],[role=checkbox],[role=link]",
        ) || el.shadowRoot.querySelector(controls);
      const priority = visible
        ? control
          ? 3
          : b.width >= 45 && b.height >= 20
            ? 2
            : 0
        : 1;
      pending.push({ root: el.shadowRoot, priority });
    }
    // Re-rank the unvisited frontier so a nested button can displace an icon.
    for (const queued of roots.splice(n + 1))
      pending.push({ root: queued, priority: priorities.get(queued) });
    for (const candidate of pending
      .sort((a, b) => b.priority - a.priority)
      .slice(0, 16 - n)) {
      priorities.set(candidate.root, candidate.priority);
      roots.push(candidate.root);
    }
  }
  return { shadows, items };
}

function structured(counts) {
  const pairs = Object.entries(counts || {}).filter(
    ([k, n]) => roles.has(k) && Number.isSafeInteger(n) && n > 0 && n <= 320,
  );
  const elements = [];
  for (const [key, n] of pairs) {
    if (
      ![
        "action",
        "link",
        "h1",
        "h2",
        "h3",
        "p",
        "li",
        "article",
        "row",
        "label",
      ].includes(key)
    )
      elements.push(...Array(Math.min(n, 14 - elements.length)).fill(key));
  }
  const repeat = (keys, id, max) =>
    Array(
      Math.min(
        max,
        pairs.reduce((a, [k, n]) => a + (keys.includes(k) ? n : 0), 0),
      ),
    ).fill(id);
  return {
    title: "",
    layout: pairs.length
      ? ["in view: " + pairs.map(([k, n]) => k + "=" + n).join(", ")]
      : [],
    heading: repeat(["h1", "h2", "h3"], "heading", 6),
    actions: repeat(["action"], "action", 10),
    samples: repeat(["link"], "link", 6),
    fields: repeat(["label"], "label", 6),
    elements,
  };
}

export async function regions(page) {
  const start = performance.now();
  const unit = { x: 0, y: 0, w: 1, h: 1, clip: [0, 0, 1, 1] };
  const offsets = new Map([[page.mainFrame(), Promise.resolve(unit)]]);
  function locate(frame) {
    if (offsets.has(frame)) return offsets.get(frame);
    const task = (async () => {
      const parent = frame.parentFrame();
      if (!parent || !offsets.has(parent)) return null;
      const box = await offsets.get(parent);
      if (!box || performance.now() - start >= budget) return null;
      const el = await frame.frameElement();
      let pos;
      try {
        pos = await el.evaluate(frameBounds);
      } finally {
        await el.dispose().catch(() => {});
      }
      if (
        !Array.isArray(pos) ||
        pos.length !== 9 ||
        !pos.every(Number.isFinite)
      )
        return null;
      const [x, y, w, h, l, t, r, d, covers] = pos;
      const clip = [
        Math.max(box.clip[0], box.x + l * box.w),
        Math.max(box.clip[1], box.y + t * box.h),
        Math.min(box.clip[2], box.x + r * box.w),
        Math.min(box.clip[3], box.y + d * box.h),
      ];
      if (clip[2] <= clip[0] || clip[3] <= clip[1] || w <= 0 || h <= 0)
        return null;
      return {
        x: box.x + x * box.w,
        y: box.y + y * box.h,
        w: w * box.w,
        h: h * box.h,
        covers: covers === 1 || (box.covers && w * h > 0.7),
        clip,
      };
    })().catch(() => null);
    offsets.set(frame, task);
    return task;
  }
  const out = [];
  const work = page
    .frames()
    .slice(0, maxFrames + 1)
    .map(async (frame) => {
      const box = await locate(frame);
      if (!box || performance.now() - start >= budget) return;
      const child = frame !== page.mainFrame();
      const [l, t, r, d] = box.clip;
      const clip = [
        (l - box.x) / box.w,
        (t - box.y) / box.h,
        (r - box.x) / box.w,
        (d - box.y) / box.h,
      ];
      const data = await frame.evaluate(scanRegions, {
        clip,
        child,
        covers: !!box.covers,
      });
      if (!data || !Array.isArray(data.items)) return;
      const items = [];
      for (const i of data.items.slice(0, 36)) {
        if (
          !kinds.has(i?.kind) ||
          !Array.isArray(i.box) ||
          i.box.length !== 4 ||
          !i.box.every(Number.isFinite)
        )
          continue;
        const [x, y, w, h] = i.box;
        const left = Math.max(l, box.x + x * box.w),
          top = Math.max(t, box.y + y * box.h),
          right = Math.min(r, box.x + (x + w) * box.w),
          bottom = Math.min(d, box.y + (y + h) * box.h);
        if (right <= left || bottom <= top) continue;
        items.push({
          kind: i.kind,
          source: i.shadow === true ? "shadow" : child ? "iframe" : "document",
          box: [left, top, right - left, bottom - top],
          dom: structured(i.counts),
          blocking: i.kind === "dialog" && i.blocking === true,
        });
      }
      out.push({
        child,
        shadows:
          Number.isInteger(data.shadows) &&
          data.shadows >= 0 &&
          data.shadows <= 16
            ? data.shadows
            : 0,
        items,
      });
    });
  let timer;
  try {
    await Promise.race([
      Promise.allSettled(work),
      new Promise((resolve) => {
        timer = setTimeout(resolve, budget);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
  const items = out.flatMap((x) => x.items);
  const rank = (i) =>
    i.blocking
      ? 0
      : i.kind === "main"
        ? 1
        : i.kind === "frame" || (i.kind === "shadow" && i.dom.layout.length)
          ? 2
          : i.kind === "shadow"
            ? 4
            : 3;
  items.sort(
    (a, b) =>
      rank(a) - rank(b) ||
      b.box[2] * b.box[3] - a.box[2] * a.box[3] ||
      a.box[1] - b.box[1] ||
      a.box[0] - b.box[0],
  );
  return {
    frames: out.filter((x) => x.child).length,
    shadows: out.reduce((s, x) => s + x.shadows, 0),
    items: items.slice(0, maxItems),
    ms: Math.round(performance.now() - start),
  };
}
