// Counts only. Run in the disposable anonymous context after its proxy has been
// disconnected, all routes blocked and Chromium's offline mode acknowledged.
export async function observePurpose({ lock, targets }) {
  if (!lock || lock.doc !== document || !Array.isArray(targets)) return null;
  const start = performance.now();
  const visible = (e) => {
    const r = e.getBoundingClientRect();
    return (
      r.width >= 4 &&
      r.height >= 4 &&
      r.bottom > 0 &&
      r.y < innerHeight &&
      r.x < innerWidth &&
      r.right > 0 &&
      getComputedStyle(e).visibility === "visible" &&
      (!e.checkVisibility || e.checkVisibility({ opacityProperty: true }))
    );
  };
  const denied =
    "a,button,label,summary,form,dialog,header,footer,nav,iframe,[role=alertdialog],[role=dialog],[role=navigation],[role=banner],[role=link],[role=button],[role=menuitem],[contenteditable],[download],[inert],[hidden],[aria-hidden=true],[aria-disabled=true],[onclick],[onmousedown]";
  const forbid =
    /\b(save|send|delete|clear|agree|accept|cancel|close|remove|logout|login|privacy|cookie|download|upload|sign|submit|order|subscribe|buy|checkout|payment|consent|cart|purchase|register|share|pay|reject|allow|account|password|mail|donate|print|reset)\b|동의|허용|취소|저장|삭제|전송|결제|장바구니|등록|구매|로그|가입|다운로드/i;
  function find(t) {
    const { x, y, w, h, kind } = t;
    if (
      ![x, y, w, h].every(Number.isFinite) ||
      !["collapsed", "pointer", "focusable"].includes(kind)
    )
      return;
    let e = document.elementFromPoint(x + w / 2, y + h / 2);
    for (let n = 0; e && n < 5; n++, e = e.parentElement) {
      const r = e.getBoundingClientRect();
      if (
        Math.max(
          Math.abs(r.x - x),
          Math.abs(r.y - y),
          Math.abs(r.width - w),
          Math.abs(r.height - h),
        ) > 2
      )
        continue;
      if (
        e.closest(denied) ||
        !visible(e) ||
        e.querySelector(
          "a,button,form,textarea,select,input[type=password],input[type=file],input[type=email],[contenteditable],[onclick]",
        )
      )
        continue;
      const words = [
        e.textContent?.slice(0, 110),
        e.title,
        e.getAttribute("aria-label"),
        e.id,
        e.className,
      ]
        .join(" ")
        .replace(/[_-]/g, " ");
      if (forbid.test(words)) continue;
      if (
        kind === "collapsed" &&
        e.matches("h2,h3,h4") &&
        e.nextElementSibling?.getBoundingClientRect().height === 0
      )
        return e;
      if (!e.matches("div,span,li") || getComputedStyle(e).cursor !== "pointer")
        continue;
      if (
        kind === "pointer" &&
        e.closest("aside,[role=complementary],fieldset,[role=group]") &&
        e.childElementCount > 0 &&
        e.textContent.length < 85
      )
        return e;
      if (
        kind === "focusable" &&
        e.hasAttribute("tabindex") &&
        e.querySelector("input,[role=listbox],[role=option],ul,li")
      )
        return e;
    }
  }
  const counts = (root, selector) => {
    let n = 0;
    const all = root.querySelectorAll(selector);
    for (let i = 0; i < Math.min(100, all.length); i++)
      if (visible(all[i])) n++;
    return n;
  };
  if (
    Array.from(
      document.querySelectorAll("dialog[open],[aria-modal=true]"),
    ).some(visible)
  )
    return null;
  for (const target of targets.slice(0, 24)) {
    const e = find(target);
    if (!e) continue;
    const root = e.parentElement;
    const panel = e.nextElementSibling;
    function snapshot() {
      return {
        controls: counts(
          root,
          "input,button,select,[role=button],[role=checkbox],[role=radio],[role=option]",
        ),
        options: counts(
          root,
          "li,[role=option],[role=listbox],[role=menuitem],label",
        ),
        links: counts(root, "a[href]"),
        results: counts(
          document,
          "main article,main [role=listitem],article,[role=row]",
        ),
        panel: target.kind === "collapsed" && !!panel && visible(panel),
        rows: counts(root, "div>div,ul>li,ol>li"),
        height: Math.round(e.getBoundingClientRect().height),
        selected:
          e.matches(
            "[aria-checked=true],[aria-selected=true],[aria-pressed=true],:has(input:checked)",
          ) || /(?:^|\s)(?:active|selected|checked)(?:\s|$)/.test(e.className),
        open: e.getAttribute("aria-expanded") === "true",
        marker: [e, ...Array.from(e.children).slice(0, 4)]
          .map((x) =>
            [
              x.className,
              x.getAttribute("aria-checked"),
              x.getAttribute("aria-expanded"),
              x.hidden,
            ].join("/"),
          )
          .join(":"),
      };
    }
    const a = snapshot();
    if (!e.isConnected || a.open || a.selected) continue;
    const inner = document.elementFromPoint(
      target.x + target.w / 2,
      target.y + target.h / 2,
    );
    if (
      !inner ||
      !e.contains(inner) ||
      inner.closest(denied) ||
      inner.matches("input,select,textarea")
    )
      continue;
    if (target.kind === "focusable")
      inner.dispatchEvent(
        new MouseEvent("mousedown", {
          bubbles: true,
          cancelable: true,
          view: window,
          button: 0,
        }),
      );
    if (inner.isConnected && e.contains(inner) && !inner.closest(denied))
      lock.trigger(inner);
    await new Promise((resolve) => setTimeout(resolve, 120));
    if (document !== lock.doc) return null;
    const b = snapshot();
    return {
      kind: target.kind,
      ms: Math.round(performance.now() - start),
      rows: b.rows - a.rows,
      controls: b.controls - a.controls,
      options: b.options - a.options,
      links: b.links - a.links,
      results: b.results - a.results,
      panel: b.panel && !a.panel,
      expanded: b.open || b.height > a.height + 8,
      selected: b.selected && !a.selected,
      marker: a.marker !== b.marker,
      removed: !e.isConnected,
    };
  }
  return null;
}
