// Held-out DOM oracle. Only the final visible value at the intended destination counts.
import assert from 'node:assert/strict';

const expected = {
  'calc-sign': [['#calcScreen', '-7']],
  'monthly-total': [['#totalMensal', '63,00 € /mês'], ['#totalAnual', '756,00 € /ano']],
  'digit-input': [['#display', '2']],
  'split-bill': [['#r-tip', '$8.00'], ['#r-total', '$48.00'], ['#r-per-person', '$24.00']],
  'cart-count': [['#navbar a[href="cart.html"]', 'Cart 1']],
  'fresh-digit': [['#inputWindow', '7']],
  'erase-digit': [['.screen', '0']],
  'repeat-plus': [['.display', '5']],
  'hold-operand': [['.display', '3']],
};

export async function evaluate(page, id) {
  const checks = expected[id];
  assert(Array.isArray(checks), 'Unknown data task');
  const fields = await page.evaluate(selectors => selectors.map(selector => {
    const nodes = document.querySelectorAll(selector);
    if (nodes.length > 1) throw Error('Ambiguous destination ' + selector);
    if (!nodes.length) return null;
    const field = nodes[0], box = field.getBoundingClientRect();
    if (!box.width || !box.height ||
        !field.checkVisibility({visibilityProperty:true, opacityProperty:true})) return null;
    const value = field instanceof HTMLInputElement ? field.value : field.innerText;
    return value.replace(/\s+/gu, ' ').trim();
  }), checks.map(([selector]) => selector));
  return {
    defect: checks.some(([, target], index) => fields[index] !== target),
    evidence: checks.map(([selector, target], i) =>
      selector + ' 관찰값 ' + (fields[i] === null ? '표시되지 않음' : JSON.stringify(fields[i])) +
      ' (기대값 ' + JSON.stringify(target) + ')').join(' · '),
  };
}
