// Independent DOM oracle for the private reference runner.
export async function evaluate(page, id) {
  if (!['mortgage-escape', 'mortgage-close'].includes(id)) throw Error('Unknown task');
  return page.evaluate(() => {
    const modal = document.querySelector('#settingsModal');
    const trigger = document.querySelector('#settingsBtn');
    const gate = document.querySelector('#authGate');
    const visible = el => el.getClientRects().length > 0 && getComputedStyle(el).visibility === 'visible';
    if (!gate || !trigger || !modal || visible(gate) || !visible(trigger)) {
      throw Error('No active guest calculator session');
    }
    const open = visible(modal);
    return {defect: open, evidence: open ? '설정 창이 열려 있음' : '설정 창이 닫힘'};
  });
}
