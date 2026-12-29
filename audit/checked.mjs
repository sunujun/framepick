import { openSession } from "./discovery.mjs";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";
import { writeFile } from "node:fs/promises";
import { join } from "node:path";
import { createHash } from "node:crypto";

const controls =
  'input,textarea,select,button,a[href],summary,[role="button"],[role="option"],[role="switch"],[role="tab"],[role="checkbox"],[role="radio"],[role="menuitem"],[onclick],[data-filter],[tabindex="0"],label[for]';
function describe(sel) {
  const clean = (s) =>
    String(s || "")
      .replace(/\s+/g, " ")
      .trim()
      .slice(0, 85);
  const out = [],
    seen = new Set();
  for (const [i, e] of [...document.querySelectorAll(sel)].entries()) {
    if (out.length >= 250) break;
    const rect = e.getBoundingClientRect(),
      css = getComputedStyle(e);
    if (
      !rect.width ||
      !rect.height ||
      css.visibility === "hidden" ||
      e.closest("template,[inert], [hidden]") ||
      e.matches(':disabled,[aria-disabled="true"]')
    )
      continue;
    if (e.matches("label") && (!e.control || e.control.getClientRects().length))
      continue;
    const ctl = e.control || e;
    if (
      ctl.matches(
        "input[type=password],input[type=hidden],input[type=file],input[type=image],input[type=reset],[autocomplete*=password],[autocomplete^=cc-],[autocomplete=one-time-code]",
      )
    )
      continue;
    if (
      e.matches("a[href]") &&
      (!e.href.startsWith(location.origin + "/") || e.hasAttribute("download"))
    )
      continue;
    if (
      e.matches("[onclick],[tabindex]") &&
      !e.matches("button,a,input,select,textarea,[role]") &&
      e.querySelector("button,input,textarea,select,a[href]")
    )
      continue;
    const kind = ctl.matches("select")
      ? "select"
      : ctl.matches("input[type=checkbox],input[type=radio]")
        ? "check"
        : ctl.matches("textarea,input:not([type=button],[type=submit])")
          ? "edit"
          : "click";
    const name = clean(
      e.getAttribute("aria-label") ||
        e
          .getAttribute("aria-labelledby")
          ?.split(" ")
          .map((id) => document.getElementById(id)?.innerText)
          .join(" ") ||
        ctl.labels?.[0]?.innerText ||
        e.getAttribute("placeholder") ||
        e.title ||
        (kind === "click" &&
          (e.innerText || e.value || e.querySelector("img")?.alt)) ||
        ctl.name ||
        ctl.id ||
        e.className?.baseVal ||
        e.className ||
        kind,
    );
    const parent =
      e.closest("article,li,form,fieldset,[role=group],tr") ||
      e.closest("section");
    let area = e.parentElement;
    for (let depth = 0; area && depth < 5; depth++, area = area.parentElement) {
      if (area.querySelector('h2,h3,h4,.title,[class*="name"]')) break;
    }
    const context = clean(
      [
        ctl.id,
        ctl.name,
        e.placeholder,
        e.getAttribute("data-filter"),
        area?.querySelector('h2,h3,h4,.title,[class*="name"]')?.innerText,
        parent?.querySelector("h1,h2,h3,h4,legend,.title,strong")?.innerText,
        e.matches("select")
          ? ""
          : e.parentElement?.innerText?.trim().slice(0, 44),
      ]
        .filter((x) => x && x !== name)
        .join(" "),
    );

    if (!name || seen.has(ctl)) continue;
    seen.add(ctl);
    const options =
      kind === "select"
        ? [...e.options].slice(0, 15).map((o) => clean(o.textContent))
        : [];
    out.push({
      i: i + 1,
      kind,
      name,
      context,
      options,
      id: clean(ctl.id),
      type: ctl.type === "submit" && !ctl.form ? "button" : ctl.type || "",
      tag: e.tagName,
    });
  }
  return out;
}
const norm = (x) =>
  String(x ?? "")
    .toLowerCase()
    .normalize("NFKC")
    .replace(/[^\p{L}\p{N}]+/gu, " ")
    .trim();
const token = (x) =>
  norm(x)
    .split(" ")
    .filter((w) => w.length > 1);
const overlap = (label, query) =>
  token(label).filter((w) => token(query).includes(w)).length;

