// Decides by exact focused DOM element in the active demo, independent of version.
export async function evaluate(page,id) {
  if (!['trap-backward','trap-forward'].includes(id)) throw Error('Unknown scenario '+id);
  const expected=id==='trap-forward'?'first':'deactivate trap';
  const key=id==='trap-forward'?'Tab':'Shift+Tab';
  const focused=await page.evaluate(()=>{
    const panel=document.querySelector('#ifc.is-active');
    const buttons=panel?.querySelectorAll('button');
    if(buttons?.length!==3)throw Error('Expected enabled focus-trap demo');
    const active=document.activeElement;
    if (active===panel) return '컨테이너';
    if (active===buttons[0])return 'first';
    if (active===buttons[1])return 'second';
    if (active===buttons[2])return 'deactivate trap';
    return '컨테이너 밖';
  });
  return {defect:focused!==expected,evidence:key+' 1회 후 포커스 · '+focused+' (기대 '+expected+')'};
}
