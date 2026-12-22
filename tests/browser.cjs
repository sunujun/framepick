// Usage: node tests/browser.cjs. Uses an isolated temporary library and a random loopback port.
const { chromium } = require("playwright");
const { spawn } = require("node:child_process");
const fs = require("node:fs"),
  os = require("node:os"),
  path = require("node:path");
const assert = require("node:assert/strict");
const { once } = require("node:events");
const home = path.resolve(__dirname, ".."),
  dir = fs.mkdtempSync(path.join(os.tmpdir(), "framepick-test-"));
const server = spawn(
  path.join(home, ".venv/bin/python"),
  [
    "-m",
    "uvicorn",
    "server:app",
    "--port",
    "0",
    "--host",
    "127.0.0.1",
    "--no-access-log",
  ],
  {
    cwd: home,
    env: { ...process.env, FRAMEPICK_DATA: dir },
    stdio: ["ignore", "ignore", "pipe"],
  },
);
const issues = [];
function check(works, description) {
  if (!works) issues.push(description);
}
const delay = (ms) => new Promise((r) => setTimeout(r, ms));
async function start() {
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.once("exit", () => reject(new Error("test server stopped")));
    server.stderr.on("data", (d) => {
      const url = d.toString().match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
      if (url) resolve(url);
    });
  });
}
(async () => {
  let browser;
  try {
    const url = await start();
    browser = await chromium.launch();
    const ctx = await browser.newContext({
      viewport: { width: 1320, height: 884 },
      reducedMotion: "reduce",
    });
    const p = await ctx.newPage();
    p.setDefaultTimeout(6000);
    p.on("dialog", (d) => d.accept());
    p.on("pageerror", (e) => issues.push(e.message));
    p.on("request", (r) => {
      if (!r.url().startsWith(url + "/") && !r.url().startsWith("blob:"))
        issues.push("unexpected request " + r.url());
    });
    const act = (k) =>
      p
        .locator('[data-do="' + k + '"]')
        .first()
        .click();
    const visible = (s) => p.locator(s).first().isVisible();
    const waitFor = (s) => p.locator(s).first().waitFor({ state: "visible" });
    const slow = async (route) => {
      await delay(380);
      await route.continue();
    };
    const backToLibrary = async () => {
      await p.goto(url);
      await waitFor(".preview");
    };
    const first = async () => {
      await p.locator(".preview").first().click();
      await waitFor("#viewer[open]");
    };
    await p.goto(url);
    const files = [];
    for (const [i, text] of ["일정 캘린더", "설정", "결제하기"].entries()) {
      const buffer = await p.evaluate(
        ([i, text]) => {
          const canvas = document.createElement("canvas");
          canvas.width = 420;
          canvas.height = 240;
          const ctx = canvas.getContext("2d");
          ctx.fillStyle = ["#edf2fe", "#eeeeee", "#36292f"][i];
          ctx.fillRect(0, 0, 420, 240);
          ctx.fillStyle = i === 2 ? "white" : "black";
          ctx.font = "bold 28px sans-serif";
          ctx.fillText(text, 30, 85);
          return canvas.toDataURL().split(",")[1];
        },
        [i, text],
      );
      files.push({
        name: text.normalize("NFD") + ".png",
        mimeType: "image/png",
        buffer: Buffer.from(buffer, "base64"),
      });
    }
    await p.setInputFiles("#files", files);
    await p.locator(".preview").nth(2).waitFor({ timeout: 120000 });
    let requests = [];
    p.on("request", (r) =>
      requests.push([r.method(), new URL(r.url()).pathname]),
    );
    const image = await p.locator(".preview img").first().elementHandle();
    await p.locator("article .caption .icon").first().click();
    await waitFor("article .heart");
    check(
      await image.evaluate((i) => i.isConnected),
      "favorite replaced thumbnail",
    );
    check(
      !requests.some(([, u]) => u === "/api/library"),
      "favorite reloaded library",
    );
    await p.fill("#search", "일정");
    await p.waitForResponse((r) => r.url().includes("/api/search"));
    await p.waitForFunction(
      () => document.querySelectorAll("article").length < 3,
    );
    check(
      (await p.locator("article").count()) >= 1,
      "Korean filename normalization",
    );
    await backToLibrary();
    await p.route("**/api/boards", slow);
    await act("board");
    await p.fill("#boardForm input[name=title]", "결제 흐름");
    requests = [];
    await p.locator("#boardForm button.primary").dblclick();
    await p.waitForSelector("#boardForm", { state: "detached" });
    await p.unrouteAll({ behavior: "wait" });
    check(
      requests.filter(([m, u]) => m === "POST" && u === "/api/boards")
        .length === 1,
      "double board creation",
    );
    await backToLibrary();
    await p.route("**/api/screens/*", slow);
    await p.locator(".preview").first().click();
    await p.click("[data-page=star]");
    await p.unrouteAll({ behavior: "wait" });
    await delay(150);
    check(
      !(await visible("#viewer[open]")),
      "old screen opened after switching views",
    );
    await backToLibrary();
    await first();
    if (await visible('[data-do="multi-label"]')) {
      const call = p.waitForResponse((r) => r.url().endsWith("/multi-label"));
      await act("multi-label");
      const reply = await call;
      assert.equal(reply.status(), 200);
      const info = await reply.json();
      assert.equal(info.categories[0], info.category);
      await p
        .locator("#multi-result")
        .getByText("대표 유형", { exact: true })
        .waitFor({ state: "visible" });
      assert.ok(
        (await p.locator("#multi-result").innerText()).includes(info.category),
      );
      console.log("Multi-label library analysis OK", info.count);
    }
    await p.route("**/reanalyze", slow);
    const done = p.waitForResponse((r) => r.url().endsWith("/reanalyze"));
    await act("rerun");
    await act("tab:edit");
    await p.fill("textarea[name=notes]", "검토용 메모");
    await done;
    await p.waitForLoadState("networkidle");
    check(
      (await visible("[name=notes]")) &&
        (await p.inputValue("[name=notes]")) === "검토용 메모",
      "editing lost during analysis",
    );
    await p.unrouteAll({ behavior: "wait" });
    await backToLibrary();
    await first();
    await act("tab:edit");
    await p.fill("textarea[name=notes]", "수정 중");
    await act("tab:edit");
    check(
      !(await visible("#modal[open]")),
      "reselecting edit opens discard prompt",
    );
    if (await visible("#modal[open]")) await act("cancel");
    await p.press("textarea[name=notes]", "Control+s");
    await delay(350);
    check(!(await visible("#editForm")), "save shortcut");
    await backToLibrary();
    await first();
    const oldUrl = p.url();
    await p.keyboard.press("ArrowRight");
    await delay(330);
    check(oldUrl !== p.url(), "no keyboard next screen");
    await p.goBack();
    await delay(200);
    check(
      p.url() === url + "/" && !(await visible("#viewer[open]")),
      "browser back lost library",
    );
    await backToLibrary();
    await p.route("**/api/import", slow);
    requests = [];
    await p.setInputFiles("#files", [...files, ...files]);
    const stop = p.locator('[data-do="stop-batch"]');
    await waitFor("#progress");
    if (await stop.isVisible()) await stop.click();
    await p.waitForSelector("#progress", { state: "hidden" });
    check(
      requests.filter(([m, u]) => u === "/api/import").length <= 2,
      "no batch stop",
    );
    await backToLibrary();
    await p.click('[data-page="todo"]');
    await first();
    const queued = p.url();
    await act("verify");
    await p.waitForLoadState("networkidle");
    check(
      queued !== p.url() && (await visible("#viewer[open]")),
      "queue stops after first review",
    );
    await act("tab:edit");
    await p.fill("[name=notes]", "새 보드에 보관");
    const inline = await visible('[data-do="add-board"]');
    check(inline, "cannot create board from editor");
    if (inline) {
      await act("add-board");
      await p.fill("#boardForm [name=title]", "공유할 화면");
      await p.click("#boardForm button.primary");
      await p.getByText("공유할 화면", { exact: true }).last().waitFor();
      check(
        (await p.inputValue("[name=notes]")) === "새 보드에 보관" &&
          (await p.locator(".boardlist input").last().isChecked()),
        "board lost editor or selection",
      );
      await p.click("#editForm button.primary");
      await waitFor("[data-do=rerun]");
      const persisted = await (
        await p.request.get(
          url + "/api/screens/" + new URL(p.url()).searchParams.get("screen"),
        )
      ).json();
      check(
        persisted.boards.length === 1 && persisted.notes === "새 보드에 보관",
        "board and note persistence",
      );
    }
    await backToLibrary();
    // A background upload failure must remain retryable even if a detail
    // dialog is open and even when the library refresh failed too.
    await backToLibrary();
    const release = Promise.withResolvers(),
      started = Promise.withResolvers();
    let attempts = 0;
    await p.route("**/api/import", async (route) => {
      attempts++;
      if (attempts > 1) return route.continue();
      started.resolve();
      await release.promise;
      await route.abort();
    });
    await p.setInputFiles("#files", [files[0], files[1]]);
    await started.promise;
    await first();
    await act("tab:edit");
    await p.fill("[name=notes]", "그대로 남아야 할 메모");
    await p.route("**/api/library", (route) => route.abort(), { times: 1 });
    release.resolve();
    await p.waitForSelector("#progress", { state: "hidden" });
    await p.waitForLoadState("networkidle");
    check(
      (await p.inputValue("[name=notes]")) === "그대로 남아야 할 메모" &&
        !(await visible("#modal[open]")),
      "upload result interrupted editor",
    );
    await act("close");
    await p.click("#confirm");
    await p.waitForSelector("#viewer", { state: "hidden" });
    const retryAvailable = await visible('[data-do="retry-import"]');
    check(retryAvailable, "lost upload retry after working in another screen");
    if (retryAvailable) {
      await act("retry-import");
      await p.waitForLoadState("networkidle");
      check(
        attempts === 3 && !(await visible('[data-do="retry-import"]')),
        "retry did not complete",
      );
    }
    await p.unrouteAll({ behavior: "wait" });
    await backToLibrary();
    // A real second page changes the board while this one is editing.
    const other = await p.context().newPage();
    other.setDefaultTimeout(4500);
    await other.goto(url);
    const pickBoard = async (tab) => {
      await tab.locator("[data-page^=b]").first().click();
      await tab.click("[data-do=edit-board]");
    };
    await pickBoard(p);
    await pickBoard(other);
    await p.fill("#boardForm [name=title]", "내 편집");
    await act("delete-board");
    await p.keyboard.press("Escape");
    await delay(120);
    check(
      (await visible("#boardForm")) &&
        (await p.inputValue("#boardForm [name=title]")) === "내 편집",
      "board deletion cancellation lost edit",
    );
    if (!(await visible("#boardForm"))) {
      await act("edit-board");
      await p.fill("#boardForm [name=title]", "내 편집");
    }
    await act("delete-board");
    await p.locator('#modal footer [data-do="cancel"]').click();
    check(
      (await visible("#boardForm")) &&
        (await p.inputValue("#boardForm [name=title]")) === "내 편집",
      "board cancel button lost edit",
    );
    await other.fill("#boardForm [name=title]", "둘째 창 편집");
    const tone = await other
      .locator(".tones input")
      .last()
      .getAttribute("value");
    await other.locator(".tones label").last().click();
    await other.click("#boardForm .primary");
    await other.waitForSelector("#boardForm", { state: "detached" });
    await other.close();
    await p.click("#boardForm .primary");
    await waitFor("#board-conflict");
    check(
      (await p.innerText("#board-conflict")).includes("둘째 창 편집") &&
        (await p.inputValue("#boardForm [name=title]")) === "내 편집",
      "failed to protect concurrent board edits",
    );
    await p.click("#boardForm .primary");
    await p.waitForSelector("#boardForm", { state: "detached" });
    const resolved = (await (await p.request.get(url + "/api/library")).json())
      .boards[0];
    check(
      resolved.title === "내 편집" && resolved.color === tone,
      "board save clobbered other changes",
    );
    await backToLibrary();
    const stale = async (suffix, action) => {
      const board = (await (await p.request.get(url + "/api/library")).json())
        .boards[0];
      await p.click('[data-page="b' + board.id + '"]');
      await act("edit-board");
      let body;
      await p.route(
        "**/api/boards/" + board.id + suffix,
        (route) => {
          body = route.request().postDataJSON();
          return route.fulfill({
            status: 409,
            json: { detail: "다른 창에서 변경된 보드입니다." },
          });
        },
        { times: 1 },
      );
      await action();
      await p.waitForLoadState("networkidle");
      check(
        Number.isInteger(body?.revision),
        "unversioned board operation " + (suffix || "edit"),
      );
      if (!suffix)
        check(
          (await p.inputValue("#boardForm [name=title]")) === "수정 중인 이름",
          "board conflict lost user input",
        );
      await backToLibrary();
    };
    await stale("", async () => {
      await p.fill("#boardForm [name=title]", "수정 중인 이름");
      await p.click("#boardForm button.primary");
    });
    await stale("/delete", async () => {
      await act("delete-board");
      await p.click("#confirm");
    });
    // Reanalysis did two identical detail GETs in succession.
    await first();
    const id = new URL(p.url()).searchParams.get("screen");
    requests = [];
    await act("rerun");
    await p.waitForFunction(
      () => document.querySelector("[data-do=rerun]")?.disabled === false,
      null,
      { timeout: 90000 },
    );
    check(
      requests.filter(
        ([m, path]) => m === "GET" && path === "/api/screens/" + id,
      ).length === 1,
      "redundant detail fetch after analysis",
    );
    // Keep viewing when an editor is requested during a pending save.
    await backToLibrary();
    await p.click('[data-page="todo"]');
    await first();
    await p.route("**/api/screens/*", slow);
    await act("verify");
    const edit = p.locator('[data-do="tab:edit"]').first();
    if (
      (await edit.isEnabled()) &&
      (await edit.evaluate((el) => !el.closest("[inert]")))
    )
      await edit.click();
    check(
      !(await visible("[name=notes]")),
      "started editing while verification in flight",
    );
    await p.waitForLoadState("networkidle");
    await p.unrouteAll({ behavior: "wait" });
    await backToLibrary();
    const tall = await p.evaluate(() => {
      const c = document.createElement("canvas");
      c.width = 390;
      c.height = 8600;
      const ctx = c.getContext("2d");
      ctx.fillStyle = "#fff";
      ctx.fillRect(0, 0, c.width, c.height);
      ctx.font = "24px sans-serif";
      ctx.fillStyle = "#000";
      for (let y = 45; y < 8550; y += 130)
        ctx.fillText("Order history " + y, 25, y);
      return c.toDataURL().split(",")[1];
    });
    await p.setInputFiles("#files", {
      name: "긴 화면.png",
      mimeType: "image/png",
      buffer: Buffer.from(tall, "base64"),
    });
    await p.locator("#art img").waitFor({ timeout: 90000 });
    await p.waitForFunction(() => document.querySelector("#art img")?.complete);
    const minWidth = await p
      .locator("#art img")
      .evaluate((el) => el.clientWidth);
    check(
      minWidth >= 320,
      "long screenshot unreadable at " + minWidth + "px wide",
    );
    await p.setViewportSize({ width: 360, height: 780 });
    check(
      await p
        .locator("#canvas")
        .evaluate(
          (el) =>
            el.scrollWidth <= el.clientWidth + 1 &&
            el.scrollHeight > el.clientHeight,
        ),
      "long capture does not fit phone width",
    );
    console.log("Framepick browser issues", issues);
    assert.deepEqual(issues, []);
  } finally {
    if (browser) await browser.close();
    if (server.exitCode == null) {
      const over = once(server, "exit");
      server.kill("SIGINT");
      await over;
    }
    fs.rmSync(dir, { recursive: true, force: true });
  }
})().catch((e) => {
  console.error(e);
  process.exitCode = 1;
});
