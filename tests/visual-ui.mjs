// node --test tests/visual-ui.mjs
// A real viewport capture and a disposable library. Neither port uses an existing service.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, rm } from "node:fs/promises";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { chromium } from "playwright";

const viewport = { width: 390, height: 600 };
const root = path.resolve(import.meta.dirname, "..");

function fixture(fixed) {
  // The coloured swatch will be masked. The small grey shift should disappear
  // when the user raises the threshold. The clipped button needs a real fix.
  return `<!doctype html><html lang="ko"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>배송지 관리</title><style>
      body { margin:0; color:#16304b; background:white; font:16px sans-serif }
      h1 { font-size:20px; margin:24px }
      .swatch, .panel, button { position:absolute; border:0; left:40px }
      .swatch { top:100px; width:100px; height:60px; background:${fixed ? "#074fb2" : "#ff8f03"} }
      .panel { top:205px; height:54px; width:240px; background:${fixed ? "#fff" : "#ddd"} }
      button { top:315px; left:${fixed ? 250 : 320}px; width:110px; height:44px;
        background:#172748; color:white; border-radius:8px }
    </style><main><h1>배송지 관리</h1><div class="swatch"></div><div class="panel"></div>
    <button>주소 저장</button></main></html>`;
}

function boot(app) {
  return new Promise((resolve, reject) => {
    let logs = "";
    const timeout = setTimeout(
      () => reject(Error("Startup timeout " + logs)),
      25000,
    );
    app.once("error", reject);
    app.once("exit", () => {
      clearTimeout(timeout);
      reject(Error("Isolated test server stopped " + logs));
    });
    app.stderr.on("data", (data) => {
      logs += data;
      const address = logs.match(
        /Uvicorn running on (http:\/\/127\.0\.0\.1:\d+)/,
      );
      if (address) {
        clearTimeout(timeout);
        resolve(address[1]);
      }
    });
  });
}

