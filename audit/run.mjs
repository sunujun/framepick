import { fieldGroups } from "./field-groups.mjs";
import { interactions } from "./interaction.mjs";
import { chromium } from "playwright";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { beforeModal, maskedCapture, finishObjects } from "./objects.mjs";
import { regions } from "./regions.mjs";
import { inspect } from "./checks.mjs";
import { waitForContent } from "./readiness.mjs";
import { createGuard } from "./guard.mjs";

const since = (t) => Math.round(performance.now() - t);
const simpleUrl = (value) => {
  let v = URL.parse(value);
  return v && ["http:", "https:"].includes(v.protocol)
    ? v.origin + v.pathname
    : "";
};
const compact = (s) =>
  String(s || "")
    .replace(
      /[\w.+-]+@[\w.-]+\.\w+|https?:\/\/\S+|\d{2,4}[- .]\d{3,4}[- .]\d{4}/g,
      "…",
    )
    .slice(0, 160);
const cleanEvidence = (e) =>
  Object.fromEntries(
    Object.entries(e).map(([k, v]) => [
      k,
      k === "focus"
        ? {
            reason: v.reason,
            box: v.box,
            foreground: cleanEvidence(v.foreground),
            background: cleanEvidence(v.background),
          }
        : Array.isArray(v)
          ? v.map(compact)
          : compact(v),
    ]),
  );
const warnings = {
  LH: "Lighthouse 측정을 완료하지 못했습니다. 점수가 없는 항목은 다시 확인하세요.",
  FORM: "읽기 전용 검사에서 일부 전송 요청을 생략했습니다.",
};

