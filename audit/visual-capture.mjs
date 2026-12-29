/** Isolated, read-only viewport capture for a local UI comparison. */
import { pathToFileURL } from "node:url";
import { createGuard } from "./guard.mjs";
import { launch } from "./qa.mjs";
import { waitForContent } from "./readiness.mjs";

const policy = {
  localOnly: true,
  allowLocal: true,
  appPort: Number(process.env.FRAMEPICK_PORT || 4699),
  trackingPort: Number(process.env.FRAMEPICK_TRACKING_PORT || 4807),
};

class CaptureError extends Error {}

// Returns small, visible UI samples only. Never include form values, hrefs,
// inline markup, URLs or request and response data in the inspection report.
function inspect() {
  const elements = [],
    overflow = [];
  const root = document.documentElement;
  const viewportWidth = root.clientWidth;
  const overflowX = Math.max(0, root.scrollWidth - viewportWidth);
  const controls =
    "button,summary,a[href],label,input,select,textarea,[role=button],[role=tab]";
  const important = controls + ",h1,h2,h3,h4,h5,h6,img,[role=heading]";
  const regions = "header,main,nav,section,footer,aside,form,article,dialog";
  const visited = new Set();
  const round = (n) => Math.round(n * 10) / 10;
  function labelOf(el) {
    const ownText =
      el.closest("[contenteditable]") ||
      el.matches("input,select,textarea") ||
      el.querySelector("textarea,[contenteditable]")
        ? ""
        : el.innerText?.trim();
    const name =
      el.getAttribute("aria-label") ||
      el.getAttribute("alt") ||
      el.getAttribute("placeholder") ||
      ownText?.split("\n")[0] ||
      el.tagName;
    const clean = name.replace(/\s+/g, " ").trim();
    if (/:\/\/|\?\S+=|@|(?:password|key|token|secret)\s*[:=]/i.test(clean)) {
      return el.localName;
    }
    return clean.slice(0, 60);
  }
  function ownScroll(el) {
    for (
      let p = el.parentElement;
      p && p !== document.body && p !== root;
      p = p.parentElement
    ) {
      if (getComputedStyle(p).overflowX !== "visible") return true;
    }
    return false;
  }
  function add(el, essential) {
    if (
      visited.has(el) ||
      !el.checkVisibility({ visibilityProperty: true, opacityProperty: true })
    )
      return;
    visited.add(el);
    const r = el.getBoundingClientRect();
    if (r.width < 2 || r.height < 2 || r.bottom <= 0 || r.top >= innerHeight)
      return;
    const box = {
      x: round(r.x),
      y: round(r.y),
      w: round(r.width),
      h: round(r.height),
    };
    const excess = Math.ceil(Math.max(-r.left, r.right - viewportWidth));
    if (
      excess > 1 &&
      overflow.length < 18 &&
      (overflowX > 1 || el.matches(controls)) &&
      !ownScroll(el) &&
      !el.closest("[inert],[aria-hidden=true]") &&
      (r.left >= 0 || r.right > 0)
    ) {
      const label = labelOf(el);
      if (
        !overflow.some(
          (row) =>
            row.label === label && row.excess === excess && row.y === box.y,
        )
      )
        overflow.push({ label, ...box, excess });
    }
    if (elements.length >= 180 || r.right <= 0 || r.left >= viewportWidth)
      return;
    const css = getComputedStyle(el);
    if (
      !essential &&
      !el.matches(regions) &&
      !Array.from(el.childNodes).some(
        (child) =>
          child.nodeType === Node.TEXT_NODE && child.textContent.trim(),
      )
    )
      return;
    // For carousels and offcanvas navigation, measuring even children outside
    // their scrollport is misleading. Require a visible point on the element.
    if (css.pointerEvents !== "none") {
      const x = (Math.max(0, r.left) + Math.min(viewportWidth, r.right)) / 2;
      const y = (Math.max(0, r.top) + Math.min(innerHeight, r.bottom)) / 2;
      const hit = document.elementFromPoint(x, y);
      if (!hit || !el.contains(hit)) return;
    }
    elements.push({
      label: labelOf(el),
      tag: el.localName,
      ...box,
      fontSize: css.fontSize,
      textAlign: css.textAlign,
      textTransform: css.textTransform,
      textDecorationLine: css.textDecorationLine,
      translate: css.translate,
      lineHeight: css.lineHeight,
      fontWeight: css.fontWeight,
      color: css.color,
      background: css.backgroundColor,
      padding: css.padding,
      gap: css.gap,
      radius: css.borderRadius,
    });
  }
  for (const selector of [
    important,
    regions,
    "p,li,div,span,th,td,small,time,strong",
  ]) {
    for (const el of document.querySelectorAll(selector)) {
      if (visited.size >= 4000 || elements.length >= 180) break;
      add(el, selector === important);
    }
  }
  return { elements, overflowX, overflow };
}

