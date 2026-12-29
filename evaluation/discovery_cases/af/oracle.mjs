// The benchmark never exposes these selectors, expected states or traces to the explorer.
const expectations = {
  'mobile-resort':     {panel:'#nav-list', opener:'#mobile-menu', restore:true},
  'mobile-resume':     {panel:'#mobile-nav', opener:'#hamburger', restore:true},
  'mobile-engineering':{panel:'#nav', opener:'#menuBtn', restore:true},
  'mobile-baisch':     {panel:'#navLinks', opener:'#burger'},
  'mobile-ucas':       {panel:'#navLinks', opener:'#menuToggle', restore:true},
  'mobile-capta':      {panel:'#navLinks', opener:'#menuBtn', restore:true},
  'mobile-jewellers':  {panel:'#main-menu', opener:'.hamburger', heading:'#collections h2'},
  'mobile-funay':      {panel:'#navLinks', opener:'#menuToggle'},
  'mobile-sreenivas':  {panel:'.nav-links', opener:'.hamburger'},
  'mobile-neuron':     {panel:'.nav-links', opener:'.mobile-menu', heading:'#services h2'},
  'mobile-gerbino':    {panel:'.nav-links', opener:'#hamburger'},
  'mobile-foundation': {panel:'.nav-links', opener:'.nav-burger', restore:true},
};

export async function observe(page, id) {
  if (!Object.hasOwn(expectations,id)) throw Error('Unknown case');
  return page.evaluate(({panel,opener,heading})=>{
    const nav=document.querySelector(panel);
    const button=document.querySelector(opener);
    const title=heading && document.querySelector(heading);
    if (!nav?.querySelector('a[href]') || !button || (heading && !title)) throw Error('Missing navigation or section');
    const visible=el=>{
      if (!el?.checkVisibility({opacityProperty:true,visibilityProperty:true})) return false;
      const r=el.getBoundingClientRect();
      const x=r.x+r.width/2, y=r.y+r.height/2;
      return r.width>0 && r.height>0 && x>=0 && x<innerWidth && y>=0 && y<innerHeight &&
        el.contains(document.elementFromPoint(x,y));
    };
    const active=document.activeElement;
    return {
      opened:[...nav.querySelectorAll('a[href]')].some(visible),
      restored:active===button && visible(button),
      local:nav.contains(active) && visible(active),
      arrived:!!title && visible(title),
    };
  },expectations[id]);
}

export async function evaluate(page,id) {
  const goal=expectations[id];
  if (goal.heading) await page.waitForTimeout(700); // allow the original site's animated scroll to settle
  const state=await observe(page,id);
  const notes=[state.opened?'메뉴 링크가 남음':'메뉴가 닫힘'];
  if (goal.restore) notes.push(state.restored?'메뉴 버튼에 포커스':'메뉴 버튼으로 복귀하지 않음');
  if (goal.heading) notes.push(state.arrived?'목적지 제목이 보임':'목적지 제목이 보이지 않음');
  return {
    defect:state.opened || (!!goal.restore && !state.restored) || (!!goal.heading && !state.arrived),
    evidence:notes.join(' · '),
  };
}
