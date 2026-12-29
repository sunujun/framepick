// Reconcile evidence that may live outside innerText, without taking model-supplied selectors.
export function extraObservations({
  checks,
  selector,
  targets,
  actions,
  prior,
  out,
  extended,
  goal,
}) {
  const norm = (s) =>
    String(s ?? "")
      .normalize("NFKC")
      .trim()
      .replace(/\s+/g, " ")
      .toLowerCase();
  const shown = (n) =>
    !!n?.getClientRects().length &&
    n.checkVisibility({ opacityProperty: true, visibilityProperty: true });
  const all = [...document.querySelectorAll(selector)];
  const title = (e) =>
    norm(
      e.getAttribute("aria-label") ||
        e.innerText ||
        e.title ||
        (e.matches("input[type=button],input[type=submit]") ? e.value : "") ||
        e.placeholder ||
        e.name ||
        e.id,
    );
  const pass = (ok, why) => ({ pass: ok, why });
  const buttons = [
    ...document.querySelectorAll("input[type=button],input[type=submit]"),
  ].filter(shown);
  const find = (name, query) => {
    const pool = [...document.querySelectorAll(query)].filter(shown);
    const exact = pool.filter((e) => title(e) === name);
    if (exact.length) return exact.length === 1 ? exact[0] : null;
    const subset = pool.filter(
      (e) => name.length > 1 && title(e)?.includes(name),
    );
    return subset.length === 1 ? subset[0] : null;
  };
  // Button counts follow the clicked control's own group. The content-list
  // heuristic deliberately skips buttons and may have selected unrelated cards.
  function buttonCount(target, value) {
    const unknown = () => pass(null, target + " 버튼 묶음을 특정하지 못함");
    const click = actions.filter((a) => a.op === "click").at(-1);
    if (!click) return unknown();
    const { id, name } = click.ref || {};
    const anchor = id
      ? document.getElementById(id)
      : all[(click.i ?? click.ref?.i) - 1];
    const button =
      'button,[role="button"],input[type=button],input[type=submit]';
    if (
      !anchor?.matches(button) ||
      (!id && name && title(anchor) !== norm(name))
    )
      return unknown();

    let group = anchor.parentElement;
    let peers = [...group.children].filter((n) => n.matches(button));
    // Also handle a row of single-control wrappers, e.g. list items.
    if (
      peers.length === 1 &&
      group.childElementCount === 1 &&
      group.matches("li,div,span") &&
      group.parentElement
    ) {
      const tag = group.tagName;
      group = group.parentElement;
      peers = [...group.children]
        .filter((n) => n.tagName === tag && n.childElementCount === 1)
        .map((n) => n.firstElementChild)
        .filter((n) => n.matches(button));
    }
    if (group.closest("[aria-busy=true]")) return unknown();
    if (anchor.hasAttribute("data-filter")) {
      peers = peers.filter((n) => n.hasAttribute("data-filter"));
    } else if (
      !group.matches(
        'fieldset,[role="group"],[role="toolbar"],[role="tablist"]',
      ) &&
      (group.matches("body,main,article") ||
        group.childElementCount !== peers.length)
    )
      return unknown();
    if (peers.length < 2) return unknown();
    const count = peers.filter(shown).length;
    return pass(count === +value, target + " " + count + "개 · 기대 " + value);
  }
  // A table may disappear when empty. Keep the original table instead
  // of ranking other lists on the page when all data rows are gone.
  const tables = [...document.querySelectorAll("table")].filter(
    (t) => !t.closest("nav,header,footer"),
  );
  const tableMode = /\b(?:table|rows?)\b|표에서|테이블|행이/.test(norm(goal));
  if (tableMode && tables.length === 1 && (shown(tables[0]) || prior?.table)) {
    out.table = {
      id: tables[0].id,
      columns: tables[0].tHead?.innerText.trim().slice(0, 160) || "",
    };
  }
  const results = checks.map((c, i) => {
    const { kind, target, value } = c;
    const old = out.results[i],
      text = norm(target);
    if (kind === "count" && /\bbuttons?\b|버튼/.test(text))
      return buttonCount(target, value);
    if (kind === "disabled" || kind === "enabled") {
      const control = find(
        text,
        "input:not([type=hidden]):not([type=password]),select,textarea,button,[role=button]",
      );
      if (!control)
        return pass(null, target + " 상태를 읽을 대상을 특정하지 못함");
      const disabled = control.matches(":disabled,[aria-disabled=true]");
      return pass(
        disabled === (kind === "disabled"),
        target + (disabled ? " 비활성화됨" : " 활성화됨"),
      );
    }
    if (
      extended &&
      old.pass === null &&
      text &&
      (kind === "badge" ||
        (kind === "value" && /^\d+$/.test(value) && !targets[i]))
    ) {
      // Numeric outputs sometimes precede their captions and have no ARIA
      // association. Only use a unique visible label in a small local group
      // with exactly one number. Never choose a node by the expected number.
      const captions = [
        ...document.querySelectorAll(
          "p,small,span,b,strong,label,dt,th,div,h2,h3,h4,h5,h6",
        ),
      ].filter(
        (el) =>
          !el.childElementCount &&
          shown(el) &&
          norm(el.innerText).replace(/[:：]$/, "") === text &&
          !el.closest("nav,[aria-busy=true],select,template"),
      );
      if (captions.length === 1) {
        const caption = captions[0];
        const parent = caption.parentElement;
        const cells = caption.matches("dt")
          ? [caption.nextElementSibling]
          : caption.matches("th") && caption.nextElementSibling?.matches("td")
            ? [caption.nextElementSibling]
            : parent &&
                parent.childElementCount <= 4 &&
                !parent.matches("body,main,section,article,form")
              ? [...parent.children].filter((e) => e !== caption)
              : [];
        const numbers = cells
          .filter((e) => e && shown(e) && !e.closest("[aria-busy=true]"))
          .flatMap(
            (e) => norm(e.innerText).match(/[+-]?\d+(?:[.,]\d+)*/g) || [],
          );
        if (numbers.length === 1 && /^\d+$/.test(numbers[0]))
          return pass(
            +numbers[0] === +value,
            target + " 인접 수치 " + numbers[0] + " · 기대 " + value,
          );
      }
    }
    if (kind === "text" && norm(value)) {
      // Some plans carry both a visible label and its requested value.
      // An unrelated occurrence outside the labelled group is insufficient.
      const expected = norm(value);
      const labels = [
        ...document.querySelectorAll(
          "main *,[role=main] *,section *,article *,dt,th,label,h1,h2,h3,h4,h5,h6,strong,b",
        ),
      ].filter(
        (el) =>
          el.childElementCount < 3 &&
          shown(el) &&
          norm(el.innerText).replace(/[:：]$/, "") === text &&
          !el.closest("button,nav,script,style,template,select"),
      );
      const anchors = labels.filter(
        (el) => !labels.some((other) => other !== el && el.contains(other)),
      );
      if (anchors.length !== 1)
        return pass(
          anchors.length ? null : false,
          target + " 항목을 특정하지 못함",
        );
      const label = anchors[0],
        near = label.nextElementSibling;
      const group = label.parentElement;
      if (
        !group ||
        group.matches("body,main,[role=main]") ||
        group.closest("[aria-busy=true]")
      )
        return pass(null, target + " 표시 영역 불명확");
      const zone = near || group;
      if (zone === group && group.childElementCount > 3)
        return pass(null, target + " 표시 영역 불명확");
      const hit = shown(zone) && norm(zone.innerText).includes(expected);
      return pass(
        hit,
        target + " 항목에 " + value + (hit ? " 표시됨" : " 없음"),
      );
    }
    if (kind === "text" || kind === "absent") {
      const positive = kind === "text";
      const button = buttons.find(
        (el) =>
          text &&
          title(el).includes(text) &&
          !actions.some(
            (a) => a.op === "click" && norm(a.ref?.name) === title(el),
          ),
      );
      if (button) return pass(positive, target + " 버튼 값 표시됨");
      if (extended && old.pass === null && text) {
        const candidates = all.filter(
          (el) =>
            shown(el) &&
            !el.matches("input[type=password],input[type=hidden]") &&
            title(el) === text,
        );
        if (candidates.length === 1)
          return pass(positive, target + " 접근성 이름 확인");
      }
      return old;
    }
    if (kind === "error" && old.pass === true && /미확인/.test(old.why))
      return pass(true, target + " aria-invalid 속성 확인");
    if (
      kind === "count" &&
      out.table &&
      prior?.table &&
      out.table.id === prior.table.id
    ) {
      const table = tables[0];
      if (
        !shown(table) &&
        !checks.some(
          (c) =>
            c.kind === "text" &&
            norm(document.body.innerText).includes(norm(c.target)),
        )
      )
        return pass(null, "기준 표가 보이지 않음");
      const rows = [...table.tBodies]
        .flatMap((b) => [...b.rows])
        .filter(shown)
        .filter(
          (r) =>
            !(
              r.cells.length === 1 &&
              r.cells[0].colSpan > 1 &&
              /\b(?:no|empty|none)\b|없/.test(norm(r.innerText))
            ),
        );
      if (!table.tBodies.length || table.closest("[aria-busy=true]"))
        return pass(null, "기준 표 로딩 중");
      return pass(
        rows.length === +value,
        "표의 데이터 행 " + rows.length + "개 · 기대 " + value,
      );
    }
    if (kind === "count" && !out.key && prior?.hook) {
      const parent = document.getElementById(prior.hook);
      if (
        parent &&
        parent.children.length === 0 &&
        !parent.matches("[aria-busy=true]")
      )
        return pass(+value === 0, "항목 0개 · 기대 " + value);
    }
    if (kind === "count" && old.pass === null && extended) {
      const containers = [
        ...document.querySelectorAll(
          "main [role=list],main ul,main ol,main tbody,main [role=listbox],main [role=grid]",
        ),
      ].filter(
        (e) => shown(e) && !e.closest("nav,header,footer,[aria-busy=true]"),
      );
      if (containers.length === 1) {
        const entries = [...containers[0].children].filter((e) =>
          e.matches("li,tr,[role=row],[role=listitem],[role=option]"),
        );
        if (
          entries.length &&
          entries.length === containers[0].children.length
        ) {
          const n = entries.filter(shown).length;
          return pass(
            n === +value,
            "목록 접근성 역할로 확인한 항목 " + n + "개 · 기대 " + value,
          );
        }
      }
    }
    if (kind === "value") {
      const el = all[targets[i] - 1];
      if (
        el &&
        !el.matches(
          "input:not([type=button]):not([type=submit]),textarea,select",
        )
      )
        return pass(null, target + " 입력란 미확인");
      if (!el && extended) {
        const candidate = find(
          text,
          "textarea,select,input:not([type=password]):not([type=hidden]):not([type=submit]):not([type=button])",
        );
        if (candidate)
          return pass(
            norm(candidate.value) === norm(value),
            target + " 이름으로 입력값 대조",
          );
      }
    }
    if (kind === "badge" && extended && old.pass === null) {
      const counters = [
        ...document.querySelectorAll(
          "output,[role=status],[data-count],[aria-live]",
        ),
      ].filter((n) => shown(n) && /^\d+$/.test(norm(n.innerText)));
      if (
        counters.length === 1 &&
        norm(counters[0].getAttribute("aria-label")).includes(text)
      )
        return pass(
          +counters[0].innerText === +value,
          target + " 수량 " + counters[0].innerText,
        );
    }
    return old;
  });
  return { ...out, results };
}