export async function inventory(page, goal) {
  const all = await page.evaluate(describe, controls);
  const rank = (c) =>
    (c.name.length > 60 ? -7 : 0) +
    (["edit", "select", "check"].includes(c.kind) ? 4 : 0) +
    (norm(c.name) && norm(goal).includes(norm(c.name)) ? 15 : 0) +
    overlap(c.name, goal) * 4 +
    overlap(c.context, goal);
  return all.sort((a, b) => rank(b) - rank(a)).slice(0, 68);
}

import { observe } from "./functional-checks.mjs";
import { extraObservations } from "./review-observations.mjs";

function pathOf(node) {
  const path = [];
  for (let e = node; e; e = e.parentElement)
    path.push([...(e.parentElement?.children || [])].indexOf(e));
  return path.reverse().join(".");
}

function bind(items, a, goal, first, relax = false) {
  const label = (x) => norm(x).replace(/\s+\d+$/, "") || norm(x);
  const { op, name, ref, i } = a;
  const kind =
    op === "fill"
      ? "edit"
      : op === "select" || op === "option"
        ? "select"
        : null;
  const score = (c) => {
    if (kind && c.kind !== kind) return -100;
    const key = norm(name),
      candidate = norm(c.name);
    let s = 0;
    if (ref && ref.id && ref.id === c.id && ref.kind === c.kind) s += 28;
    if (ref && ref.name === c.name) s += 9;
    else if (
      ref?.name &&
      label(ref.name) === label(c.name) &&
      ref.kind === c.kind
    )
      s += 8;
    if (key && label(name) === label(c.name)) s += 11;
    if (
      (op === "click" && c.kind === "select") ||
      (op === "click" && c.kind === "edit" && !ref)
    )
      return -100;
    if (relax && key && overlap(name, c.name + " " + c.context) > 0) {
      const n = overlap(goal, c.context) - overlap(name, c.context);
      if (n > 0) s += Math.min(n, 5) * 3;
      if (overlap(name, c.name) && overlap(name, c.name) === token(name).length)
        s += 4;
    }
    if (ref && ref.context && ref.context === c.context) s += 5;
    if (name === c.name || (key && key === candidate)) s += 16;
    else if (
      key &&
      candidate &&
      (candidate.includes(key) || key.includes(candidate))
    )
      s += 7;
    else if (key && norm(c.context).includes(key)) s += 5;
    s += Math.min(4, overlap(name, c.name + " " + c.context)) * 1.2;
    if (s > 0) s += Math.min(3, overlap(goal, c.context + " " + c.name));
    // An ordinal cannot break ties between equally plausible controls.
    if (first && c.i === i && ref?.id && ref.id === c.id) s += 1;
    if (op === "click" && c.kind === "edit" && ref?.kind !== "edit")
      return -100;
    return s;
  };
  const sorted = items
    .map((c) => ({ c, s: score(c) }))
    .sort((x, y) => y.s - x.s);
  if (!sorted.length || sorted[0].s < 5 || sorted[1]?.s === sorted[0].s)
    return null;
  return sorted[0].c;
}

const keys = new Set([
  "Escape",
  "Enter",
  "Space",
  "Tab",
  "Shift+Tab",
  "Backspace",
  "ArrowUp",
  "ArrowDown",
  "ArrowRight",
  "ArrowLeft",
  "Home",
  "End",
]);
const deny =
  /\b(?:delete|erase|destroy|purchase|pay now|place order|transfer|log out|sign out|unsubscribe|install|download|checkout)\b|결제|구매|탈퇴|삭제|송금/i;
