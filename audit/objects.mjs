// No interaction or page mutation. The earlier masked frame stays in memory
// until it is verified against the same document and a newly active dialog.
import { createHash } from "node:crypto";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { regions } from "./regions.mjs";
import { inspect } from "./checks.mjs";

const elapsed = (start) => Math.round(performance.now() - start);
const sha = (bytes) => createHash("sha256").update(bytes).digest("hex");
const blocked = (parts) =>
  parts.items.some((i) => i.kind === "dialog" && i.blocking);

export async function maskedCapture(
  page,
  early = false,
  strict = false,
  onFallback,
) {
  const fields = strict
    ? "input:not([type=hidden]),textarea,select,[contenteditable]:not([contenteditable=false]),[role=textbox],[role=searchbox]"
    : [
        'input[type=password],input[type=email],input[type=tel],input[autocomplete="one-time-code"]',
        "input:not([type=hidden],[type=button],[type=submit],[type=reset],[type=image],[type=checkbox],[type=radio],:placeholder-shown)",
        "textarea:not(:placeholder-shown),select,[contenteditable]:not([contenteditable=false])",
      ].join(",");
  const options = {
    timeout: early ? 1100 : 6500,
    animations: strict ? "allow" : "disabled",
    caret: "hide",
    maskColor: "#b7bcca",
    mask: page.frames().map((f) => f.locator(fields)),
  };
  try {
    return await page.screenshot(options);
  } catch (error) {
    // After a frame replaces its document, the cached mask stylesheet may
    // fail to attach. Keep the input mask and cover all embedded documents.
    if (
      early ||
      page.frames().length < 2 ||
      !String(error?.message).includes(
        "Sharing constructed stylesheets in multiple documents",
      )
    )
      throw error;
    const bytes = await page.screenshot({
      ...options,
      mask: [page.locator(fields), page.locator("iframe,frame")],
    });
    onFallback?.();
    return bytes;
  }
}

// Keep references in a handle in the original JS execution context. A reload,
// even to the identical URL, invalidates the handle. Return only counters.
function reference() {
  const width = innerWidth,
    height = innerHeight,
    x = scrollX,
    y = scrollY,
    url = location.href;
  const visible = (el) =>
    el.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const anchors = [];
  let content = 0;
  const items = document.querySelectorAll(
    "main,article h1,h1,h2,h3,p,a[href],button,img,li,table,canvas,video,input,textarea",
  );
  for (let i = 0; i < Math.min(items.length, 600) && anchors.length < 80; i++) {
    const el = items[i],
      b = el.getBoundingClientRect();
    if (
      b.width < 14 ||
      b.height < 10 ||
      b.left < 0 ||
      b.top < 0 ||
      b.top >= height ||
      b.left >= width ||
      !visible(el)
    )
      continue;
    if (el.matches("img") && (!el.complete || !el.naturalWidth)) continue;
    const hit = document.elementFromPoint(
      Math.min(width - 1, b.left + b.width / 2),
      Math.min(height - 1, b.top + b.height / 2),
    );
    if (!hit || !el.contains(hit)) continue;
    if (
      !el.closest("header,nav,footer,[aria-busy=true]") &&
      b.top + b.height > height * 0.12 &&
      !el.matches("main")
    )
      content++;
    anchors.push({ el, b });
  }
  return (initial) => {
    if (location.href !== url) return { reason: "url_changed" };
    if (
      width !== innerWidth ||
      height !== innerHeight ||
      Math.abs(scrollX - x) > 3 ||
      Math.abs(scrollY - y) > 3
    )
      return { reason: "layout_changed" };
    if (initial) {
      if (
        document.querySelector("dialog:modal") ||
        Array.from(document.querySelectorAll("[aria-modal=true]")).some(visible)
      )
        return { reason: "already_modal" };
      const hit = document.elementFromPoint(width / 2, height / 2);
      for (let p = hit; p && p !== document.body; p = p.parentElement) {
        const b = p.getBoundingClientRect();
        if (
          p.matches("[role=progressbar],[aria-busy=true]") ||
          (getComputedStyle(p).position === "fixed" &&
            b.width * b.height > width * height * 0.6)
        )
          return { reason: "obscured" };
      }
    }
    if (anchors.length < 3 || content < 2)
      return { reason: "insufficient_content" };
    let matched = 0;
    for (const { el, b } of anchors) {
      if (!el.isConnected || !visible(el)) continue;
      const c = el.getBoundingClientRect();
      if (
        ["width", "height", "top", "left"].every(
          (k) => Math.abs(c[k] - b[k]) <= Math.max(8, width * 0.015),
        )
      )
        matched++;
    }
    const valid = matched >= 3 && matched >= anchors.length * 0.65;
    return {
      matched,
      anchors: anchors.length,
      reason: valid ? "matched" : "layout_changed",
    };
  };
}

