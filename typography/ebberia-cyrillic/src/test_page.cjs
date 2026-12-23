const {chromium}=require('playwright-core');
const path=require('node:path');
const assert=require('node:assert/strict');
const fs=require('node:fs');
process.chdir(path.resolve(__dirname,'..'));
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME_BIN,headless:true,args:['--disable-background-networking','--disable-sync','--no-default-browser-check']});
 try{
 const page=await browser.newPage({viewport:{width:1350,height:1010},offline:true,acceptDownloads:true});
 const errors=[];
 page.on('pageerror',e=>errors.push(String(e).slice(0,120)));
 page.on('console',m=>{if(['warning','error'].includes(m.type()))errors.push(m.text().slice(0,125));});
 page.on('request',r=>{if(/^https?:/.test(r.url()))errors.push('unexpected external request');});
 await page.goto('file://'+path.resolve('index.html'));
 await page.evaluate(()=>document.fonts.ready);
 await page.emulateMedia({reducedMotion:'reduce'});
 assert.equal(await page.evaluate(()=>[...document.querySelectorAll('[id]')].map(e=>e.id).length===new Set([...document.querySelectorAll('[id]')].map(e=>e.id)).size),true);
 const check=async (expr)=>await page.evaluate(expr);
 assert.equal(await page.locator('#letters button').count(),33);
 const metrics=[];
 for(const x of [1440,1024,821,768,680,430,390,360,320]){
   await page.setViewportSize({width:x,height:875});
   await page.waitForTimeout(140);
   if(x===390){
   }
   metrics.push(await check(()=>[innerWidth,document.documentElement.scrollWidth,...[...document.querySelectorAll('#letters button,.copy,.controls')].filter(el=>el.clientWidth<el.scrollWidth-1).map(el=>el.tagName)]));
 }
 console.log('widths',metrics);
 assert.ok(metrics.every(([x,y,...other])=>x===y&&other.length===0));
 await page.setViewportSize({width:1250,height:880});
 await page.locator('#theme').click();
 await page.locator('#scale').fill('22');
 await page.locator('#example').selectOption('pan');
 await page.locator('#letters button').nth(7).click();
 assert.equal(await page.locator('#big1').innerText(),'Жж');
 await page.keyboard.press('ArrowRight');
 assert.equal(await page.locator('#big1').innerText(),'Зз');
 await page.keyboard.press('Escape');
 await page.locator('[data-mode=cap]').click();
 assert.equal(await page.locator('#letters button').nth(6).innerText(),'Ё');
 await page.locator('[data-mode=low]').click();
 assert.equal(await page.locator('#letters button').nth(6).innerText(),'ё');
 await page.locator('[data-mode=pair]').click();
 await page.locator('#top').click();
 await page.locator('#change').click();
 await page.fill('#input','Клён, ива и ясень. Лето. <b>Тест</b>');
 await page.locator('#form [type=submit]').click();
 assert.equal(await page.locator('#first').textContent(),await page.locator('#second').textContent());
 assert.equal(await page.locator('#second b').count(),0);
 await page.locator('#compareWith').selectOption('Website');
 await page.evaluate(()=>document.fonts.ready);
 assert.equal(await page.locator('#example').inputValue(),'pairs');
 await page.locator('#local').setInputFiles('sources/AveriaSerifLibre-Regular.ttf');
 await page.waitForFunction(()=>document.querySelector('#compareWith').value==='personal',{},{timeout:3000});
 assert.ok(await page.locator('#second').evaluate(e=>e.classList.contains('unavailable')));
 await page.locator('#letters button').nth(0).click();
 assert.equal(await page.locator('#big2').innerText(),'Нет буквы в шрифте');
 await page.locator('#analogs').check();
 assert.equal(await page.locator('#big2').innerText(),'Aa');
 await page.keyboard.press('ArrowRight');
 assert.equal(await page.locator('#big2').innerText(),'Нет аналога');
 await page.keyboard.press('Escape');
 await page.locator('#example').selectOption('latin');
 await page.evaluate(()=>document.fonts.ready);
 await page.locator('#reset').click();
 assert.equal(await page.locator('#scale').inputValue(),'28');
 for(const w of [325,500]){
    await page.locator('#limit').selectOption(String(w));
    for(const size of [22,24]){
       await page.locator('[data-size="'+size+'"]').click();
       assert.equal(await page.locator('#scale').inputValue(),String(size));
       await page.waitForTimeout(100);
       assert.equal(await page.locator('#first').evaluate(e=>e.offsetWidth),w);
       assert.equal(await page.locator('#second').evaluate(e=>e.offsetWidth),w);
    }
 }
 for(const ext of ['ttf','woff2']){
  await page.locator('#reset').click();
  await page.locator('#local').setInputFiles('fonts/EbbCyrillicStudy-Regular.'+ext);
  await page.waitForFunction(()=>document.querySelector('#compareWith').value==='personal',{},{timeout:3000});
  assert.equal(await page.locator('#second').textContent(),await page.locator('#first').textContent());
  await page.locator('#letters button').first().click();
  const checked=await page.evaluate(()=>{
    let count=0;
    for(const b of document.querySelectorAll('#letters button')){
      if(document.querySelector('#big1').textContent!==b.textContent||
         document.querySelector('#big2').textContent!==b.textContent||
         !getComputedStyle(document.querySelector('#big2')).fontFamily.startsWith('LocalProof'))break;
      count++;
      document.querySelector('#next').click();
    }
    return count;
  });
  assert.equal(checked,33);
  await page.keyboard.press('Escape');
 }
 const [download]=await Promise.all([page.waitForEvent('download',{timeout:5000}),page.locator('a.get').click()]);
 assert.equal(Buffer.compare(fs.readFileSync(await download.path()),fs.readFileSync('fonts/EbbCyrillicStudy-Regular.ttf')),0);
 assert.equal(errors.length,0);
 console.log('UI OK');
 }finally{await browser.close()}
})().catch(()=>{console.error('UI check failed');process.exitCode=1;});
