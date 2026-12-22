// Local-only, explicitly completed demonstrations. No page content, credentials,
// field values, key strokes, screenshots or addresses are part of the output.
import { chromium } from "playwright";
import { fileURLToPath } from "node:url";
import { createInterface } from "node:readline";
import { validateTarget } from "./guard.mjs";

const MAX_ACTIONS = 32,
  MAX_MS = 120000;
const invalid = "포트가 포함된 로컬 HTTP 개발 주소만 사용할 수 있습니다.";
const cancelled = "시연을 취소했습니다. 기록을 내보내지 않았습니다.";

export async function demoURL(value) {
  if (
    typeof value !== "string" ||
    value.length > 2048 ||
    !/^http:\/\/(?:127\.0\.0\.1|localhost|\[::1\]):[1-9]\d{3,4}(?:\/[^?#]*)?$/.test(
      value,
    )
  )
    throw Error(invalid);
  const url = await validateTarget(value, {
    allowLocal: true,
    appPort: Number(process.env.FRAMEPICK_PORT || 4699),
    trackingPort: Number(process.env.FRAMEPICK_TRACKING_PORT || 4807),
  });
  return new URL(url);
}

// Executed through an isolated Chromium world. There is no public binding or
// page-visible recorder state. A synthetic dispatchEvent() is never a sample.
function install(limit) {
  const records = [];
  const roles =
    "button link input toggle image card list heading navigation other".split(
      " ",
    );
  const selector =
    "button,a[href],summary,textarea,select,input,[role=button],[role=tab],[role=switch],[role=checkbox],[role=radio],[contenteditable=true]";
  const rootOf = (e) => e.getRootNode();
  function control(event) {
    if (!event.isTrusted || records.length >= limit) return;
    const el = event
      .composedPath()
      .find((e) => e instanceof Element && e.matches(selector));
    if (
      !el ||
      el.matches(
        ":disabled,[aria-disabled=true],[type=submit],[type=reset],[type=file],[type=image],[download],[autocomplete]:not([autocomplete=off],[autocomplete=on])",
      )
    )
      return;
    const form = el.form || el.closest("form");
    if (
      form?.querySelector(
        "input[type=password],input[type=email],input[type=tel],input[type=file],[autocomplete*=password],[autocomplete=one-time-code],[autocomplete^=cc-]",
      )
    )
      return;
    if (
      el.matches("input") &&
      !["text", "search", "radio", "checkbox", "button"].includes(el.type)
    )
      return;
    if (el.matches("a") && !/^https?:$/.test(el.protocol)) return;
    return el;
  }
  function type(el) {
    if (el.matches("[role=tab]")) return "tab";
    if (el.matches("a")) return "link";
    if (el.matches("summary")) return "summary";
    if (el.matches("select")) return "select";
    if (el.matches("textarea")) return "textarea";
    if (el.matches("input[type=radio],[role=radio]")) return "radio";
    if (el.matches("input[type=checkbox],[role=checkbox],[role=switch]"))
      return "checkbox";
    if (el.matches("input[type=search]")) return "search";
    if (el.matches("input:not([type=button]),[contenteditable=true]"))
      return "text";
    return "button";
  }
  function roleOf(type) {
    return type === "link"
      ? "link"
      : ["radio", "checkbox"].includes(type)
        ? "toggle"
        : ["textarea", "text", "select", "search"].includes(type)
          ? "input"
          : "button";
  }
  function scope(el) {
    for (const [name, css] of [
      ["dialog", "dialog,[role=dialog],[aria-modal=true]"],
      ["nav", "nav,[role=navigation]"],
      ["form", "form"],
      ["header", "header"],
      ["aside", "aside"],
      ["footer", "footer"],
      ["main", "main,[role=main]"],
    ]) {
      if (el.closest(css)) return name;
    }
    return "body";
  }
  function box(el) {
    if (
      !el.isConnected ||
      !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    )
      return;
    const b = el.getBoundingClientRect(),
      x = Math.max(0, b.x),
      y = Math.max(0, b.y),
      w = Math.min(innerWidth, b.right) - x,
      h = Math.min(innerHeight, b.bottom) - y;
    if (w < 2 || h < 2) return;
    return [x / innerWidth, y / innerHeight, w / innerWidth, h / innerHeight];
  }
  function state(el) {
    const counts = Object.fromEntries(roles.map((k) => [k, 0]));
    const root = rootOf(el),
      nodes = (
        root.nodeType === 9 || root.host ? root : document
      ).querySelectorAll(
        selector +
          ",img,[role=img],article,ul,ol,table,[role=list],h1,h2,h3,h4,[role=heading],nav,[role=navigation],dialog,[role=dialog],[role=menu],[role=tooltip]",
      );
    for (let i = 0; i < Math.min(nodes.length, 500); i++) {
      const e = nodes[i];
      if (
        !box(e) ||
        e.matches(
          "input[type=password],input[type=file],input[type=email],input[type=tel]",
        )
      )
        continue;
      const role = e.matches(selector)
        ? roleOf(type(e))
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
    return {
      focus: root.activeElement === el,
      expanded: el.matches("summary")
        ? el.parentElement?.open === true
        : el.getAttribute("aria-expanded") === "true",
      counts,
    };
  }
  let pointer, edit, waiting;
  function start(el) {
    const b = box(el);
    if (!b) return;
    return { el, box: b, before: state(el) };
  }
  function commit(row) {
    if (!row || records.length >= limit) return;
    const { el, box, before, event, inputType, scope: section } = row;
    const after = state(el);
    const counts = Object.fromEntries(
      roles.map((k) => [k, after.counts[k] - before.counts[k]]),
    );
    const revealed = Object.values(counts).reduce(
      (s, n) => s + Math.max(0, n),
      0,
    );
    const hidden = Object.values(counts).reduce(
      (s, n) => s + Math.max(0, -n),
      0,
    );
    const focus = Number(after.focus) - Number(before.focus),
      expanded = Number(after.expanded) - Number(before.expanded);
    records.push({
      index: records.length,
      role: roleOf(inputType),
      inputType,
      scope: section,
      box,
      event,
      origin: "demo",
      before,
      after,
      delta: {
        counts,
        focus,
        expanded,
        revealed,
        hidden,
        style: false,
        changed: !!(
          focus ||
          expanded ||
          revealed ||
          hidden ||
          event === "toggle" ||
          event === "select" ||
          event === "type"
        ),
      },
      restored: false,
    });
  }
  function flush() {
    if (waiting) {
      clearTimeout(waiting.timer);
      commit(waiting);
      waiting = null;
    }
  }
  function complete(candidate, event) {
    if (!candidate) return;
    flush();
    const { el } = candidate;
    waiting = {
      ...candidate,
      event,
      inputType: type(el),
      scope: scope(el),
      timer: setTimeout(flush, 110),
    };
  }
  function doneEditing() {
    if (edit?.typed) complete(edit, "type");
    edit = null;
  }
  function on(name, callback) {
    window.addEventListener(
      name,
      (e) => {
        if (!e.isTrusted) return;
        const el = control(e);
        if (el) callback(el, e);
      },
      true,
    );
  }
  on("pointerdown", (el) => {
    if (edit?.el !== el) doneEditing();
    flush();
    pointer = start(el);
  });
  on("focusin", (el) => {
    if (edit?.el === el) return;
    doneEditing();
    if (roleOf(type(el)) === "input" || roleOf(type(el)) === "toggle")
      edit = pointer?.el === el ? pointer : start(el);
  });
  on("beforeinput", (el) => {
    if (
      roleOf(type(el)) === "input" &&
      type(el) !== "select" &&
      edit?.el !== el
    )
      edit = start(el);
  });
  on("input", (el) => {
    if (type(el) === "select" || roleOf(type(el)) !== "input") return;
    if (edit?.el === el) edit.typed = true;
  });
  on("focusout", (el) => {
    if (edit?.el === el) doneEditing();
  });
  on("change", (el) => {
    if (type(el) === "select") {
      complete(
        edit?.el === el ? edit : pointer?.el === el ? pointer : null,
        "select",
      );
      pointer = null;
      edit = null;
    } else if (edit?.el === el && edit.typed) doneEditing();
  });
  on("click", (el) => {
    if (roleOf(type(el)) === "input") return;
    const sample =
      pointer?.el === el ? pointer : edit?.el === el ? edit : start(el);
    pointer = null;
    edit = null;
    complete(sample, roleOf(type(el)) === "toggle" ? "toggle" : "click");
  });
  return () => {
    doneEditing();
    flush();
    return records.slice(0, limit);
  };
}

const own = (url, origin) => {
  const value = URL.parse(url);
  return (
    value?.origin === origin &&
    !value.username &&
    !value.password &&
    value.protocol === "http:"
  );
};
const policy =
  "default-src 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; form-action 'none'; object-src 'none'; frame-src 'none'; worker-src 'none'; base-uri 'self'";

export async function openDemo(value, { headless = false } = {}) {
  const url = await demoURL(value);
  const browser = await chromium.launch({
    headless,
    chromiumSandbox: true,
    timeout: 12000,
    args: [
      "--proxy-server=http://127.0.0.1:0",
      "--proxy-bypass-list=<-loopback>",
      "--disable-quic",
      "--disable-background-networking",
      "--disable-sync",
      "--disable-extensions",
      "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    ],
  });
  let blocked = 0,
    navigated = false,
    closed = false;
  try {
    const context = await browser.newContext({
      acceptDownloads: false,
      serviceWorkers: "block",
      locale: "ko-KR",
      viewport: { width: 1280, height: 800 },
    });
    const page = await context.newPage();
    context.on("page", (other) => {
      if (other !== page) other.close().catch(() => {});
    });
    context.on("dialog", () => browser.close().catch(() => {}));
    await context.routeWebSocket("**/*", (ws) => {
      blocked++;
      ws.close();
    });
    // Intercept even the initial local document, then fetch exactly one hop
    // from the validated origin. The Chromium transport itself stays offline.
    await context.setOffline(true);
    await context.route("**/*", async (route) => {
      const req = route.request();
      try {
        if (
          !own(req.url(), url.origin) ||
          !["GET", "HEAD"].includes(req.method()) ||
          (req.isNavigationRequest() &&
            (navigated || req.frame() !== page.mainFrame()))
        ) {
          blocked++;
          return await route.abort("blockedbyclient");
        }
        if (req.isNavigationRequest()) navigated = true;
        const res = await route.fetch({ maxRedirects: 0, timeout: 6000 });
        if (res.status() >= 300 && res.status() < 400) {
          blocked++;
          return await route.abort("blockedbyclient");
        }
        const headers = { ...res.headers(), "content-security-policy": policy };
        delete headers["report-to"];
        delete headers["reporting-endpoints"];
        delete headers["refresh"];
        await route.fulfill({ response: res, headers });
      } catch {
        blocked++;
        await route.abort("blockedbyclient").catch(() => {});
      }
    });
    const response = await page.goto(url.href, {
      waitUntil: "domcontentloaded",
      timeout: 14000,
    });
    if (!response?.ok() || !own(page.url(), url.origin)) throw Error(invalid);
    const session = await context.newCDPSession(page);
    const { frameTree } = await session.send("Page.getFrameTree");
    const { executionContextId } = await session.send(
      "Page.createIsolatedWorld",
      { frameId: frameTree.frame.id, worldName: "Local structural recorder" },
    );
    const { result } = await session.send("Runtime.evaluate", {
      expression: "(" + install.toString() + ")(" + MAX_ACTIONS + ")",
      contextId: executionContextId,
      returnByValue: false,
    });
    if (!result.objectId) throw Error(invalid);
    const start = performance.now();
    const cancel = async () => {
      closed = true;
      await browser.close().catch(() => {});
    };
    const finish = async () => {
      if (
        closed ||
        page.isClosed() ||
        !own(page.url(), url.origin) ||
        performance.now() - start > MAX_MS
      )
        throw Error(cancelled);
      const record = await session.send("Runtime.callFunctionOn", {
        objectId: result.objectId,
        functionDeclaration: "function(){return this()}",
        returnByValue: true,
      });
      const items = record.result.value;
      if (
        !Array.isArray(items) ||
        items.length > MAX_ACTIONS ||
        JSON.stringify(items).length > 65536
      )
        throw Error(cancelled);
      return {
        mode: "local-demo",
        items,
        ms: Math.round(performance.now() - start),
        blocked,
      };
    };
    return { page, cancel, finish };
  } catch (e) {
    await browser.close().catch(() => {});
    throw e;
  }
}

export async function collect(
  demo,
  { input = process.stdin, notice = process.stderr, timeout = MAX_MS } = {},
) {
  const reader = createInterface({ input, terminal: false });
  try {
    notice.write(
      "로컬 앱에서 동작을 시연하세요. 입력 내용은 수집하지 않습니다. 완료하려면 이 터미널에서 Enter를 누르세요. 창 닫기와 Ctrl+C는 취소입니다. 최대 2분, 32개 동작을 기록합니다.\n",
    );
    const complete = await new Promise((resolve) => {
      let settled = false;
      const finish = (ok) => {
        if (settled) return;
        settled = true;
        clearTimeout(timer);
        process.off("SIGINT", stop);
        process.off("SIGTERM", stop);
        demo.page.off("close", stop);
        resolve(ok);
      };
      const stop = () => finish(false),
        timer = setTimeout(stop, Math.min(timeout, MAX_MS));
      reader.once("line", (s) => finish(s === ""));
      reader.once("close", stop);
      demo.page.once("close", stop);
      process.once("SIGINT", stop);
      process.once("SIGTERM", stop);
      if (demo.page.isClosed()) stop();
    });
    return complete ? await demo.finish() : null;
  } finally {
    reader.close();
    await demo.cancel();
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  try {
    if (process.argv.length !== 3) throw Error(invalid);
    const report = await collect(await openDemo(process.argv[2]));
    if (report) process.stdout.write(JSON.stringify(report) + "\n");
    else {
      process.stderr.write(cancelled + "\n");
      process.exitCode = 2;
    }
  } catch (e) {
    process.stderr.write(
      e.message === cancelled
        ? cancelled + "\n"
        : invalid + " 개발 서버와 브라우저 설치를 확인하세요.\n",
    );
    process.exitCode = e.message === cancelled ? 2 : 1;
  }
}
