// One disposable Chromium audit context. After the screenshot and keyboard pass
// its proxy sockets are cut and no routes may leave the browser. Never activate
// a live control. Native disclosures are exercised only in a script-free copy.
import { observePurpose } from "./purpose.mjs";
const roles =
  "button link input toggle image card list heading navigation other".split(
    " ",
  );
const scopes = "nav dialog form main header footer aside body".split(" ");
const types =
  "none search text textarea select checkbox radio button summary tab link".split(
    " ",
  );
const elapsed = (t) => Math.round(performance.now() - t);

function protect() {
  let allowed;
  const stop = (e) => {
    if (e === allowed) return;
    e.preventDefault();
    e.stopImmediatePropagation();
  };
  for (const event of ["click", "auxclick", "submit", "reset", "drop"])
    window.addEventListener(event, stop, true);
  window.navigation?.addEventListener("navigate", stop, { capture: true });
  return {
    doc: document,
    trigger(el) {
      allowed = new MouseEvent("click", {
        bubbles: true,
        cancelable: true,
        view: window,
      });
      try {
        el.dispatchEvent(allowed);
      } finally {
        allowed = null;
      }
    },
  };
}

// Re-identify the candidate in the original viewport, never via page text.
// Only page-local checks touch the action label. Nothing textual is returned.
function locate({ box, role }) {
  const [x, y, w, h] = box;
  const px = (x + w / 2) * innerWidth,
    py = (y + h / 2) * innerHeight;
  let hit = document.elementFromPoint(px, py);
  for (let i = 0; i < 5 && hit?.shadowRoot; i++) {
    const child = hit.shadowRoot.elementFromPoint(px, py);
    if (!child || child === hit) break;
    hit = child;
  }
  const el = hit?.closest(
    "button,summary,a[href],input[type=search],input[type=text],input:not([type]),[role=tab],[role=button],[role=link]",
  );
  if (
    !el ||
    el.matches(":disabled,[aria-disabled=true]") ||
    el.closest(
      "[inert],[contenteditable],[hidden],[aria-hidden=true],label,[role=alertdialog]",
    )
  )
    return null;
  const b = el.getBoundingClientRect();
  if (
    Math.abs(Math.max(0, b.left) - x * innerWidth) > 4 ||
    Math.abs(Math.max(0, b.top) - y * innerHeight) > 4 ||
    Math.abs(Math.min(innerWidth, b.right) - (x + w) * innerWidth) > 4 ||
    Math.abs(Math.min(innerHeight, b.bottom) - (y + h) * innerHeight) > 4
  )
    return null;
  const search = el.matches("input[type=search],[role=searchbox]");
  if (el.matches("input") && !search) return null;
  if (
    el.matches(
      "[download],[formaction],[type=submit],[type=reset],[type=file],[type=email],[type=password],[type=tel],[type=checkbox],[aria-pressed],[onclick],[onfocus],[onmouseenter],[onmouseover]",
    )
  )
    return null;
  if ((el.closest("form") || el.form) && !search) return null;
  if (
    el
      .closest("form")
      ?.querySelector(
        "input[type=password],input[type=email],input[type=tel],input[type=file]",
      )
  )
    return null;
  if (el.matches("a") && !/^https?:$/.test(el.protocol)) return null;
  const words = [
    el.getAttribute("aria-label"),
    el.getAttribute("title"),
    el.getAttribute("href"),
    el.getAttribute("id"),
    el.getAttribute("name"),
    el.textContent?.slice(0, 260),
  ].join(" ");
  if (
    /@|accept|agree|consent|reject|cookie|privacy|gdpr|allow|save|purchase|cart|checkout|order|buy|pay|donat|delet|remov|submit|send|subscri|logout|login|sign[ _-]?(up|in|out)|auth|register|account|mail|upload|download|password|consent|anmeld|zustimm|akzept|accep|zalog|akcept|동의|허용|거절|가입|로그|계정|구매|결제|주문|삭제|전송|제출|메일|저장|업로드/i.test(
      words,
    )
  )
    return null;
  const summary = el.matches("details>summary");
  const dialog = el.closest("dialog,[role=dialog],[aria-modal=true]");
  if (dialog && !search && !el.matches("[role=tab]")) return null;
  const inputType = summary
    ? "summary"
    : search
      ? "search"
      : el.matches("[role=tab]")
        ? "tab"
        : el.matches("a,[role=link]")
          ? "link"
          : "button";
  const scope = dialog
    ? "dialog"
    : el.closest("nav,[role=navigation]")
      ? "nav"
      : el.closest("form")
        ? "form"
        : el.closest("header")
          ? "header"
          : el.closest("aside")
            ? "aside"
            : el.closest("footer")
              ? "footer"
              : el.closest("main,[role=main]")
                ? "main"
                : "body";
  const event = summary
    ? "details"
    : search || inputType === "tab" || el.hasAttribute("aria-expanded")
      ? "focus"
      : "hover";
  const priority = summary
    ? 6
    : search
      ? 5
      : inputType === "tab" || el.hasAttribute("aria-expanded")
        ? 4
        : scope === "nav"
          ? 3
          : role === "button"
            ? 2
            : 1;
  if (summary && el.closest("details").hasAttribute("name")) return null;
  return { el, inputType, event, scope, priority };
}

