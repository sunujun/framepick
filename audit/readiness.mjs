// Many SPAs send a shell with working navigation well before their actual content.
function hasContent() {
  const main =
    document.querySelector("main,[role=main],article") || document.body;
  if (!main) return false;
  const rendered = (e) => {
    const r = e.getBoundingClientRect();
    return (
      r.width > 0 &&
      r.height > 0 &&
      r.top < innerHeight &&
      r.bottom > 0 &&
      e.checkVisibility({ opacityProperty: true, visibilityProperty: true })
    );
  };
  // Content can already exist behind a loading curtain. Check the top
  // layers at the center without dismissing dialogs or clicking consent.
  for (const el of document.elementsFromPoint(
    innerWidth / 2,
    innerHeight / 2,
  )) {
    if (el === document.body || el === document.documentElement) break;
    const pos = getComputedStyle(el).position;
    if (
      !["absolute", "fixed"].includes(pos) &&
      !el.matches("[aria-busy=true],[role=progressbar]")
    )
      continue;
    const rect = el.getBoundingClientRect();
    if (rect.width * rect.height < innerWidth * innerHeight * 0.2) continue;
    const hint = (el.innerText || el.getAttribute("aria-label") || "").trim();
    if (
      el.matches("[aria-busy=true],[role=progressbar]") ||
      /^(?:loading|please wait|로드 중|로딩 중|불러오는 중|잠시만 기다려 주세요)[\s.!…]*$/i.test(
        hint,
      )
    )
      return false;
  }
  const outsideChrome = (e) =>
    !e.closest("nav,header,footer,[role=navigation],[role=banner]");
  for (const node of main.querySelectorAll(
    "canvas,video,iframe,form,textarea,[contenteditable=true],input:not([type=hidden]),img,svg",
  )) {
    if (!outsideChrome(node) || !rendered(node)) continue;
    if (node.matches("form,textarea,input,[contenteditable=true]")) return true;
    const b = node.getBoundingClientRect();
    if (
      b.width * b.height > 18000 &&
      (node.tagName !== "IMG" || node.naturalWidth)
    )
      return true;
  }
  const text = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
  let n,
    i = 0;
  while ((n = text.nextNode()) && ++i < 1200) {
    const t = n.data.trim();
    if (
      !t ||
      /^(?:loading|please wait|잠시만 기다려 주세요|로드 중|로딩 중|불러오는 중)[\s.!…]*$/i.test(
        t,
      )
    )
      continue;
    const p = n.parentElement;
    if (
      p &&
      outsideChrome(p) &&
      !p.closest("script,style,noscript,[aria-busy=true],template") &&
      rendered(p)
    )
      return true;
  }
  return false;
}

export async function waitForContent(page, expectText, stage) {
  let ready = await page.evaluate(hasContent);
  const text = expectText.trim();
  const expected = text
    ? page.getByText(text, { exact: false }).filter({ visible: true }).first()
    : null;
  if (!ready || (expected && !(await expected.isVisible()))) {
    stage("본문과 예상 문구 표시 대기 중");
    // Wait concurrently so a missing assertion cannot double the budget.
    const tasks = [];
    if (!ready)
      tasks.push(
        page.waitForFunction(hasContent, null, { timeout: 5400, polling: 180 }),
      );
    if (expected)
      tasks.push(expected.waitFor({ state: "visible", timeout: 5400 }));
    await Promise.allSettled(tasks);
    await page.waitForTimeout(170);
    ready = await page.evaluate(hasContent);
  }
  return {
    ready,
    assertion: expected ? { text, passed: await expected.isVisible() } : null,
  };
}
