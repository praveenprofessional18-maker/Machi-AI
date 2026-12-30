const { chromium } = require('playwright');
const assert = require('node:assert/strict');
const {pathToFileURL} = require('node:url');
const path = require('node:path');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROMIUM || '/usr/bin/chromium',headless:true,args:['--no-sandbox']});
 try {
  const page=await browser.newPage({viewport:{width:1200,height:850}});
  const errors=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.goto(pathToFileURL(path.join(__dirname,'index.html')).href);
  await page.waitForFunction(()=>window.avatar && window.avatar.ready);
  for (const [state,frame] of Object.entries({idle:0,listening:3,thinking:4,speaking:2,greeting:5,happy:0,explaining:7,error:8})){
   await page.locator('button[data-state="'+state+'"]').click();
   assert.equal(await page.locator('#avatar').getAttribute('data-state'),state);
   assert.equal(await page.locator('#avatar').getAttribute('data-frame'),String(frame));
  }
  await page.locator('button[data-state="greeting"]').click();
  await page.waitForFunction(()=>window.avatar.frame===6);
  await page.locator('#stop').click();
  assert.equal(await page.locator('#avatar').getAttribute('data-state'),'idle');
  await page.evaluate(()=>document.querySelector('#avatar').dispatchEvent(new CustomEvent('machi:state',{detail:{state:'thinking'}})));
  assert.equal(await page.locator('#avatar').getAttribute('data-state'),'thinking');
  await page.evaluate(()=>{
    const events = new EventTarget(); window.avatar.bindUtterance(events); events.dispatchEvent(new Event('start'));
    if(window.avatar.state!=='speaking') throw Error('speech event did not start');
    events.dispatchEvent(new Event('end'));
    if(window.avatar.state!=='idle') throw Error('speech event did not end');
  });
  await page.evaluate(()=>{
    const fakeAudio = new EventTarget(); fakeAudio.paused=true;fakeAudio.ended=false;
    window.avatar.bindAudio(fakeAudio);
    fakeAudio.paused=false;fakeAudio.dispatchEvent(new Event('playing'));
    if(window.avatar.state!=='speaking') throw Error('audio event did not start');
    fakeAudio.paused=true;fakeAudio.dispatchEvent(new Event('pause'));
    if(window.avatar.state!=='idle') throw Error('audio event did not stop');
    window.avatar.audioCleanup();
  });
  await page.locator('button[data-state="thinking"]').click();
  await page.screenshot({path:path.join(__dirname,'../preview.png')});
  assert.deepEqual(errors,[]);
  console.log('PASS: sprite loaded, 8 states, wave frame transition, stop, custom event, speech/audio event wiring, no browser page errors.');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