function read(el) {
  const visible = (e) => {
    if (
      !e.isConnected ||
      !e.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    )
      return false;
    const b = e.getBoundingClientRect();
    return (
      b.width >= 2 &&
      b.height >= 2 &&
      b.right > 0 &&
      b.bottom > 0 &&
      b.top < innerHeight &&
      b.left < innerWidth
    );
  };
  if (!visible(el)) return null;
  const counts = {
    button: 0,
    link: 0,
    input: 0,
    toggle: 0,
    image: 0,
    card: 0,
    list: 0,
    heading: 0,
    navigation: 0,
    other: 0,
  };
  const root = el.getRootNode(),
    details = el.matches("summary") ? el.closest("details") : null;
  const nodes = root.querySelectorAll(
    "button,summary,[role=button],[role=tab],input,select,textarea,[role=switch],[role=checkbox],a[href],[role=link],img,[role=img],article,ul,ol,table,[role=list],h1,h2,h3,h4,[role=heading],nav,[role=navigation],dialog,[role=dialog],[role=menu],[role=tooltip]",
  );
  for (let i = 0; i < Math.min(nodes.length, 500); i++) {
    const e = nodes[i];
    if (!visible(e)) continue;
    const role = e.matches(
      "[role=switch],[role=checkbox],input[type=checkbox],input[type=radio]",
    )
      ? "toggle"
      : e.matches("input,textarea,select")
        ? "input"
        : e.matches("button,summary,[role=button],[role=tab]")
          ? "button"
          : e.matches("a,[role=link]")
            ? "link"
            : e.matches("img,[role=img]")
              ? "image"
              : e.matches("article")
                ? "card"
                : e.matches("ul,ol,table,[role=list]")
                  ? "list"
                  : e.matches("h1,h2,h3,h4,[role=heading]")
                    ? "heading"
                    : e.matches("nav,[role=navigation]")
                      ? "navigation"
                      : "other";
    counts[role]++;
  }
  const css = getComputedStyle(el);
  return {
    counts,
    focus: root.activeElement === el,
    expanded: details
      ? details.open
      : el.getAttribute("aria-expanded") === "true",
    paint: [
      css.color,
      css.backgroundColor,
      css.borderTopColor,
      css.outlineWidth,
      css.opacity,
      css.fontWeight,
      css.textDecorationLine,
      css.transform,
    ]
      .map((s) => s.slice(0, 64))
      .join("|"),
  };
}

// Transfer tags and hierarchy only. No site HTML, names, text or handlers.
// Closed native details still expose child tags to the layout engine.
function skeleton(summary) {
  const node = summary.parentElement;
  if (
    !node?.matches("details") ||
    node.querySelector("form,input,select,textarea,[contenteditable]")
  )
    return null;
  const allowed =
    "details summary p section div span ul ol li nav a button h1 h2 h3 h4 article table tr td".split(
      " ",
    );
  let n = 0;
  function copy(e, depth) {
    if (
      ++n > 140 ||
      depth > 10 ||
      e.hidden ||
      e.matches("script,style,iframe,template")
    )
      return null;
    return [
      allowed.includes(e.localName) ? e.localName : "div",
      Array.from(e.children)
        .slice(0, 50)
        .map((child) => copy(child, depth + 1))
        .filter(Boolean),
    ];
  }
  return { open: node.open, tree: copy(node, 0) };
}

async function replica(browser, handle) {
  const tree = await handle.evaluate(skeleton);
  if (!tree) return null;
  const ctx = await browser.newContext({
    javaScriptEnabled: false,
    offline: true,
    serviceWorkers: "block",
    acceptDownloads: false,
  });
  try {
    await ctx.route("**/*", (r) => r.abort());
    const p = await ctx.newPage();
    await p.evaluate(({ tree, open }) => {
      function build([tag, children]) {
        const allowed =
          "details summary p section div span ul ol li nav a button h1 h2 h3 h4 article table tr td".split(
            " ",
          );
        if (!allowed.includes(tag)) throw Error();
        const e = document.createElement(tag);
        if (tag === "a") e.setAttribute("role", "link");
        if (!children.length) e.textContent = "x";
        for (const child of children) e.append(build(child));
        return e;
      }
      const root = build(tree);
      root.open = !!open;
      document.body.append(root);
    }, tree);
    const target = p.locator("body>details>summary").first();
    const before = await target.evaluate(read);
    await target.click({ timeout: 280 });
    const after = await target.evaluate(read);
    await target.click({ timeout: 280 });
    const end = await target.evaluate(read);
    return { before, after, restored: before.expanded === end.expanded };
  } finally {
    await ctx.close();
  }
}
function clean(s) {
  if (
    !s ||
    roles.some(
      (k) =>
        !Number.isInteger(s.counts?.[k]) ||
        s.counts[k] < 0 ||
        s.counts[k] > 500,
    )
  )
    throw Error();
  return {
    focus: s.focus === true,
    expanded: s.expanded === true,
    counts: Object.fromEntries(roles.map((k) => [k, s.counts[k]])),
  };
}
function pack(item, observation) {
  const before = clean(observation.before),
    after = clean(observation.after);
  const counts = Object.fromEntries(
    roles.map((k) => [k, after.counts[k] - before.counts[k]]),
  );
  const focus = Number(after.focus) - Number(before.focus),
    expanded = Number(after.expanded) - Number(before.expanded);
  const revealed = Object.values(counts).reduce(
      (s, n) => s + Math.max(0, n),
      0,
    ),
    hidden = Object.values(counts).reduce((s, n) => s + Math.max(0, -n), 0);
  const style = observation.before.paint !== observation.after.paint;
  return {
    ...item,
    origin: item.event === "details" ? "replica" : "page",
    before,
    after,
    delta: {
      counts,
      focus,
      expanded,
      style,
      hidden,
      revealed,
      changed: !!(style || focus || expanded || revealed || hidden),
    },
    restored: observation.restored === true,
  };
}