export async function beforeModal(page, status = 200) {
  const start = performance.now();
  let ref;
  const fail = async (reason) => {
    await ref?.dispose().catch(() => {});
    return { reason, ms: elapsed(start) };
  };
  try {
    if (status >= 400) return fail("response_error");
    ref = await page.evaluateHandle(reference);
    const first = await ref.evaluate((check) => check(true));
    if (first.reason !== "matched") return fail(first.reason);
    const frames = page.frames();
    const raw = await maskedCapture(page, true, true);
    const at = performance.now();
    if (
      raw.length <
      Math.max(3000, raw.readUInt32BE(16) * raw.readUInt32BE(20) * 0.008)
    )
      return fail("low_detail");
    if (page.frames().some((f) => !frames.includes(f)))
      return fail("frame_changed");
    const second = await ref.evaluate((check) => check(true));
    if (second.reason !== "matched") return fail(second.reason);
    const s = await page.evaluate(inspect);
    if (
      s.blank ||
      /just a moment|access denied|verify you are human|attention required!|잠시만 기다리|captcha/i.test(
        s.title,
      )
    )
      return fail("insufficient_content");
    if (s.evidence.focus || blocked(await regions(page)))
      return fail("already_modal");
    return { ref, raw, at, ms: elapsed(start) };
  } catch {
    return fail("unavailable");
  }
}