// Run this in an isolated blank document. The captured application's JS never
// receives screenshots. Group nearby changes into bounded viewport rectangles.
async function changes({ frames, width, height }) {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  async function pixels(frame) {
    const buffer = Uint8Array.fromBase64(frame);
    const bitmap = await createImageBitmap(
      new Blob([buffer], { type: "image/png" }),
    );
    ctx.drawImage(bitmap, 0, 0);
    bitmap.close();
    return ctx.getImageData(0, 0, width, height).data;
  }
  const first = await pixels(frames[0]),
    second = await pixels(frames[1]);
  const tile = 12,
    nx = Math.ceil(width / tile),
    ny = Math.ceil(height / tile);
  const active = new Uint8Array(nx * ny);
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++) {
      const i = (y * width + x) * 4;
      if (
        Math.abs(first[i] - second[i]) > 10 ||
        Math.abs(first[i + 1] - second[i + 1]) > 10 ||
        Math.abs(first[i + 2] - second[i + 2]) > 10
      ) {
        active[Math.floor(y / tile) * nx + Math.floor(x / tile)] = 1;
      }
    }
  }
  const boxes = [];
  for (let i = 0; i < active.length; i++) {
    if (!active[i]) continue;
    const queue = [i];
    active[i] = 0;
    let left = nx,
      top = ny,
      right = 0,
      bottom = 0;
    for (let j = 0; j < queue.length; j++) {
      const x = queue[j] % nx,
        y = Math.floor(queue[j] / nx);
      left = Math.min(left, x);
      top = Math.min(top, y);
      right = Math.max(right, x + 1);
      bottom = Math.max(bottom, y + 1);
      for (let yy = Math.max(0, y - 1); yy <= Math.min(ny - 1, y + 1); yy++) {
        for (let xx = Math.max(0, x - 1); xx <= Math.min(nx - 1, x + 1); xx++) {
          const p = yy * nx + xx;
          if (active[p]) {
            active[p] = 0;
            queue.push(p);
          }
        }
      }
    }
    const x = left * tile,
      y = top * tile;
    boxes.push({
      x,
      y,
      w: Math.min(width, right * tile) - x,
      h: Math.min(height, bottom * tile) - y,
    });
  }
  return boxes.sort((a, b) => b.w * b.h - a.w * a.h).slice(0, 24);
}

async function settle(page, pending) {
  await waitForContent(page, "", () => {});
  await page.waitForLoadState("load", { timeout: 2200 }).catch(() => {});
  // Background streams can stay open forever. Bound the wait for ordinary
  // fetch/XHR responses, including app shells that render before GET data.
  const budget = performance.now() + 2200;
  do {
    await page.waitForTimeout(100);
  } while (pending.size && performance.now() < budget);
  await page
    .waitForFunction(
      () => {
        if (document.fonts.status !== "loaded") return false;
        return !Array.from(
          document.querySelectorAll('[aria-busy="true"],[role=progressbar]'),
        ).some((el) => {
          const r = el.getBoundingClientRect();
          return (
            r.width > 0 &&
            r.height > 0 &&
            r.top < innerHeight &&
            r.bottom > 0 &&
            el.checkVisibility({
              visibilityProperty: true,
              opacityProperty: true,
            })
          );
        });
      },
      null,
      { timeout: 2500, polling: 100 },
    )
    .catch(() => {});
  await page.evaluate(() =>
    window.scrollTo({ top: 0, left: 0, behavior: "instant" }),
  );
  await page.waitForTimeout(140);
}