export async function audit(data, dir, stage = () => {}) {
  const {
    url,
    device = "desktop",
    full = true,
    allowLocal = false,
    expectText = "",
  } = data;
  const compare = data.objects === true;
  if (compare && data.regions !== true)
    throw Error("객체 분석은 영역 분석과 함께 사용하세요.");
  let started = performance.now();
  const guard = await createGuard(url, {
    appPort: Number(process.env.FRAMEPICK_PORT || 4699),
    trackingPort: Number(process.env.FRAMEPICK_TRACKING_PORT || 4807),
    allowLocal,
  });
  const mobile = device === "mobile",
    viewport = mobile
      ? { width: 390, height: 844 }
      : { width: 1280, height: 800 };
  const args = [
    "--proxy-server=" + guard.proxy,
    "--proxy-bypass-list=<-loopback>",
    "--disable-quic",
    "--disable-background-networking",
    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
    "--disable-extensions",
    "--disable-sync",
    "--no-first-run",
  ];
  const executablePath = chromium.executablePath();
  const timings = { browser: 0, dom: 0, keyboard: 0, lighthouse: 0, ai: 0 };
  let browser;
  try {
    stage("브라우저에서 페이지 여는 중");
    browser = await chromium.launch({
      headless: true,
      chromiumSandbox: true,
      executablePath,
      args,
      timeout: 12000,
    });
    const context = await browser.newContext({
      viewport,
      isMobile: mobile,
      hasTouch: mobile,
      locale: "ko-KR",
      acceptDownloads: false,
      serviceWorkers: "block",
      ...(mobile
        ? {
            userAgent:
              "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/" +
              browser.version() +
              " Mobile Safari/537.36",
          }
        : {}),
    });
    let errors = 0,
      failed = 0,
      blocked = 0;
    const page = await context.newPage();
    page.setDefaultTimeout(3500);
    context.on("page", (p) => {
      if (!compare && p !== page) p.close().catch(() => {});
    });
    // Native JavaScript dialogs stop comparison. Do not accept/dismiss them.
    if (compare) context.on("dialog", () => browser?.close().catch(() => {}));
    else page.on("dialog", (dialog) => dialog.dismiss().catch(() => {}));
    const rejected = new WeakSet();
    await context.route("**/*", (r) => {
      const req = r.request();
      if (
        ["GET", "HEAD", "OPTIONS"].includes(req.method()) &&
        /^https?:|^blob:|^data:/i.test(req.url())
      )
        return r.continue();
      rejected.add(req);
      blocked++;
      return r.abort("blockedbyclient");
    });
    // Keep actionable error classes. URLs, console strings, request bodies
    // and stacks can contain session data and don't belong in a saved report.
    const failures = new Map();
    const remember = (key) => failures.set(key, (failures.get(key) || 0) + 1);
    page.on("pageerror", (err) => {
      errors++;
      const type = [
        "TypeError",
        "SyntaxError",
        "ReferenceError",
        "RangeError",
        "URIError",
      ].includes(err.name)
        ? err.name
        : "Error";
      remember("JavaScript · " + type);
    });
    page.on("console", (msg) => {
      if (
        msg.type() === "error" &&
        !/Failed to load resource/.test(msg.text())
      ) {
        errors++;
        remember("console.error");
      }
    });
    page.on("response", (r) => {
      if (r.status() >= 400 && !r.request().isNavigationRequest()) {
        failed++;
        remember("HTTP " + r.status() + " · " + r.request().resourceType());
      }
    });
    page.on("requestfailed", (req) => {
      if (!rejected.has(req) && !req.failure()?.errorText.includes("ABORTED")) {
        failed++;
        remember("연결 실패 · " + req.resourceType());
      }
    });
    const response = await page.goto(guard.url, {
      waitUntil: "domcontentloaded",
      timeout: 19000,
    });
    if (!response) throw Error("no response");
    const early = compare ? await beforeModal(page, response.status()) : null;
    await page.waitForLoadState("load", { timeout: 3100 }).catch(() => {});
    await page.waitForTimeout(400);
    const { ready, assertion } = await waitForContent(page, expectText, stage);
    if (!simpleUrl(page.url())) throw Error("bad final url");
    const status = response.status(),
      pageURL = page.url();
    timings.browser = since(started);
    started = performance.now();
    stage("DOM 구조와 화면 확인 중");
    const snapshot = await page.evaluate(inspect);
    const groups =
      data.interactions === true && compare && !snapshot.evidence.focus
        ? await page.evaluate(fieldGroups, !allowLocal).catch(() => null)
        : null;
    const targets = groups?.targets;
    if (groups) delete groups.targets;
    const parts =
      data.regions === true
        ? await regions(
            page,
            process.env.FRAMEPICK_FRAME_FIELDS === "1" ? groups : null,
          )
        : undefined;
    if (process.env.FRAMEPICK_AUDIT_REFERENCE === "1")
      await writeFile(join(dir, "tree.html"), await page.content(), {
        mode: 0o600,
      });
    const { dom, issues } = snapshot;
    const warning = [];
    if (
      !ready ||
      snapshot.blank ||
      /just a moment|access denied|verify you are human|attention required!|잠시만 기다리|captcha/i.test(
        snapshot.title,
      )
    )
      warning.push(
        "빈 페이지나 접근 확인 화면일 수 있습니다. 캡처를 먼저 확인하세요.",
      );
    if (status >= 400)
      warning.push(
        "HTTP " + status + " 응답입니다. 원래 페이지와 다를 수 있습니다.",
      );
    // Mask rendered values, including JS-populated fields in child frames.
    // Empty controls showing a placeholder can keep that hint in the capture.
    const screenshot = await maskedCapture(page, false, compare, () => {
      warning.push(
        "내장 화면의 입력값을 개별적으로 가릴 수 없어 모든 내장 화면을 가렸습니다.",
      );
    });
    const objects = compare
      ? await finishObjects(
          page,
          dir,
          early,
          screenshot,
          parts.items
            .filter((i) => i.kind === "dialog" && i.blocking)
            .map((i) => i.box)
            .concat(
              snapshot.evidence.focus ? [snapshot.evidence.focus.box] : [],
            )
            .sort((a, b) => a[2] * a[3] - b[2] * b[3])[0],
          !warning.length && page.url() === pageURL,
        )
      : null;
    await writeFile(join(dir, "screen.png"), screenshot, { mode: 0o600 });
    if (assertion) {
      const { text, passed } = assertion;
      if (!passed)
        issues.push({
          source: "Playwright",
          level: "error",
          title: "예상 문구를 찾지 못했습니다",
          detail: text,
          fix: "현재 경로와 로딩 상태, 표시 조건을 확인하세요.",
          count: 1,
          selector: "",
        });
    }
    timings.dom = since(started);
    started = performance.now();
    stage("Tab 키로 초점 이동 확인 중");
    const steps = [];
    for (let i = 0; i < 6; i++) {
      if (page.url() !== pageURL) break;
      await page.keyboard.press("Tab");
      await page.waitForTimeout(55);
      const hit = await page.evaluate(inspect, "focus");
      if (hit) steps.push({ ...hit, name: compact(hit.name) });
    }
    const keyboard = {
      steps,
      checked: steps.length,
      unmarked: steps.filter((s) => !s.visible).length,
    };
    if (keyboard.unmarked)
      issues.push({
        source: "Playwright",
        level: "info",
        title: "키보드 초점 표시 확인",
        detail:
          "화면 안에서 윤곽선이나 그림자를 확인하지 못한 단계입니다. 색상 변화 등 다른 초점 표현이 있을 수 있습니다.",
        fix: "Tab으로 직접 이동해 초점이 가려지거나 구분하기 어려운지 확인하세요.",
        count: keyboard.unmarked,
        selector: "",
      });
    if (errors || failed)
      issues.push({
        source: "Playwright",
        level: "warning",
        title: "로딩 중 오류 확인",
        detail:
          "콘솔 오류 " +
          errors +
          "건, 실패한 하위 요청 " +
          failed +
          "건입니다. 외부 리소스도 포함합니다.",
        fix: "개발자 도구에서 첫 화면에 필요한 요청과 스크립트가 실패했는지 확인하세요.",
        count: errors + failed,
        selector: "",
      });
    if (blocked) warning.push(warnings.FORM);
    const consoleStats = { errors, failed, blocked };
    const failureStats = [...failures].sort((a, b) => b[1] - a[1]).slice(0, 10);
    let actions;
    timings.keyboard = since(started);
    if (data.interactions === true && compare && objects) {
      stage("연결을 차단한 뒤 화면 반응 확인 중");
      const probe = targets?.length && !allowLocal ? { targets } : null;
      actions = await interactions(page, objects, guard, pageURL, probe);
      if (groups) {
        if (probe?.effect) groups.effect = probe.effect;
      }
    }
    await browser.close();
    browser = null;
    if (actions) guard.resume();
    else timings.keyboard = since(started);
    const base = {
      title: compact(snapshot.title),
      finalUrl: simpleUrl(pageURL),
      status,
      dom,
      keyboard,
      console: consoleStats,
      failures: failureStats,
      assertion,
      issues,
      timings,
      category: null,
      evidence: {
        ...cleanEvidence(snapshot.evidence),
        ...(groups ? { fieldGroups: groups } : {}),
        ...(parts ? { regions: parts } : {}),
        ...(objects ? { objects } : {}),
        ...(actions ? { interactions: actions } : {}),
      },
    };
    let lighthouse = null;
    if (full) {
      // The outer worker can recover the completed browser check even
      // if a separate Lighthouse process exhausts its time budget.
      await writeFile(
        join(dir, "partial.json"),
        JSON.stringify({
          ...base,
          lighthouse: null,
          warning: [...warning, warnings.LH].join(" "),
        }),
        { mode: 0o600 },
      );
      started = performance.now();
      stage("Lighthouse 성능과 접근성 측정 중");
      try {
        const { measure } = await import("./light.mjs");
        lighthouse = await measure(
          { url: guard.url, device, executablePath, args, viewport },
          issues,
        );
        if (
          lighthouse.performance == null ||
          lighthouse.accessibility == null ||
          lighthouse.seo == null
        )
          warning.push(warnings.LH);
      } catch (error) {
        if (process.env.FP_DEBUG === "1")
          console.error(error.stack?.slice(0, 630));
        warning.push(warnings.LH);
      }
      timings.lighthouse = since(started);
    }
    return { ...base, lighthouse, warning: warning.join(" ") };
  } finally {
    await browser?.close().catch(() => {});
    await guard.close();
  }
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  let params = "";
  for await (const chunk of process.stdin) params += chunk;
  try {
    const dir = process.argv[2];
    const result = await audit(JSON.parse(params), dir, (s) => console.log(s));
    await writeFile(join(dir, "result.json"), JSON.stringify(result), {
      mode: 0o600,
    });
  } catch (error) {
    if (process.env.FP_DEBUG === "1") console.error(error.stack?.slice(0, 630));
    const msg = String(error.message).split("\n")[0];
    console.log(
      "!" +
        (/^[가-힣]/.test(msg)
          ? msg.slice(0, 140)
          : msg.includes("Timeout")
            ? "페이지 응답 시간이 초과됐습니다."
            : "브라우저가 웹사이트를 열지 못했습니다. 주소 또는 연결 상태를 확인하세요."),
    );
    process.exitCode = 1;
  }
}