const roles = new Set(
  "button link input toggle image card list heading navigation other".split(
    " ",
  ),
);
function scan() {
  const w = innerWidth,
    h = innerHeight,
    start = performance.now(),
    items = [],
    roots = [document];
  const expired = () => performance.now() - start > 40;
  let visited = 0;
  function label(el) {
    if (
      el.matches(
        "[role=switch],[role=checkbox],[role=radio],input[type=checkbox],input[type=radio]",
      )
    )
      return "toggle";
    if (
      el.matches(
        "button,[role=button],input:is([type=button],[type=submit],[type=reset],[type=image]),summary",
      )
    )
      return "button";
    if (
      el.matches(
        "input:not([type=hidden]),textarea,select,[role=textbox],[role=searchbox],[role=combobox],[contenteditable]:not([contenteditable=false])",
      )
    )
      return "input";
    if (el.matches("a[href],[role=link]")) return "link";
    if (el.matches("img,[role=img],video,canvas")) return "image";
    if (el.matches("h1,h2,h3,h4,h5,h6,[role=heading]")) return "heading";
    if (el.matches("nav,[role=navigation]")) return "navigation";
    if (el.matches("ul,ol,table,[role=list],[role=listbox],[role=grid]"))
      return "list";
    if (
      el.matches("article,[role=article],li,[role=listitem]") &&
      el.querySelector("img,h2,h3,h4,[role=heading],button")
    )
      return "card";
    if (el.matches("dialog[open],[role=dialog],[role=alertdialog],form"))
      return "other";
  }
  for (let r = 0; r < roots.length && !expired(); r++) {
    const root = roots[r];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_ELEMENT);
    let el;
    while ((el = walker.nextNode()) && visited++ < 6500 && items.length < 180) {
      if (visited % 32 === 0 && expired()) break;
      if (el.shadowRoot && roots.length < 28) roots.push(el.shadowRoot);
      const role = label(el);
      if (
        !role ||
        !el.checkVisibility({
          opacityProperty: true,
          visibilityProperty: true,
        }) ||
        el.parentElement?.closest(
          "[contenteditable]:not([contenteditable=false]),textarea,select",
        )
      )
        continue;
      const b = el.getBoundingClientRect();
      let l = Math.max(0, b.left),
        t = Math.max(0, b.top),
        right = Math.min(w, b.right),
        bottom = Math.min(h, b.bottom);
      if (right - l < 6 || bottom - t < 6) continue;
      for (
        let parent = el.parentElement || root.host;
        parent;
        parent = parent.parentElement || parent.getRootNode().host
      ) {
        const style = getComputedStyle(parent);
        if (style.overflowX === "visible" && style.overflowY === "visible")
          continue;
        const p = parent.getBoundingClientRect();
        if (style.overflowX !== "visible") {
          l = Math.max(l, p.left);
          right = Math.min(right, p.right);
        }
        if (style.overflowY !== "visible") {
          t = Math.max(t, p.top);
          bottom = Math.min(bottom, p.bottom);
        }
      }
      if (
        right - l < 6 ||
        bottom - t < 6 ||
        (right - l) * (bottom - t) < b.width * b.height * 0.35
      )
        continue;
      const u = (right + l) / 2,
        v = (t + bottom) / 2;
      const hit = root.elementFromPoint(u, v);
      if (!hit || !el.contains(hit)) continue;
      let visible = true;
      for (let host = root.host; host; host = host.getRootNode().host) {
        if (host.getRootNode().elementFromPoint(u, v) !== host) {
          visible = false;
          break;
        }
      }
      if (!visible) continue;
      const css = getComputedStyle(el);
      const n = (v, limit = 4096) =>
        Math.min(limit, Math.max(0, Number.parseFloat(v) || 0));
      const background = css.backgroundColor;
      const alpha = background.startsWith("rgba(")
        ? n(background.split(",").at(-1), 1)
        : background.includes("/")
          ? n(background.split("/").at(-1), 1)
          : 1;
      const radius = css.borderTopLeftRadius;
      items.push({
        role,
        style: [
          n(css.fontSize),
          n(css.borderTopWidth),
          radius.endsWith("%")
            ? Math.min(4096, (n(radius) * b.width) / 100)
            : n(radius),
          alpha,
          n(css.fontWeight, 1000),
        ],
        shadow: r > 0,
        box: [l / w, t / h, (right - l) / w, (bottom - t) / h],
      });
    }
  }
  return items;
}

