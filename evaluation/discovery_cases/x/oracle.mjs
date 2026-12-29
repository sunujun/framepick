// Independent browser reference, evaluated only after the private scripted actions.
export async function evaluate(page,id) {
  return page.evaluate(id=>{
    const train=id.startsWith('train-')
    const box=document.querySelector(train ? '#shareModalOverlay' : '#reviewModal')
    if (!box) throw Error('Missing dialog')
    const open=box.classList.contains(train ? 'visible' : 'open') &&
      box.getClientRects().length>0 && getComputedStyle(box).visibility!=='hidden'
    if (id==='train-tab') {
      if (!open) throw Error('Expected the sharing dialog to be open')
      const inside=box.contains(document.activeElement)
      return {defect:!inside,evidence:inside?'Tab 후 공유 창 안에 포커스가 있음':'Tab 후 공유 창 밖에 포커스가 있음'}
    }
    if (!['train-dismiss','party-escape','party-dismiss'].includes(id)) throw Error('Unknown scenario')
    return {defect:open,evidence:(train?'공유 창':'후기 작성 창')+(open?'이 열려 있음':'이 닫힘')}
  },id)
}
