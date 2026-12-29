// Capture small, non-textual measurements. DOM identities only live in one document.
// The page never receives the expected outcome or the selected probe.
function init() {
  const ids = new WeakMap();
  let sequence = 0, opener = null, priorEdit, priorDialog, dragging = false;
  const id = el => {
    if (!el) return 0;
    if (!ids.has(el)) ids.set(el, ++sequence);
    return ids.get(el);
  };
  const dialogSelector = 'dialog[open],[role="dialog"],[role="alertdialog"],[aria-modal="true"]';
  document.addEventListener("click", event => {
    const target = event.target.closest?.('button,a[href],[role="button"],[tabindex],input');
    if (target) opener = target;
  }, true);
  document.addEventListener("dragstart", () => { dragging = true; }, true);
  document.addEventListener("dragend", () => { dragging = false; }, true);

  // Intersect with every clipping ancestor, including horizontal carousels.
  function area(el, view) {
    const rect = el.getBoundingClientRect();
    let left = Math.max(view.x, rect.left), right = Math.min(view.right, rect.right);
    let top = Math.max(view.y, rect.top), bottom = Math.min(view.bottom, rect.bottom);
    for (let p = el.parentElement; p && right > left && bottom > top; p = p.parentElement) {
      const style = getComputedStyle(p);
      if (style.overflowX === "visible" && style.overflowY === "visible") continue;
      const box = p.getBoundingClientRect();
      if (style.overflowX !== "visible") {
        left = Math.max(left, box.left + p.clientLeft);
        right = Math.min(right, box.left + p.clientLeft + p.clientWidth);
      }
      if (style.overflowY !== "visible") {
        top = Math.max(top, box.top + p.clientTop);
        bottom = Math.min(bottom, box.top + p.clientTop + p.clientHeight);
      }
    }
    return {width:Math.max(0,right-left), height:Math.max(0,bottom-top), rect};
  }

  // Choose a horizontally dominant sibling, then look for repeated rows inside
  // it. A neighboring column or the presence of an off-screen DOM node cannot
  // satisfy the visibility goal. Bound reads even for long lists.
  function items(nodes, view) {
    let column, score = 0;
    for (const parent of nodes) {
      const n = parent.childElementCount;
      if (n < 2 || n > 48) continue;
      const first = parent.children[0].getBoundingClientRect();
      const next = parent.children[1].getBoundingClientRect();
      if (first.width < 96 || first.height < 72 || next.width < 96 ||
          Math.abs(next.x - first.x) < first.width * .7 || Math.abs(first.y-next.y) > 32) continue;
      // Track the visible width of each column within the horizontal scroller.
      // A shared vertical scroll can hide all rows of a shorter column.
      let scroller = parent;
      while (scroller && !(scroller.scrollWidth > scroller.clientWidth + 6 &&
        /auto|scroll|overlay/.test(getComputedStyle(scroller).overflowX))) scroller = scroller.parentElement;
      if (!scroller) continue;
      const viewport = area(scroller,view);
      if (!viewport.width || !viewport.height) continue;
      for (const el of parent.children) {
        const r = el.getBoundingClientRect();
        const width = Math.min(view.right, viewport.rect.right, r.right) -
          Math.max(view.x, viewport.rect.left, r.left);
        const size = width * viewport.height;
        if (size > score && width >= r.width * .5 && r.width >= 96) {
          column = el;
          score = size;
        }
      }
    }
    if (!column) return null;
    let best = null, largest = 0;
    for (const parent of [column,...column.querySelectorAll("*")].slice(0,120)) {
      if (parent.childElementCount < 2) continue;
      const sets = new Map();
      for (const el of [...parent.children].slice(0,64)) {
        const rect = el.getBoundingClientRect();
        if (rect.height < 24 || rect.width < column.clientWidth * .5) continue;
        const key = el.tagName + "-" + (el.getAttribute("role") || "");
        if (!sets.has(key)) sets.set(key,[]);
        sets.get(key).push(el);
      }
      for (const group of sets.values()) {
        if (group.length < 2) continue;
        const a = group[0].getBoundingClientRect(), b = group[1].getBoundingClientRect();
        if (b.top < a.top + a.height * .7 || Math.abs(a.left-b.left) > 24) continue;
        const volume = a.width * a.height * group.length;
        if (volume <= largest) continue;
        largest = volume;
        const visible = group.filter(el => {
          const box = area(el, view);
          return box.width * box.height >= box.rect.width * box.rect.height / 2 &&
            getComputedStyle(el).visibility === "visible";
        }).length;
        best = {id:id(column), count:group.length, visible};
      }
    }
    return best;
  }

  const read = () => {
    const vv = visualViewport;
    const view = {x:vv?.offsetLeft || 0,y:vv?.offsetTop || 0};
    view.right = view.x + (vv?.width || innerWidth);
    view.bottom = view.y + (vv?.height || innerHeight);
    const active = document.activeElement;
    const focus = active && !["HTML","BODY"].includes(active.tagName) ? active : null;
    const edit = focus && (focus.matches('input:not([type="hidden"]),textarea,select') || focus.isContentEditable);
    const dialogs = [...document.querySelectorAll(dialogSelector)].filter(el =>
      el.getClientRects().length && getComputedStyle(el).visibility === "visible");
    const panel = focus?.closest(dialogSelector) || dialogs.at(-1);
    const label = panel?.getAttribute("aria-label") || panel?.getAttribute("aria-labelledby");
    const changed = !!panel && !!priorDialog &&
      (priorDialog.node !== panel || priorDialog.label !== label);
    priorDialog = panel ? {node:panel,label} : null;

    let field = null;
    if (edit) {
      const {rect,width,height} = area(focus,view);
      const hit = document.elementFromPoint(rect.x+rect.width/2, rect.y+rect.height/2);
      // Never serialize the value, an accessible name or a DOM snippet.
      const value = focus.isContentEditable ? focus.textContent : focus.value;
      field = {
        id:id(focus), x:Math.round(rect.x), y:Math.round(rect.y), bottom:Math.round(rect.bottom),
        visible:rect.width > 0 && rect.height > 0 && width >= rect.width-1 &&
          height >= rect.height-1 && !!hit && focus.contains(hit),
        filled:!!value, same:!!priorEdit && priorEdit === value,
      };
      priorEdit = value;
    } else priorEdit = null;

    const nodes = [document.scrollingElement];
    const walker = document.createTreeWalker(document.body,NodeFilter.SHOW_ELEMENT);
    while (nodes.length < 1500 && walker.nextNode()) nodes.push(walker.currentNode);
    const scroll = [];
    for (const el of nodes) {
      if (!el || el.clientHeight < 32 || el.scrollHeight-el.clientHeight < 4) continue;
      if (el !== document.scrollingElement && !/auto|scroll|overlay/.test(getComputedStyle(el).overflowY)) continue;
      const a = area(el, view);
      if (a.width && a.height) scroll.push({id:id(el), y:Math.round(el.scrollTop)});
      if (scroll.length === 32) break;
    }
    return {top:Math.round(view.y), bottom:Math.round(view.bottom), field, focus:id(focus),
      opener:id(opener), dialog:id(panel), changed, scroll, items:items(nodes,view),
      dragging:dragging || !!document.querySelector('[aria-grabbed="true"]')};
  };
  Object.defineProperty(window, Symbol.for("framepick.qa.dom.v1"), {value:read});
}