export async function interactions(
  page,
  objects,
  guard,
  expected,
  probe = null,
) {
  const start = performance.now(),
    items = [];
  let blocked = 0;
  let lock;
  const result = () => ({
    mode: "offline-observe",
    items,
    ms: elapsed(start),
    blocked,
  });
  const context = page.context(),
    browser = context.browser(),
    handles = [];
  try {
    if (!browser || !guard?.pause || expected !== page.url()) return result();
    guard.pause();
    await context.route("**/*", (route) => {
      blocked++;
      return route.abort("blockedbyclient");
    });
    await context.setOffline(true);
    const doc = await page.evaluateHandle(protect);
    handles.push(doc);
    lock = doc;
    const targets = [];
    for (const [index, { box, role, source }] of objects.items.entries()) {
      if (!["button", "link", "input"].includes(role) || source === "iframe")
        continue;
      targets.push({ index, box, role });
    }
    if (!targets.length) return result();
    const list = [];
    for (const t of targets.slice(0, 32)) {
      if (elapsed(start) > 300) break;
      const found = await page.evaluateHandle(locate, t);
      handles.push(found);
      const data = await found.evaluate(
        (v) => v && [v.scope, v.inputType, v.event, v.priority],
      );
      if (
        !data ||
        !scopes.includes(data[0]) ||
        !types.includes(data[1]) ||
        !["details", "hover", "focus"].includes(data[2])
      )
        continue;
      const [scope, inputType, event, priority] = data;
      list.push({ item: { ...t, scope, inputType, event }, priority, found });
    }
    const seen = new Set();
    list.sort((a, b) => b.priority - a.priority);
    const ordered = list.filter(({ item: i }) => {
      const k = i.inputType + i.scope;
      if (seen.has(k)) return false;
      seen.add(k);
      return true;
    });
    for (const { item, found } of [
      ...ordered,
      ...list.filter((x) => !ordered.includes(x)),
    ]) {
      if (items.length >= 5 || elapsed(start) > 1000 || expected !== page.url())
        break;
      try {
        const handle = (await found.getProperty("el")).asElement();
        if (!handle) continue;
        handles.push(handle);
        const current = await page.evaluateHandle(locate, item);
        handles.push(current);
        if (!(await handle.evaluate((el, v) => el === v?.el, current)))
          continue;
        if (item.event === "details") {
          const observation = await replica(browser, handle);
          if (observation) items.push(pack(item, observation));
          continue;
        }
        const before = await handle.evaluate(read);
        if (!before) continue;
        if (item.event === "focus" && !before.focus)
          await handle.evaluate((e) => e.focus({ preventScroll: true }));
        else {
          item.event = "hover";
          const [x, y, w, h] = item.box;
          const size = await page.evaluate(() => [innerWidth, innerHeight]);
          await page.mouse.move((x + w / 2) * size[0], (y + h / 2) * size[1]);
        }
        await page.waitForTimeout(65);
        if (
          page.url() !== expected ||
          !(await doc.evaluate((d) => d.doc === document))
        )
          break;
        const after = await handle.evaluate(read);
        if (item.event === "focus")
          await handle.evaluate((e) => {
            if (e.matches(":focus")) e.blur();
          });
        else await page.mouse.move(-1, -1);
        await page.waitForTimeout(18);
        const end = await handle.evaluate(read);
        const restored = !!(
          end &&
          end.focus === before.focus &&
          end.expanded === before.expanded &&
          JSON.stringify(end.counts) === JSON.stringify(before.counts)
        );
        items.push(pack(item, { before, after, restored }));
        if (!restored) break;
      } catch {
        break;
      }
    }
  } catch {
  } finally {
    if (lock && probe?.targets?.length && page.url() === expected) {
      probe.effect = await page
        .evaluate(observePurpose, { lock, targets: probe.targets })
        .catch(() => null);
    }
    await Promise.allSettled(handles.map((h) => h.dispose()));
  }
  return result();
}