async function candidates(frame, depth = 0) {
  if (depth > 4) return [];
  const main = !frame.parentFrame();
  let items = await frame.evaluate(scan);
  if (!Array.isArray(items)) return [];
  items = items
    .slice(0, 180)
    .filter(
      (i) =>
        roles.has(i?.role) &&
        Array.isArray(i.style) &&
        i.style.length === 5 &&
        i.style.every(Number.isFinite) &&
        Array.isArray(i.box) &&
        i.box.length === 4 &&
        i.box.every(Number.isFinite),
    )
    .map((i) => ({
      role: i.role,
      style: i.style,
      source: i.shadow === true ? "shadow" : main ? "document" : "iframe",
      box: i.box,
    }));
  for (let child = frame; child.parentFrame(); child = child.parentFrame()) {
    if (++depth > 4) return [];
    const node = await child.frameElement();
    try {
      const boxes = await node.evaluate(
        (el, boxes) => {
          if (
            !el.checkVisibility({
              opacityProperty: true,
              visibilityProperty: true,
            })
          )
            return [];
          const b = el.getBoundingClientRect(),
            sx = b.width / Math.max(1, el.offsetWidth),
            sy = b.height / Math.max(1, el.offsetHeight);
          return boxes.map(([x, y, w, h]) => {
            const left = b.left + (el.clientLeft + x * el.clientWidth) * sx,
              top = b.top + (el.clientTop + y * el.clientHeight) * sy;
            const l = Math.max(0, left),
              t = Math.max(0, top),
              r = Math.min(innerWidth, left + w * el.clientWidth * sx),
              d = Math.min(innerHeight, top + h * el.clientHeight * sy);
            if (
              r - l < 6 ||
              d - t < 6 ||
              el.getRootNode().elementFromPoint((l + r) / 2, (t + d) / 2) !== el
            )
              return null;
            return [
              l / innerWidth,
              t / innerHeight,
              (r - l) / innerWidth,
              (d - t) / innerHeight,
            ];
          });
        },
        items.map((i) => i.box),
      );
      items = items
        .map((i, k) => ({ ...i, box: boxes[k] }))
        .filter((i) => i.box);
    } finally {
      await node.dispose().catch(() => {});
    }
  }
  return items;
}
export async function objectItems(page, modal = null) {
  const work = page
    .frames()
    .slice(0, 13)
    .map((frame) => candidates(frame).catch(() => []));
  let timer;
  try {
    const groups = await Promise.race([
      Promise.all(work),
      new Promise((resolve) => {
        timer = setTimeout(() => resolve([]), 340);
      }),
    ]);
    const valid = groups.flat().filter((i) => {
      if (
        !roles.has(i?.role) ||
        !Array.isArray(i?.box) ||
        i.box.length !== 4 ||
        !i.box.every(Number.isFinite)
      )
        return false;
      const [x, y, w, h] = i.box;
      return (
        x >= 0 &&
        y >= 0 &&
        w > 0 &&
        h > 0 &&
        x + w <= 1.000001 &&
        y + h <= 1.000001
      );
    });
    const seen = new Set();
    return valid
      .filter((i) => {
        const key = i.role + i.box.map((x) => Math.round(x * 10000)).join(",");
        if (seen.has(key)) return false;
        seen.add(key);
        return true;
      })
      .slice(0, 120)
      .map((i) => {
        const [x, y, w, h] = i.box,
          [u, v, a, b] = modal || [0, 0, 0, 0];
        return {
          ...i,
          modal:
            x + w / 2 >= u &&
            x + w / 2 <= u + a &&
            y + h / 2 >= v &&
            y + h / 2 <= v + b,
        };
      });
  } finally {
    clearTimeout(timer);
  }
}

export async function finishObjects(
  page,
  dir,
  early,
  after,
  modal,
  valid = true,
) {
  const start = performance.now(),
    gapMs = early.at ? elapsed(early.at) : undefined;
  const items = await objectItems(page, modal).catch(() => []);
  const itemMs = elapsed(start);
  const result = (reason, meta = {}) => {
    const ms = early.ms + elapsed(start);
    return {
      items,
      ms,
      transition: {
        available: reason === "matched",
        ms: ms - itemMs,
        reason,
        ...meta,
      },
    };
  };
  try {
    if (!modal) return result("no_modal");
    if (!valid) return result("invalid_final");
    if (!early.ref) return result(early.reason);
    if (gapMs < 1 || gapMs > 15000) return result("timing");
    const matched = await early.ref.evaluate((check) => check(false));
    if (matched.reason !== "matched") return result(matched.reason);
    const beforeHash = sha(early.raw),
      afterSha = sha(after);
    if (beforeHash === afterSha) return result("unchanged");
    if (!early.raw.subarray(16, 24).equals(after.subarray(16, 24)))
      return result("layout_changed");
    await writeFile(join(dir, "before.png"), early.raw, {
      mode: 0o600,
      flag: "wx",
    });
    return result("matched", {
      gapMs,
      matched: matched.matched,
      anchors: matched.anchors,
      sha: beforeHash,
      afterSha,
    });
  } catch {
    return result("unavailable");
  } finally {
    await early.ref?.dispose().catch(() => {});
  }
}
