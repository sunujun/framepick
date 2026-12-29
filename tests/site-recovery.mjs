import test from 'node:test';
import assert from 'node:assert/strict';
import {chromium} from 'playwright';
import {observe, crossCheck} from '../audit/recovery.mjs';
import {state} from '../audit/discovery.mjs';

test('A restored opener is not enough. Check the actual menu region with and without ARIA.',async()=>{
  const b=await chromium.launch();
  try {
    const page=await b.newPage({viewport:{width:390,height:600}});
    await page.setContent('<button>More</button><nav hidden style="background:blue"><a href="#a">One</a> <a href="#b">Two</a></nav>');
    async function frame(){
      const s=await state(page);
      Object.assign(s,{returned:true,originFrame:0,hasTrigger:true});
      await observe(page,s,await page.screenshot({type:'jpeg'}));
      return s;
    }
    const start=await frame();
    await page.click('button');
    await page.evaluate(()=>document.querySelector('nav').hidden=false);
    const opened=await frame();
    const check=last=>crossCheck({kind:'focus-return'},[start,opened,last]);
    const stuck=check(await frame());
    assert.equal(stuck.visual.status,'confirmed');
    assert.equal(stuck.defect,true);
    await page.evaluate(()=>document.querySelector('nav').hidden=true);
    const closed=check(await frame());
    assert.equal(closed.visual.status,'confirmed');
    assert.equal(closed.defect,false);
    const conflicting=await frame();
    conflicting.paint=opened.paint;
    assert.equal(check(conflicting).defect,null);
    assert.equal(check(conflicting).visual.status,'conflict');
  }finally{await b.close()}
});

test('No visual-only defect on unrelated changes and no verdict when the target is absent',()=>{
  const f={dialogs:0,expanded:0,layers:0,popovers:0,controls:[],focus:''};
  assert.equal(crossCheck({kind:'collapsed'},[f,f]).defect,null);
  assert.equal(crossCheck({kind:'focus-visible'},[f,f]).defect,null);
});

test('Shift+Tab starts from the revealed link, ignoring the background tab index',()=>{
  const link=(name,x,active=false)=>({name,role:'link',front:true,inScope:true,box:[x,1,x+4,6],active});
  const background=link('Help',1);
  const first=link('Design',10,true), last=link('Research',20);
  const f=(stops,focused)=>({paint:{stops,focused},focus:focused?.name,
     dialogs:0,expanded:0,popovers:0,layers:0,boundary:{index:4},action:{name:'Shift+Tab'}});
  const check=final=>crossCheck({kind:'wrap-links'},[f([background]),f([background,first,last],first),final]);
  const restored={...last,active:true};
  assert.equal(check(f([background,restored],restored)).defect,false);
  assert.equal(check(f([background,last],background)).defect,true);
});

test('An intermediate hidden focus stop matters even if the final name matches',()=>{
  const hidden={paint:{focused:{blocked:true}},focus:'Hidden'};
  const visible={focus:'Done',focusRole:'link',paint:{focused:{front:true}}};
  const result=crossCheck({kind:'focus-path',target:'Done'},[{},hidden,visible]);
  assert.equal(result.defect,true);
  assert.equal(result.visual.status,'confirmed');
});

test('A shortcut has to focus a visible main-content link on the specified press',async()=>{
  const b=await chromium.launch();
  try {
    const page=await b.newPage();
    const verdict=async html=>{
      await page.setContent(html+'<main id="start">Article</main>');
      await page.keyboard.press('Tab');
      const s=await state(page);
      s.action={name:'Tab'};
      await observe(page,s,await page.screenshot({type:'jpeg'}));
      return crossCheck({kind:'focus-order',target:'@main'},[{},s]).defect;
    };
    assert.equal(await verdict('<a href="#other">Skip to content</a>'),true);
    assert.equal(await verdict('<a href="#start" style="opacity:0">Jump</a>'),true);
    assert.equal(await verdict('<a href="#start">Jump</a>'),false);
  }finally{await b.close()}
});

test('A skip link can land at a section when there is no main landmark', async()=>{
  const b=await chromium.launch();
  try{
    const page=await b.newPage();
    for(const [title,defect] of [['Company logo',true],['Skip to content',false]]){
      await page.setContent('<a href="#intro">'+title+'</a><nav>Options</nav><section id="intro"><h1>Title</h1></section>');
      await page.keyboard.press('Tab');
      const s=await state(page);
      s.action={name:'Tab'};
      await observe(page,s,await page.screenshot({type:'jpeg'}));
      assert.equal(crossCheck({kind:'focus-order',target:'@main'},[{},s]).defect,defect);
    }
  }finally{await b.close()}
});
