// Only for tablist keyboard regressions. A roving tab is a valid destination
// even though tabindex=-1 removes it from the pre-action Tab sequence.
import {createHash} from 'node:crypto';
import {replay as play} from './discovery.mjs';
import {hooks} from './scoped.mjs';

const norm=s=>(s||'').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}_]+/gu,' ').trim();
const treeOf=c=>c.scope.tree.map(([kind,name])=>[kind,norm(name)]);
const hash=(c,tree)=>createHash('sha256').update(JSON.stringify(
  [c.role,norm(c.name),tree,norm(c.scope.owner)])).digest('hex');
const valid=c=>c?.role==='tab' && c.scope && !c.scope.ambiguous &&
  c.scope.tree.filter(([role,name])=>role==='tablist' && norm(name)).length===1;

function compatible(c,t){
  if(!valid(c) || !c.onScreen || norm(c.name)!==norm(t.name))return false;
  const tree=treeOf(c);
  if(hash(c,tree)===t.path)return true;
  // A new, unnamed outer main landmark is permitted only if removing it
  // exactly recovers the previously pinned path, including the labelled list.
  return tree[0]?.[0]==='main' && !tree[0][1] && hash(c,tree.slice(1))===t.path;
}

export function decide(rule,frames){
  const original=hooks.decide(rule,frames);
  if(original.defect!==null || rule.kind!=='focus-bound' || frames.length<2)return original;
  const t=JSON.parse(rule.target);
  if(t.role!=='tab'||!t.path||t.source||t.avoid||!Array.isArray(t.sequence)||
      !/^Arrow(Left|Right|Up|Down)$/.test(t.sequence.at(-1)) ||
      JSON.stringify(frames.slice(1).map(f=>f.action?.name))!==JSON.stringify(t.sequence) ||
      frames.some(f=>f.boundary.busy||f.modal.count))return original;
  const matches=f=>f.controls.filter(c=>compatible(c,t));
  const before=frames.at(-2),after=frames.at(-1);
  const from=before.paint.focused,to=after.paint.focused;
  if(!valid(from)||!from.front||from.hidden||from.blocked||!to)return original;
  const group=JSON.stringify(treeOf(from));
  for(const frame of [frames[0],before,after]){
    const found=matches(frame);
    if(found.length!==1 || JSON.stringify(treeOf(found[0]))!==group ||
        norm(found[0].scope.owner)!==norm(from.scope.owner))return original;
  }
  if(norm(from.name)===norm(t.name))return original;
  const ok=valid(to)&&to.front&&!to.hidden&&!to.blocked&&norm(to.name)===norm(t.name)&&
    JSON.stringify(treeOf(to))===group && norm(to.scope.owner)===norm(from.scope.owner);
  const reason='같은 탭 목록 · '+from.name+' → '+to.name+' · 기대 '+t.name;
  return {defect:!ok,reason,visual:{status:'confirmed',reason}};
}

export const replay=(url,plan)=>play(url,plan,{...hooks,decide});
