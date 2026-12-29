// Held-out truth only. Never pass these actions, assertions or labels to the product.
import { openSession, selector, state, sig } from "../audit/discovery.mjs";
import { readFile, writeFile } from "node:fs/promises";
import { pathToFileURL, fileURLToPath } from "node:url";
import assert from "node:assert/strict";

const keys = new Set([
  "Escape",
  "Tab",
  "Shift+Tab",
  "ArrowLeft",
  "ArrowRight",
  "ArrowUp",
  "ArrowDown",
  "Home",
  "End",
]);
export async function runCase(t, v, group, build, evaluate, record = false) {
  const u = new URL(v.url);
  assert.equal(u.hostname, "127.0.0.1");
  assert.equal(u.protocol, "http:");
  assert(
    (+u.port >= 5800 && +u.port <= 5881) ||
      (record && +u.port >= 5700 && +u.port <= 5781),
  );
  const env = await openSession(v.url, t);
  try {
    await env.reset();
    const page = env.page,
      trace = [],
      events = [];
    for (const s of t.steps) {
      assert.equal(new URL(page.url()).origin, u.origin);
      const event = { op: s.action };
      if (s.action !== "click")
        event.value = s.action === "wait" ? Number(s.value) : s.value;
      let signature = JSON.stringify([
        "ref-" + s.action,
        s.selector || s.value || "",
        1 + (s.nth ?? 0),
      ]);
      if (s.action === "press") {
        assert(
          keys.has(s.value) ||
            ["Enter", "Space", "Backspace"].includes(s.value),
        );
        if (keys.has(s.value)) signature = "key:" + s.value;
        await page.keyboard.press(s.value);
      } else if (s.action === "wait") {
        assert(+s.value >= 0 && +s.value <= 8000);
        await page.waitForTimeout(+s.value);
      } else {
        const loc = page.locator("css=" + s.selector).nth(s.nth ?? 0);
        if (record)
          event.path = await loc.evaluate((n) => {
            const chain = [];
            while (n) {
              let i = n.parentNode?.nodeType === 1 ? 0 : -1;
              if (i >= 0)
                for (
                  let p = n.previousElementSibling;
                  p;
                  p = p.previousElementSibling
                )
                  i++;
              chain.unshift(i);
              n = n.parentElement;
            }
            return chain.join(".");
          });
        if (s.action === "click") {
          const idx = await loc.evaluate(
            (e, sel) => [...document.querySelectorAll(sel)].indexOf(e),
            selector,
          );
          const c = (await state(page)).controls.find((c) => c.index === idx);
          if (c) signature = sig(c);
          await loc.click();
        } else if (s.action === "fill") await loc.fill(s.value);
        else if (s.action === "select") await loc.selectOption(s.value);
        else throw Error("unexpected action");
      }
      events.push(event);
      trace.push(signature);
      if (s.action !== "wait") await page.waitForTimeout(460);
    }
    assert.equal(new URL(page.url()).origin, u.origin);
    const result = await evaluate(page, t.id);
    assert.equal(typeof result.defect, "boolean");
    assert(result.evidence);
    if (record) {
      const file = new URL(
        "../artifacts/plancheck/" +
          (record === "dev" ? "dev" : "holdout") +
          "/shots/" +
          v.version +
          ".jpg",
        import.meta.url,
      );
      await page.screenshot({
        path: fileURLToPath(file),
        type: "jpeg",
        quality: 76,
        timeout: 7200,
      });
      return {
        events,
        group,
        id: t.id,
        version: v.version,
        trace,
        build: build ? "after" : "before",
        ...result,
      };
    }
    return {
      group,
      id: t.id,
      version: v.version,
      trace,
      build: build ? "after" : "before",
      ...result,
    };
  } finally {
    await env.close();
  }
}
if (
  process.argv[1] &&
  pathToFileURL(process.argv[1]).href === import.meta.url
) {
  const dev = process.argv.includes("--dev"),
    record = dev ? "dev" : "holdout";
  const dest = new URL(
    "../artifacts/plancheck/" + record + "/reference.json",
    import.meta.url,
  );
  const mkdir = (await import("node:fs/promises")).mkdir;
  await mkdir(new URL("./shots/", dest), { recursive: true });
  const out = [];
  for (const group of dev ? ["av", "aw", "ax"] : ["ay", "az", "ba"]) {
    const bundle = new URL("./discovery_cases/" + group + "/", import.meta.url);
    const tasks = JSON.parse(await readFile(new URL("cases.json", bundle)));
    const { evaluate } = await import(new URL("oracle.mjs", bundle));
    for (let i = 0; i < tasks.length; i += 2) {
      const rows = await Promise.all(
        tasks
          .slice(i, i + 2)
          .flatMap((t) =>
            t.versions.map((v, j) => runCase(t, v, group, j, evaluate, record)),
          ),
      );
      for (const row of rows)
        assert.equal(row.defect, row.build === "before", row.id);
      out.push(...rows);
    }
    const pre = JSON.parse(await readFile(new URL("preflight.json", bundle)));
    const checked = out
      .filter((x) => x.group === group)
      .map(({ events, build, ...row }) =>
        "build" in pre[0] ? { build, ...row } : row,
      );
    assert.deepEqual(checked, pre);
    console.log(group, tasks.length, "verified pairs");
  }
  try {
    await writeFile(dest, JSON.stringify(out, null, 2), { flag: "wx" });
  } catch (e) {
    if (e.code !== "EEXIST") throw e;
    assert.deepEqual(out, JSON.parse(await readFile(dest)));
  }
}
