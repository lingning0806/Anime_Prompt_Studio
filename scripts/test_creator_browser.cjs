// Optional Playwright regression, invoked inside smoke_packaged.py --browser.
const assert=require('node:assert/strict');
const {chromium}=require('playwright');
const base=process.env.STUDIO_TEMP_TEST_URL;
assert.match(base||'',/^http:\/\/127\.0\.0\.1:\d+$/);
const file=value=>({name:'fixture.json',mimeType:'application/json',buffer:Buffer.from(JSON.stringify(value))});
async function run(){
  const browser=await chromium.launch({headless:true,args:['--disable-background-networking']});
  try{
    const ctx=await browser.newContext({viewport:{width:1450,height:950},serviceWorkers:'block'});
    await ctx.route('**/*',r=>new URL(r.request().url()).origin===base?r.continue():r.abort());

    const p=await ctx.newPage(),errors=[];
    await p.addInitScript(()=>localStorage.setItem('studio_lang','zh'));
    p.on('pageerror',e=>errors.push(e.message));
    p.setDefaultTimeout(12000);
    const info=await (await p.request.get(base+'/api/config')).json();
    const notices=await (await p.request.get(base+'/api/announcements')).json();
    assert.equal(notices.current_version,info.app_version);
    for (const [lang,field] of [['zh','title'],['en','title_en'],['ja','title_ja']]){
      const popup=await ctx.newPage();
      popup.on('pageerror',e=>errors.push(e.message));
      await popup.addInitScript(l=>localStorage.setItem('studio_lang',l),lang);
      await popup.goto(base+'/workbench.html');
      await popup.click('#btnOpenUpdateModal');
      const dialog=popup.locator('#studioUpdateModal');
      await dialog.waitFor();
      const latest=notices.announcements[0];
      assert.equal(latest.id,'v'+info.app_version+'-release');
      assert((await dialog.innerText()).includes(latest[field]),lang+' release text');
      assert.equal(await dialog.locator('a[href$="/tag/v'+info.app_version+'"]').count(),1);
      await popup.close();
    }
    console.log('PASS announcements: '+info.app_version+' in Chinese, English and Japanese');
    await p.goto(base+'/creator.html#recipe');
    await p.waitForSelector('#cards .empty');
    await p.setInputFiles('#file',file({format:'xingying.recipe/1',settings:{
      width:832,height:1216,quality_mode:'draft',seed:123,regional_axis:'lr',regional_pct:50,
      regional_split:true,person_mode:'duo',second_char_side:'right'
    }}));
    await p.waitForSelector('#cards .card');
    assert(await p.isDisabled('#replay'));
    await p.fill('#title','Demo');
    await p.click('#save');
    await p.waitForSelector('#cards .card:has-text("Demo")');
    await p.click('#star');
    await p.waitForFunction(()=>document.querySelector('#star').textContent==='★');
    await p.click('#favorites');
    await p.click('#adjust');
    await p.selectOption('#xyRefine','secondary');
    await p.fill('#w1','0.63');
    const rect=await p.locator('.xy-box').first().boundingBox();
    await p.mouse.move(rect.x+14,rect.y+28);
    await p.mouse.down();
    await p.mouse.move(rect.x+32,rect.y+37,{steps:4});
    await p.mouse.up();
    assert(Number(await p.inputValue('#coord00'))>4);
    await p.click('#xyApply');
    await p.click('#adjust');
    assert.equal(await p.inputValue('#w1'),'0.63');
    await p.click('#xyReset');
    await p.click('nav a[href="#inspect"]');
    await p.setInputFiles('#workflow',file({graph:{
      '1':{class_type:'LoraLoader',inputs:{lora_name:'fixture.safetensors'}},
      '2':{class_type:'<b>X</b>',inputs:{model:['1',0]}}
    }}));
    await p.waitForSelector('#report .dep.unknown');
    assert.equal(await p.locator('#report .dep.missing').count(),0);
    assert.equal(await p.locator('#report b b').count(),0);
    await p.click('nav a[href="#comic"]');
    await p.waitForSelector('#noStory');
    await p.keyboard.press('Alt+b');
    assert(await p.evaluate(()=>document.documentElement.classList.contains('blur-all-media')));
    await p.keyboard.press('Alt+b');
    for(const label of ['Recipes','画像レシピ','成图配方']){
      await p.click('#agyLangToggle');
      await p.waitForFunction(text=>document.querySelector('nav a').innerText===text,label);
    }
    await p.setViewportSize({width:390,height:840});
    await p.click('nav a[href="#recipe"]');
    await p.waitForSelector('#cards .card');
    assert(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    assert.deepEqual(errors,[]);
    console.log('PASS browser: isolated template, editing, box drag, offline inspection, language, privacy, narrow view');
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
