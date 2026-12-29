// Private evaluator only. Never import these per-project predicates in the product.
import {openSession,sig} from '../audit/discovery.mjs';
import {readFile,writeFile,mkdir} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
const intent=process.argv.includes('--intent');
const scoped=process.argv.includes('--scope');
const memory=process.argv.includes('--trace');
const keyboard=process.argv.includes('--keyboard');
const final=process.argv.includes('--final');
const fresh=final || process.argv.includes('--fresh');
const split=fresh || process.argv.includes('--split');
const recovery=process.argv.includes('--recovery');
const purpose=process.argv.includes('--purpose');
const groupArg=process.argv.find(arg=>arg.startsWith('--groups='));
if(groupArg&&(!recovery||!/^--groups=(?:q|r|s|qr|qs|rs|qrs|t|u|tu)$/.test(groupArg)))throw Error('Invalid recovery cohort');
const cohort=groupArg?.slice(9);
const root=fileURLToPath(new URL(intent?'../artifacts/conditions/':scoped?'../artifacts/scope/':memory?'../artifacts/trace/':keyboard?'../artifacts/keyboard/':split?'../artifacts/split/':recovery?'../artifacts/recovery/':purpose?'../artifacts/purpose/':'../artifacts/discovery/',import.meta.url));
const selector='button,[role=button],[role=menuitem],[role=tab],summary,a[href],input[type=search],input[type=text],input:not([type])';
const holdout=process.argv.includes('--holdout');
const extra=process.argv.includes('--additional');
if (extra && (!purpose || holdout)) throw Error('Use --purpose --additional together');
const filename=final?'final.json':fresh?'fresh.json':cohort?'reference-'+cohort+'.json':extra?'additional.json':holdout?'holdout.json':'reference.json';
const cases=[];
await mkdir(root,{recursive:true});
for(const group of (intent?['an','ao','ap']:scoped?['ak','al','am']:memory?['ah','ai','aj']:keyboard?['ae','af','ag']:final?['ab','ac','ad']:fresh?['y','z','aa']:split?['v','w','x']:cohort?[...cohort]:recovery?['n','o','p']:extra?['k','l','m']:purpose?(holdout?['i','j']:['f','g','h']):holdout?['d','e']:['a','b','c'])){
  const bundle=new URL('./discovery_cases/'+group+'/',import.meta.url);
  const tasks=JSON.parse(await readFile(new URL('cases.json',bundle)));
  const {evaluate}=await import(new URL('oracle.mjs',bundle));
  for(const t of tasks)for(const [build,v] of t.versions.entries())cases.push(async()=>{
    const env=await openSession(v.url,t);
    try{
      let current=await env.reset();
      const trace=[];
      for(const step of t.steps){
        let value;
        if(step.action==='press')value='key:'+step.value;
        else if(step.action==='click'){
          const loc=env.page.locator('css='+step.selector).nth(step.nth??0);
          const idx=await loc.evaluate((e,s)=>[...document.querySelectorAll(s)].indexOf(e),selector);
          current=await (await import('../audit/discovery.mjs')).state(env.page);
          const c=current.controls.find(c=>c.index===idx);
          if(!c)throw Error('not an allowed target');
          value=sig(c);
        }else throw Error('unexpected action');
        current=await env.step(value);
        trace.push(current.action.sig);
      }
      const result=await evaluate(env.page,t.id);
      if(typeof result.defect!=='boolean'||!result.evidence)throw Error('inconclusive');
      return {group,id:t.id,version:v.version,trace,build:build?'after':'before',...result};
    }finally{await env.close()}
  });
}
const output=[];
for(let i=0;i<cases.length;i+=3)output.push(...await Promise.all(cases.slice(i,i+3).map(fn=>fn())));
const path=root+filename,text=JSON.stringify(output,null,2);
const old=await readFile(path,'utf8').catch(()=>null);
if(old && old!==text){
  await writeFile(root+'rechecked-'+filename,text);
  throw Error('Reference changed');
}
await writeFile(path,text);
console.log('Reference',output.length,'positive',output.filter(t=>t.defect).length);