test("compare a library screen, tune difference, mask, recapture, and delete in isolation", async () => {
  const dir = await mkdtemp(path.join(tmpdir(), "framepick-visual-"));
  let fixed = false,
    captures = 0;
  const site = createServer((req, res) => {
    if (req.url !== "/") return res.writeHead(204).end();
    captures++;
    res.writeHead(200, {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
    });
    res.end(fixture(fixed));
  });
  let app, browser;
  try {
    site.listen(0, "127.0.0.1");
    await once(site, "listening");
    const target = "http://127.0.0.1:" + site.address().port + "/";
    app = spawn(
      path.join(root, ".venv/bin/python"),
      [
        "-m",
        "uvicorn",
        "server:app",
        "--host",
        "127.0.0.1",
        "--port",
        "0",
        "--no-access-log",
      ],
      {
        cwd: root,
        stdio: ["ignore", "ignore", "pipe"],
        env: {
          ...process.env,
          FRAMEPICK_DATA: dir,
          FRAMEPICK_AI: "off",
          FRAMEPICK_VISION: "off",
        },
      },
    );
    const origin = await boot(app);
    browser = await chromium.launch();
    const model = await browser.newPage({ viewport, locale: "ko-KR" });
    await model.setContent(fixture(true));
    const png = await model.screenshot();
    await model.close();

    const page = await browser.newPage({
      viewport: { width: 1360, height: 940 },
      reducedMotion: "reduce",
    });
    page.setDefaultTimeout(9000);
    const errors = [];
    page.on("pageerror", (exc) => errors.push(exc.message));
    page.on("response", (res) => {
      if (res.status() >= 400) errors.push(res.status() + " " + res.url());
    });
    const get = async (url) => {
      const res = await page.request.get(origin + url);
      assert.ok(res.ok(), url);
      return res.json();
    };
    async function submit(url, trigger) {
      const [response] = await Promise.all([
        page.waitForResponse(
          (r) => r.request().method() === "POST" && r.url() === origin + url,
          { timeout: 35000 },
        ),
        trigger(),
      ]);
      assert.equal(response.status(), 200, await response.text());
      return response.json();
    }
    async function fits() {
      await page.evaluate(() => document.fonts.ready);
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
        "no page-wide overflow",
      );
    }
    const ready = async () => {
      await page.locator("#work").waitFor();
      await page.waitForFunction(() =>
        ["ref-image", "live-image"].every((id) => {
          const img = document.getElementById(id);
          return img.complete && img.naturalWidth > 0;
        }),
      );
    };

    await page.goto(origin);
    await page.locator("#upload").waitFor();
    const { id } = await submit("/api/import", () =>
      page.setInputFiles("#files", {
        name: "배송지.png",
        mimeType: "image/png",
        buffer: png,
      }),
    );
    await page.locator(".preview").first().waitFor({ state: "attached" });
    await page.locator(".visual-link").click();
    await page.waitForURL(origin + "/visual.html?screen=" + id);
    await page.locator("#setup[open]").waitFor();
    await page.locator("#url").fill(target);
    await page.locator('[data-preset="ref"]').click();
    assert.equal(await page.locator("#width").inputValue(), "390");
    assert.equal(await page.locator("#height").inputValue(), "600");
    const { id: first } = await submit("/api/visual", () =>
      page.click("#submit"),
    );
    await ready();
    await fits();
    const url = "/api/visual/" + first;
    const result = await get(url);
    assert.equal(result.screen, id);
    assert.equal(result.details.overflowX, 40);
    assert.ok(result.details.overflow.some((el) => el.label === "주소 저장"));
    assert.match(await page.locator("#layout").innerText(), /40/);
    assert.ok(result.report.changedPixels > 6000 + 240 * 54);
    assert.ok(
      (await page.locator("#base").isVisible()) &&
        (await page.locator("#live").isVisible()),
    );

    // Exercise the interaction with a deterministic model result. This isolated
    // test server has local inference turned off and never loads the user's model.
    const reviewPath = origin + url + "/review";
    const review = {
      model: "Local test",
      elapsedMs: 1000,
      items: result.report.regions.map((_, i) => ({
        region: i + 1,
        category: i === 0 ? "design" : "data",
        source: "qwen",
        title: "테스트 차이",
        reason: "위치가 달라졌습니다.",
        suggestion: "여백 확인",
        css: "padding: 8px",
        ...(i === 0
          ? { targetRegion: 2, patch: { property: "padding-left", value: "4px" } }
          : {}),
        aspect: "위치",
      })),
    };
    assert.ok(review.items.length >= 2);
    await page.route(origin + url, (route) =>
      route.fulfill({
        json: { ...result, ai: { ready: true, model: "Local test" } },
      }),
    );
    await page.route(reviewPath, (route) => route.fulfill({ json: review }));
    await page.reload();
    await ready();
    const beforeFilter = await page.innerText("#total");
    await page.click("#review-run");
    await page.click("#review-filters [data-category=design]");
    assert.equal(await page.getAttribute("#visual", "data-view"), "diff");
    assert.equal(await page.locator("#regions button:visible").count(), 1);
    assert.equal(await page.innerText("#total"), beforeFilter);
    await page.click("#regions button:visible");
    assert.match(await page.innerText(".review-detail"), /여백 확인/);
    assert.match(await page.innerText(".review-detail"), /2번 영역 비교용 제안/);
    assert.match(await page.innerText(".review-detail"), /padding-left: 4px/);
    await page.click("#review-filters [data-category=data]");
    assert.ok(await page.locator("#inspect").isHidden());
    assert.equal(
      await page.locator("#regions button:visible").count(),
      review.items.length - 1,
    );
    await page.click("#review-filters [data-category=all]");
    assert.equal(
      await page.locator("#regions button:visible").count(),
      review.items.length,
    );
    await page.unroute(reviewPath);
    await page.unroute(origin + url);
    await page.locator("#regions button").first().click();
    await page.locator("#inspect canvas").nth(1).waitFor();
    assert.match(page.url(), /region=1/);
    await page.reload();
    await page.locator("#inspect canvas").nth(1).waitFor();
    assert.equal(await page.getAttribute("#visual", "data-view"), "diff");
    await page.click("#inspect .icon");
    assert.ok(!page.url().includes("region="));
    await page.click('#modes [data-mode="swipe"]');
    await page.locator("#divider").press("ArrowRight");
    await page.click('#modes [data-mode="diff"]');
    await page.locator("#heat").waitFor();
    await page.click("#options");
    await page.locator("#tolerance").press("End");
    await submit(url + "/settings", () => page.click("#apply"));
    await page.locator("#threshold").waitFor({ state: "hidden" });
    await page.locator("#level").filter({ hasText: "120" }).waitFor();
    const tuned = await get(url);
    assert.equal(tuned.settings.threshold, 120);
    assert.ok(
      tuned.report.changedPixels <= result.report.changedPixels - 240 * 54,
    );

    await page.click('#modes [data-mode="diff"]');
    await page.click("#draw");
    await page.locator("#live").scrollIntoViewIfNeeded();
    const box = await page.locator("#live").boundingBox();
    const move = (x, y) =>
      page.mouse.move(
        box.x + (box.width * x) / 390,
        box.y + (box.height * y) / 600,
        { steps: 6 },
      );
    await submit(url + "/settings", async () => {
      await move(28, 88);
      await page.mouse.down();
      await move(152, 172);
      await page.mouse.up();
    });
    await page.locator("#ignored").waitFor();
    const masked = await get(url);
    assert.equal(masked.settings.masks.length, 1);
    assert.equal(
      masked.report.changedPixels,
      tuned.report.changedPixels - 6000,
    );
    assert.ok(masked.report.maskedPixels >= 6000);
    assert.equal(
      captures,
      1,
      "changing masks and threshold must not re-fetch the target",
    );
    fixed = true;
    const { id: second } = await submit("/api/visual", () =>
      page.click("#again"),
    );
    await page.locator("#prior").waitFor();
    const next = await get("/api/visual/" + second);
    assert.equal(captures, 2);
    assert.deepEqual(next.settings, masked.settings);
    assert.equal(next.prior.id, first);
    assert.equal(next.details.overflowX, 0);
    assert.equal(next.report.changedPixels, 0);
    assert.deepEqual(
      (await get(url)).report,
      masked.report,
      "previous result must stay reproducible",
    );

    for (const width of [390, 320]) {
      await page.setViewportSize({ width, height: 820 });
      for (const mode of ["pair", "diff", "swipe"]) {
        await page.click('#modes [data-mode="' + mode + '"]');
        await fits();
      }
    }
    await page.click('[data-mode="pair"]');
    await page.click("#size");
    await page.click("#draw");
    assert.equal(await page.getAttribute("#visual", "data-view"), "diff");
    await page.locator("#live").click({ position: { x: 40, y: 60 } });
    assert.ok(await page.isHidden("#inspect"));
    assert.equal(await page.getAttribute("#draw", "aria-pressed"), "true");
    await page.keyboard.press("Escape");
    await page.click("#delete");
    await submit("/api/visual/" + second + "/delete", () =>
      page.click("#remove"),
    );
    await page.locator("#confirm").waitFor({ state: "hidden" });
    assert.deepEqual(
      (await get("/api/visual")).map((r) => r.id),
      [first],
    );
    assert.deepEqual(
      (await get("/api/library")).items.map((r) => r.id),
      [id],
    );
    await page.waitForURL(origin + "/visual.html?run=" + first);
    await page.click("#configure");
    await page.click('[data-source="file"]');
    await page.setInputFiles("#actual", {
      name: "actual.png",
      mimeType: "image/png",
      buffer: png,
    });
    const uploaded = await submit("/api/visual/upload", () =>
      page.click("#submit"),
    );
    await page.waitForURL(origin + "/visual.html?run=" + uploaded.id);
    assert.ok(await page.isHidden("#again"));
    assert.equal(
      (await get("/api/visual/" + uploaded.id)).report.changedPixels,
      0,
    );
    assert.equal(captures, 2);
    assert.deepEqual(errors, []);
  } finally {
    await browser?.close();
    site.closeAllConnections();
    site.close();
    if (app?.pid && app.exitCode === null && app.signalCode === null) {
      const stopped = once(app, "exit");
      app.kill("SIGTERM");
      await stopped;
    }
    await rm(dir, { recursive: true, force: true });
  }
});
