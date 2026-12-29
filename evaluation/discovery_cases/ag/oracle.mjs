// These predicates are only used by the reference runner. Never send them to the agent.
async function inspect(page, id) {
  return page.evaluate(id => {
    const rules = {
      'concierge-chat': ['#chatDrawer', '#chatToggle', 'return'],
      'espresso-sync': ['#syncOverlay', '#syncBtn', 'close'],
      'sapi-close': ['#projectModal', 'button[data-project="sapi"]', 'return'],
      'lawnquote-map': ['#map-modal', '#btn-open-map', 'close'],
      'xiangqi-settings': ['#settings-overlay', '#gear-toggle', 'return'],
      'foundation-story': ['#publicDetailModal', null, 'inside'],
      'personae-settings': ['#settingsModal', 'button.nav-user-cog', 'close'],
      'wonga-intro': ['#music-modal', null, 'close'],
      'luna-drawer': ['#luna-drawer.is-open, header .nav-links', 'button[data-burger]', 'inside'],
      'jaisurya-mobile': ['#mobileMenu', '#burger', 'close'],
      'court-sidebar': ['#sidebar', '#sidebarToggle', 'close'],
    };
    if (!Object.hasOwn(rules, id)) throw Error('Unknown task');
    const [panel, opener, rule] = rules[id];
    const button = opener && document.querySelector(opener);
    if (opener && !button) throw Error('Trigger missing');
    const candidates = [...document.querySelectorAll(panel)];
    if (!candidates.length) throw Error('Panel missing');
    const shown = el => {
      const b = el.getBoundingClientRect(), css = getComputedStyle(el);
      return css.visibility === 'visible' && +css.opacity > 0 && b.width > 1 && b.height > 1 &&
        b.bottom > 1 && b.right > 1 && b.left < innerWidth && b.top < innerHeight;
    };
    const active = document.activeElement;
    let open = candidates.filter(shown);
    if (id === 'court-sidebar') open = open.filter(el=>el.classList.contains('open'));
    if (id === 'luna-drawer' && button.getAttribute('aria-expanded') !== 'true') open = [];
    return {rule, open:!!open.length, inside:open.some(el=>el.contains(active)), restored:!!button && active===button};
  }, id);
}

export async function checkOpen(page, id) {
  const state = await inspect(page, id);
  if (!state.open || (id === 'wonga-intro' && !state.inside)) throw Error('No matching open panel: '+id);
}

export async function evaluate(page, id) {
  // Allow the last exit transition and deferred focus restoration to finish.
  // Applies uniformly to the whole group and never waits for a particular verdict.
  await page.waitForTimeout(360);
  const {rule,open,inside,restored} = await inspect(page, id);
  if (rule === 'inside') return {defect:!open || !inside, evidence:!open ? '창이 닫힘' : inside ? '창 내부에 포커스' : '창 밖에 포커스'};
  if (open) return {defect:true, evidence:'창이 열려 있음'};
  if (rule === 'return') return {defect:!restored, evidence:restored ? '창 닫힘 · 원래 버튼에 포커스 복귀' : '창 닫힘 · 포커스 미복귀'};
  return {defect:false, evidence:'창이 닫힘'};
}