async function step(page, a, goal, first, relax) {
  const { op, value } = a;
  if (op === "wait") {
    if (!Number.isInteger(value) || value < 1 || value > 8000)
      throw Error("대기 범위 오류");
    await page.waitForTimeout(value);
    return { op, value, label: "대기 " + value + "ms" };
  }
  if (op === "press") {
    if (!keys.has(value)) throw Error("허용되지 않은 키");
    if (
      ["Enter", "Space"].includes(value) &&
      (await page.evaluate(() =>
        document.activeElement?.matches('a,button,input[type="submit"]'),
      ))
    )
      throw Error("직접 클릭으로 확인해야 하는 키 조작");
    await page.keyboard.press(value);
    return { op, value, label: value };
  }
  if (!["fill", "select", "click"].includes(op))
    throw Error("허용되지 않은 조작");
  const list = await page.evaluate(describe, controls);
  const hit = bind(list, a, goal, first, relax);
  if (!hit) throw Error("조작 대상을 하나로 좁히지 못함");
  const loc = page.locator(controls).nth(hit.i - 1);
  const handle = await loc.elementHandle({ timeout: 900 });
  const fresh = (await page.evaluate(describe, controls)).find(
    (c) => c.i === hit.i,
  );
  if (
    !fresh ||
    fresh.kind !== hit.kind ||
    fresh.name !== hit.name ||
    fresh.id !== hit.id
  )
    throw Error("조작 직전 대상 변경");
  if (
    !(await handle.evaluate(
      (e, [sel, i]) => e === document.querySelectorAll(sel)[i - 1],
      [controls, hit.i],
    ))
  )
    throw Error("조작 직전 대상 변경");
  const path = await handle.evaluate(pathOf);
  if (op === "click") {
    if (
      deny.test(hit.name) ||
      (await handle.evaluate((e) =>
        /delete|destroy|logout|unsubscribe|checkout|payment/i.test(
          e.getAttribute("href") || e.getAttribute("formaction") || "",
        ),
      ))
    )
      throw Error("변경 위험이 있는 버튼");
    await handle.click({ timeout: 1900 });
  } else if (op === "fill") {
    if (hit.kind !== "edit" || typeof value !== "string" || value.length > 240)
      throw Error("입력 범위 오류");
    await handle.fill(value, { timeout: 1700 });
  } else {
    if (hit.kind !== "select") throw Error("선택 불가");
    const options = await handle.evaluate((e) =>
      [...e.options].map((o) => [o.textContent.trim(), o.value, o.disabled]),
    );
    let valid = options.filter(
      ([name, v, disabled]) =>
        !disabled && [norm(name), norm(v)].includes(norm(value)),
    );
    if (!valid.length && norm(value))
      valid = options.filter(
        ([name, , disabled]) => !disabled && norm(name).includes(norm(value)),
      );
    if (valid.length !== 1) throw Error("선택지를 특정하지 못함");
    await handle.selectOption({ value: valid[0][1] }, { timeout: 1500 });
    return {
      op,
      path,
      value: valid[0][1],
      label: "선택 · " + hit.name,
      i: hit.i,
      ref: hit,
    };
  }
  return {
    op,
    path,
    ...(op === "fill" ? { value } : {}),
    i: hit.i,
    ref: hit,
    label: (op === "fill" ? "입력 · " : "클릭 · ") + hit.name,
  };
}

async function observation(page, plan, actions, prior) {
  const items = await page.evaluate(describe, controls);
  const targets = plan.checks.map(
    (c) =>
      bind(
        items,
        { op: c.kind, ...c },
        plan.goal,
        false,
        plan.repair === "observe",
      )?.i ?? 0,
  );
  const args = {
    checks: plan.checks,
    selector: controls,
    targets,
    goal: plan.goal,
    actions,
    prior,
  };
  const out = await page.evaluate(observe, args);
  return page.evaluate(extraObservations, {
    ...args,
    out,
    extended: plan.repair === "observe",
  });
}

