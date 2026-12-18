const {mkdirSync}=require('node:fs');
const {pathToFileURL}=require('node:url');
const remote = process.env.DEMO_URL;
const target = remote ? new URL(remote).href : pathToFileURL('dist/demo/index.html').href;
const output = remote ? 'reports/dashboard-amplify' : 'reports/dashboard';
mkdirSync(output,{recursive:true});
const {chromium}=require('playwright-core'),assert=require('node:assert/strict');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 for(const width of [1340,390,320,1024]){
 const page=await browser.newPage({viewport:{width,height:950}});
 const errors=[];
 page.on('request', req=>{if(req.url()!==target) errors.push(req.url())}); page.on('pageerror',e=>errors.push(e.message));
 const response = await page.goto(target);
 if(remote) {
   assert.equal(response.status(), 200);
   assert.deepEqual(await response.body(), require('node:fs').readFileSync('dist/demo/index.html'));
 }
 const count=async selector=>page.locator(selector).count();
 const click=selector=>page.locator(selector).click();
 await page.screenshot({path:output+'/'+width+'.png',fullPage:true});
 assert.deepEqual(errors,[]);
 assert.equal(await count('.review'),1);
 assert.equal(await count('.unknown'),1);
 assert.equal(await count('.gone'),2);
 await click('[data-key=unknown]');assert.equal(await count('details'),1);
 await click('summary');assert.match(await page.locator('details p').innerText(),/권한/);
 await click('[data-run="2"]');await click('[data-run="3"]');
 assert.equal(await count('.gone'),4);assert.equal(await count('.unknown'),0);
 await click('[data-key=review]');assert.equal(await count('.empty'),1);
 for(let a=0;a<4;a++)for(let b=a+1;b<4;b++){
 await click('#reset'); await click('[data-run="0"]');await click('[data-run="2"]');
 await click('[data-run="'+b+'"]');await click('[data-run="'+a+'"]');
 assert.equal(await count('[data-run][aria-pressed=true]'),2);
 assert.equal(await count('.review'), b===1?4:b===2?1:0);
 assert.equal(await count('.unknown'), a===2||b===2?1:0);
 assert.equal(await count('.gone'), b===1?0:b===2?2:a===2?1:4);
 assert.equal(await page.evaluate(()=>document.body.scrollWidth<=innerWidth),true);
 }
 assert.deepEqual(errors,[]);console.log(width,'OK');await page.close()
 }
 }finally{await browser.close()}
})()