export async function install(page) {
  await page.addInitScript(init);
}

export async function observe(page) {
  return page.evaluate(() => window[Symbol.for("framepick.qa.dom.v1")]?.() ?? null);
}

export function verify(kind, before, after) {
  const result = (defect,reason) => ({defect,reason});
  const unknown = result(null,"이 동작을 판정할 DOM 근거가 부족합니다.");
  if (!before || !after) return unknown;
  const a = before.field, b = after.field;
  switch (kind) {
    case "items-visible": {
      const group = after.items;
      if (!group || before.items?.id === group.id) return unknown;
      return result(group.visible === 0, "이동한 열의 반복 항목 "+group.count+"개 중 "+group.visible+"개가 절반 이상 보임");
    }
    case "input-stable": {
      if (!a || !b || a.id !== b.id) return unknown;
      const distance = Math.max(Math.abs(a.x-b.x),Math.abs(a.y-b.y));
      return result(distance > 16, "입력란 이동 "+distance+"px · 허용 16px");
    }
    case "input-visible":
      if (!b) return a ? result(true,"입력란에서 포커스가 빠짐") : unknown;
      return result(!b.visible,"입력란 "+b.y+"~"+b.bottom+"px · 가시 영역 "+after.top+"~"+after.bottom+"px · "+(b.visible?"노출":"가림"));
    case "edit-retained":
      if (!a) return unknown;
      if (before.dialog !== after.dialog || after.changed) return result(true,"편집 중 대화상자가 닫히거나 변경됨");
      if (!b || a.id !== b.id) return result(true,"편집 중인 입력란의 포커스가 사라짐");
      if (a.filled && !b.same) return result(true,"기존 입력값 변경");
      if (!a.filled && !b.filled) return unknown;
      return result(!b.visible,"입력값과 포커스 유지 · 입력란 "+(b.visible?"노출":"가림"));
    case "dialog-changed":
      if (!before.dialog) return unknown;
      if (!after.dialog) return result(true,"다음 대화상자가 열리지 않음");
      return result(!after.changed,after.changed?"활성 대화상자가 바뀜":"동일한 대화상자 유지");
    case "dialog-open":
      if (before.dialog) return unknown;
      return result(!after.dialog,after.dialog?"대화상자 열림":"대화상자가 열리지 않음");
    case "scroll": {
      const deltas = before.scroll.flatMap(old => after.scroll.filter(n=>n.id===old.id).map(n=>Math.abs(n.y-old.y)));
      if (!deltas.length) return unknown;
      const delta = Math.max(...deltas);
      return result(delta < 2 || after.dragging,"세로 스크롤 "+delta+"px"+(after.dragging?" · 드래그 감지":""));
    }
    case "focus-return":
      if (!before.dialog || !before.opener) return unknown;
      if (after.dialog) return result(true,"대화상자가 닫히지 않음");
      return result(before.opener !== after.focus,before.opener === after.focus ?
        "대화상자를 연 요소로 포커스 복원" : (after.focus?"다른 요소로 포커스 이동":"문서 본문으로 포커스 이탈"));
    default: return unknown;
  }
}
