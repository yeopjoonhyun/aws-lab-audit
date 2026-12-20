// Run against the loopback operator server with only synthetic network responses.
const {chromium} = require('playwright-core');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const origin = 'http://localhost:5173';
const api = 'https://api.invalid';
const domain = 'https://login.invalid';
const html = fs.readFileSync('dist/demo/index.html','utf8');
const data = JSON.parse(html.match(/const data = (.+);\n/)[1]);
const ids = data.runs.map(({report},i)=>report.scanned_at+'#test-'+i);
const dir = 'reports/operator-demo';
fs.mkdirSync(dir,{recursive:true});

(async()=>{
 const browser = await chromium.launch({channel:'chrome'});
 try {
  const page = await browser.newPage({viewport:{width:1280,height:850}});
  page.setDefaultTimeout(6000);
  const errors=[];
  page.on('pageerror', e=>errors.push(e.message));
  await page.route('**/*', async route=>{
    const req=route.request(), url=new URL(req.url());
    const json = body => route.fulfill({json:body,headers:{'access-control-allow-origin':origin}});
    if(url.origin===origin) {

      return route.continue();
    }
    if(url.origin===domain && url.pathname==='/oauth2/token') return json({access_token:'mock'});
    if(url.origin!==api || req.headers().authorization!=='Bearer mock') {
      errors.push('Unexpected request'); return route.abort();
    }
    if(url.pathname==='/scans') return route.fulfill({
      status:403, headers:{'access-control-allow-origin':origin}
    });
    if(url.pathname==='/runs') return json({runs:[...ids].reverse()});
    if(url.pathname==='/comparisons'){
      const {before,after}=req.postDataJSON();
      return json({changes:data.pairs[ids.indexOf(before)+'-'+ids.indexOf(after)]});
    }
    return json(data.runs[ids.indexOf(decodeURIComponent(url.pathname.slice(6)))].report);
  });
  await page.goto(origin+'/callback?code=mock&state=invalid');
  await page.waitForSelector('#status.error');
  await page.evaluate(()=>sessionStorage.setItem('pkce',JSON.stringify({state:'valid',verifier:'mock'})));
  await page.goto(origin+'/callback?code=mock&state=valid');
  await page.waitForSelector('#scan:enabled');
  const start=performance.now();
  const guided = process.argv.includes('--rehearse');
  const hold = async seconds => {
    if (guided) await page.waitForTimeout(Math.max(0,start+seconds*1000-performance.now()));
  };
  for (const [end,review,unknown,gone] of [[1,4,0,0],[2,1,1,2],[3,0,0,4]]) {
    const begin=performance.now();
    const click=async i=>{
      await page.locator('#timeline button').nth(3-i).click();
      await page.waitForSelector('#scan:enabled');
    };
    await click(0);
    await hold((end-1)*60+12);
    await click(end);
    await page.waitForSelector('#heading:has-text("→")');
    for (const [css,n] of [['review',review],['unknown',unknown],['gone',gone]])
      assert.equal(await page.locator('.'+css).count(),n);
    await hold((end-1)*60+28);
    await page.locator('summary').filter({has:page.locator(unknown?'.unknown':review?'.review':'.gone')}).first().click();
    assert.ok(await page.locator('details[open] p').innerText());
    await page.screenshot({path:path.join(dir,end+'.png'),fullPage:true});
    await hold((end-1)*60+46);
    if (guided) {
      await page.locator('details[open] summary').click();
      await page.locator('.note').scrollIntoViewIfNeeded();
    }
    await hold(end*60);
    console.log({end,review,unknown,gone,ms:Math.round(performance.now()-begin)});
  }
  console.log('total ms',Math.round(performance.now()-start));
  await page.click('#scan');
  await page.waitForSelector('#status.error');
  assert.match(await page.locator('#status').innerText(),/권한/);
  await page.setViewportSize({width:390,height:844});
  await page.click('#reload');
  await page.waitForSelector('#scan:enabled');
  assert.equal(await page.locator('#status.error').count(),0);
  assert.ok(await page.evaluate(()=>document.body.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);
 } finally { await browser.close(); }
})();