async function run(env, plan, capture, live) {
  const page = env.page,
    actions = [];
  const origin = new URL(page.url()).origin;
  let prior;
  const partial = (why) => ({
    actions,
    defect: null,
    reason: why,
    results: [],
  });
  if (plan.repair && !["settle", "rebind", "observe"].includes(plan.repair))
    return partial("지원되지 않는 재검증");
  if (
    !plan.actions?.length ||
    plan.actions.length > 6 ||
    !plan.checks?.length ||
    plan.checks.length > 4
  )
    return partial("지원되는 검증 조건 없음");
  try {
    if (plan.checks.some((c) => c.kind === "count"))
      prior = await observation(page, plan, actions);
    for (const a of plan.actions) {
      let event;
      if (plan.repair === "settle") await page.waitForTimeout(420);
      try {
        event = await step(page, a, plan.goal, live, plan.repair === "rebind");
      } catch (err) {
        const msg = String(err.message || "");
        const unsafe = /위험|범위|허용|키 조작/.test(msg);
        const candidates = await inventory(page, plan.goal).catch(() => []);
        return {
          ...partial(/^[가-힣]/.test(msg) ? msg : "브라우저 조작 미완료"),
          failure: unsafe
            ? "unsafe"
            : /좁히지|특정하지/.test(msg)
              ? "binding"
              : "loading",
          failedOp: actions.length,
          candidates,
        };
      }
      actions.push(event);
      if (a.op !== "wait")
        await page.waitForTimeout(a.op === "click" ? 260 : 90);
      if (new URL(page.url()).origin !== origin)
        return partial("페이지 이동 차단");
      await capture?.(event.label);
    }
    let latest,
      priorKey = "",
      stable = 0;
    const end = Date.now() + (plan.repair === "settle" ? 2350 : 1300);
    do {
      latest = await observation(page, plan, actions, prior);
      const key = JSON.stringify(latest.results);
      stable = key === priorKey ? stable + 1 : 0;
      priorKey = key;
      if (stable >= 1 && latest.results.every((r) => r.pass === true)) break;
      if (Date.now() > end) break;
      await page.waitForTimeout(145);
    } while (true);
    if (stable < 1)
      return { ...partial("검증 중 화면이 계속 변경됨"), failure: "loading" };
    if (new URL(page.url()).origin !== origin)
      return partial("페이지 이동 차단");
    const { results } = latest;
    const defect = results.some((x) => x.pass === false)
      ? true
      : results.some((x) => x.pass === null)
        ? null
        : false;
    if (capture) await capture("결과 확인", true);
    return {
      actions,
      results,
      defect,
      failure: defect === null ? "observation" : null,
      reason: results
        .map(
          (x) =>
            (x.pass === true ? "통과" : x.pass === false ? "실패" : "보류") +
            " · " +
            x.why,
        )
        .join(" / "),
    };
  } catch (error) {
    if (process.env.FRAMEPICK_QA_DEBUG)
      console.error(String(error).slice(0, 190));
    return partial(
      /^[가-힣]/.test(error.message) ? error.message : "브라우저 조작 미완료",
    );
  }
}

export async function replay(url, plan) {
  if (plan.version !== 2 || plan.rule?.kind !== "functional")
    throw Error("잘못된 회귀 검사 형식");
  const env = await openSession(url, plan);
  try {
    await env.reset();
    const result = await run(env, plan, null, false);
    if (typeof result.defect !== "boolean")
      throw Error("Target or assertion unavailable");
    return result;
  } finally {
    await env.close();
  }
}

async function main() {
  const folder = process.argv[2],
    reader = createInterface({ input: process.stdin, terminal: false });
  let env,
    steps = [],
    seq,
    goal;
  async function capture(label, replace = false) {
    if (replace) label = steps.pop().label;
    const image = seq + "-" + steps.length + ".jpg";
    const bytes = await env.page.screenshot({
      type: "jpeg",
      quality: 78,
      scale: "css",
      timeout: 4400,
    });
    await writeFile(join(folder, image), bytes, { mode: 0o600 });
    steps.push({
      image,
      label,
      focus: "",
      dialogs: 0,
      sha256: createHash("sha256").update(bytes).digest("hex"),
    });
  }
  try {
    for await (const s of reader) {
      const m = JSON.parse(s);
      if (m.op === "start" || m.op === "reset") {
        if (!/^\d{3}(-first)?$/.test(m.id)) throw Error("id");
        steps = [];
        seq = m.id;
        goal = m.goal;
        if (m.op === "start") env = await openSession(m.url, m);
        await env.reset();
        await capture("시작 화면");
        console.log(
          JSON.stringify({ controls: await inventory(env.page, goal), steps }),
        );
      } else if (m.op === "run") {
        const data = await run(env, { ...m.plan, goal }, capture, true);
        console.log(JSON.stringify({ ...data, steps }));
      } else throw Error("op");
    }
  } finally {
    await env?.close();
  }
}
if (process.argv[1] && pathToFileURL(process.argv[1]).href === import.meta.url)
  main().catch((e) => {
    if (process.env.FRAMEPICK_QA_DEBUG) console.error(e);
    console.log(
      JSON.stringify({ error: "기능 검사 브라우저를 시작하지 못했습니다." }),
    );
  });
