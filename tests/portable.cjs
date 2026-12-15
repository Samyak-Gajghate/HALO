const assert = require('node:assert/strict');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const {chromium,firefox,webkit} = require('playwright');

async function main(){
 const engine = process.env.ENGINE || 'chromium';
 const browser = await ({chromium,firefox,webkit})[engine].launch({
   headless:true, ...(engine==='chromium'?{channel:process.env.CHANNEL||undefined,args:['--mute-audio']}: {})
 });
 try {
  const page = await browser.newPage({viewport:{width:1366,height:768}});
  page.setDefaultTimeout(10000);
  const errors=[], requests=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(/^https?:/.test(r.url()))requests.push(r.url())});
  const base=path.resolve(process.argv[2]||'.');
  await page.goto(pathToFileURL(path.join(base,'HALO.html')).href);
  await page.waitForFunction(()=>document.querySelector('audio').duration>30);
  await page.click('#play');
  await page.waitForFunction(()=>audio.currentTime>0.5 && bins && Math.max(...bins)>10);
  await page.click('#play');
  assert(await page.evaluate(()=>audio.paused));
  console.log('PASS demo decoding, nonzero frequency data, pause');
  await page.click('#studio');
  const scenes=new Set();
  for(const name of ['Eclipse','Silk','Resonance']){
    await page.selectOption('#scene',{label:name});
    await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    scenes.add(await page.evaluate(()=>canvas.toDataURL().slice(-1500)));
  }
  assert.equal(scenes.size,3);
  await page.selectOption('#palette',{label:'Lagoon'});
  assert.equal(await page.evaluate(()=>document.documentElement.style.getPropertyValue('--ink')),'#69ffd1');
  await page.click('#studio');
  console.log('PASS scenes, color and Studio controls');
  const mp3=Buffer.from(await page.evaluate(()=>tracks[0].url.split(',')[1]),'base64');
  const song=name=>({name,mimeType:'audio/mpeg',buffer:mp3});
  await page.setInputFiles('#music',[song('A & B.mp3'),song('Other.mp3'),{name:'A & B.lrc',mimeType:'text/plain',buffer:Buffer.from('[00:00.00]First\n[00:08.00]Second\n[00:24.00]Third')}]);
  await page.waitForFunction(()=>audio.currentTime>0.2 && !audio.paused && document.querySelector('.active')?.textContent==='First');
  await page.click('#play');
  await page.click('#lines button:last-child');
  await page.waitForFunction(()=>Math.abs(audio.currentTime-8)<0.3 && document.querySelector('.active')?.textContent==='Second');
  await page.click('#next');
  await page.waitForFunction(()=>audio.currentTime>0.2 && document.getElementById('name').textContent==='Other');
  await page.click('#prev');
  await page.waitForFunction(()=>audio.currentTime>0.1 && document.getElementById('name').textContent==='A & B');
  console.log('PASS file imports, LRC synchronization, lyric seek and queue navigation');
  await page.setViewportSize({width:1024,height:600});
  await page.click('#studio');
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.click('#play');
  assert.deepEqual(errors,[]);
  assert.deepEqual(requests,[]);
  console.log('PASS small laptop viewport, offline operation, no script errors',process.platform,engine,browser.version());
 } finally {await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