export async function capture({ url, width, height } = {}) {
  if (
    !Number.isInteger(width) ||
    !Number.isInteger(height) ||
    width < 320 ||
    width > 2560 ||
    height < 320 ||
    height > 3000
  ) {
    throw new CaptureError(
      "너비는 320~2560px, 높이는 320~3000px로 설정하세요.",
    );
  }
  const invalid =
    "비밀번호나 토큰이 없는 로컬 개발 서버의 HTTP 주소와 포트를 확인하세요.";
  if (
    typeof url !== "string" ||
    url.length > 2048 ||
    URL.parse(url)?.port === "5054"
  )
    throw new CaptureError(invalid);
  const guard = await createGuard(url, policy).catch(() => {
    throw new CaptureError(invalid);
  });
  const origin = new URL(guard.url).origin;
  let browser,
    blocked = 0;
  try {
    browser = await launch("chromium", guard.proxy);
    const context = await browser.newContext({
      viewport: { width, height },
      locale: "ko-KR",
      deviceScaleFactor: 1,
      reducedMotion: "reduce",
      acceptDownloads: false,
      serviceWorkers: "block",
    });
    await context.route("**/*", (route) => {
      const r = route.request();
      if (
        new URL(r.url()).origin === origin &&
        ["GET", "HEAD"].includes(r.method())
      ) {
        return route.continue();
      }
      blocked++;
      return route.abort("blockedbyclient");
    });
    await context.routeWebSocket("**/*", (ws) => {
      blocked++;
      return ws.close();
    });
    const page = await context.newPage();
    context.on("page", (popup) => {
      if (popup !== page) void popup.close().catch(() => {});
    });
    const pending = new Set();
    page.on("request", (r) => {
      if (["xhr", "fetch"].includes(r.resourceType())) pending.add(r);
    });
    for (const event of ["requestfinished", "requestfailed"])
      page.on(event, (r) => pending.delete(r));
    page.setDefaultTimeout(4000);
    const response = await page.goto(guard.url, {
      waitUntil: "domcontentloaded",
      timeout: 11000,
    });
    if (!response?.ok() || new URL(page.url()).origin !== origin) {
      throw new CaptureError(
        "페이지를 열 수 없습니다. 로컬 경로와 응답 상태를 확인하세요.",
      );
    }
    await settle(page, pending);
    const shot = () =>
      page.screenshot({
        type: "png",
        animations: "disabled",
        caret: "hide",
        scale: "css",
      });
    let prior = await shot();
    await page.waitForTimeout(270);
    let final = await shot();
    if (!prior.equals(final)) {
      // A single transition might be delayed rendering. Keep the final pair.
      prior = final;
      await page.waitForTimeout(310);
      final = await shot();
    }
    if (
      new URL(page.url()).origin !== origin ||
      final.readUInt32BE(16) !== width ||
      final.readUInt32BE(20) !== height
    )
      throw new CaptureError(
        "캡처 중 페이지가 변경되었습니다. 다시 시도하세요.",
      );
    const stats = await page.evaluate(inspect);
    const png = final.toString("base64");
    let unstable = [];
    if (!prior.equals(final)) {
      const viewer = await browser.newPage({
        viewport: { width: 320, height: 320 },
      });
      unstable = await viewer.evaluate(changes, {
        frames: [prior.toString("base64"), png],
        width,
        height,
      });
    }
    return { png, width, height, ...stats, unstable, blocked };
  } finally {
    await browser?.close().catch(() => {});
    await guard.close();
  }
}

if (
  process.argv[1] &&
  import.meta.url === pathToFileURL(process.argv[1]).href
) {
  try {
    let input = "";
    process.stdin.setEncoding("utf8");
    for await (const chunk of process.stdin) {
      input += chunk;
      if (input.length > 16384)
        throw new CaptureError("주소와 화면 크기를 확인하세요.");
    }
    const result = await capture(JSON.parse(input));
    process.stdout.write(JSON.stringify(result));
  } catch (error) {
    const message =
      error instanceof CaptureError
        ? error.message
        : error.name === "TimeoutError"
          ? "캡처 시간이 초과됐습니다. 개발 서버가 준비되면 다시 시도하세요."
          : "화면을 캡처하지 못했습니다. 로컬 서버와 Chromium 설치 상태를 확인하세요.";
    process.stdout.write(JSON.stringify({ error: message }));
  }
}
