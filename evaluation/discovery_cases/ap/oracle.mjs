// Private postconditions derived from the upstream patches. No planner or model imports.
const scopes = {
  'sync-panel': ['#syncModalBackdrop', 'return', 'button.btn[onclick="openSyncModal()"]'],
  'staging-picker': ['#path-browser-overlay', 'close'],
  'eric-contact': ['#contact-modal', 'focus', 'input[name="name"]'],
  'clarity-intro': ['#onboarding-modal-box', 'focus', '#onboarding-step-1 button.btn-primary'],
  'diccio-actions': ['#fabMenu', 'focus', '#fabFavorites'],
  'renoverse-sheet': ['#nav-sheet', 'focus', 'a[href="demo.html"]'],
  'neumact-drawer': ['#mobDrawer', 'return', '#mobToggle'],
  'nisa-panel': ['#mobile-menu', 'close'],
  'garibay-work': ['#site-links', 'return', 'button.menu-btn'],
  'kenneth-dropdown': ['#mobileMenu', 'close'],
};

async function state(page, id) {
  if (!Object.hasOwn(scopes, id)) throw Error('Unknown example');
  return page.evaluate(([selector, rule, target]) => {
    const panels = document.querySelectorAll(selector);
    if (panels.length !== 1) throw Error('Unexpected panel count ' + selector);
    const panel = panels[0];
    const scope = rule === 'return' ? document : panel;
    const targets = target && scope.querySelectorAll(target);
    if (target && targets.length !== 1) throw Error('Unexpected target count ' + target);
    const expected = targets?.[0];
    const visible = el => {
      if (!el?.checkVisibility({opacityProperty:true, visibilityProperty:true})) return false;
      const r = el.getBoundingClientRect();
      return Math.min(innerWidth,r.right)-Math.max(0,r.left)>1 &&
        Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>1;
    };
    const active = document.activeElement;
    return {
      rule, open: visible(panel) && (rule !== 'focus' || visible(expected)),
      selected: !!expected && active === expected && visible(expected),
      inside: panel.contains(active) && visible(active),
      label: active.innerText?.trim().slice(0,40),
    };
  }, scopes[id]);
}

export async function checkOpen(page, id) {
  const s = await state(page,id);
  if (!s.open) throw Error('Expected open panel ' + id);
  const required = {'clarity-intro':'Explore first', 'renoverse-sheet':'Home', 'garibay-work':'Work'}[id];
  if (required && (!s.inside || s.label.toLowerCase() !== required.toLowerCase())) {
    throw Error('Missing intermediate focus ' + required);
  }
  if (id === "neumact-drawer" && !s.inside) throw Error('Expected focus inside ' + id);
}

export async function evaluate(page, id) {
  await page.waitForTimeout(380);
  const s = await state(page,id);
  if (s.rule === 'focus') {
    const reached = s.open && s.inside && s.selected;
    return {defect:!reached,evidence:reached?'패널 내부의 목표 요소로 포커스 이동':'패널 내부의 목표 요소에 포커스가 도달하지 않음'};
  }
  if (s.open) return {defect:true,evidence:'패널이 닫히지 않음'};
  if (s.rule === 'return') return {defect:!s.selected,evidence:s.selected?'패널 닫힘 · 버튼으로 포커스 복귀':'패널 닫힘 · 버튼으로 포커스 미복귀'};
  return {defect:false,evidence:'패널 닫힘'};
}
