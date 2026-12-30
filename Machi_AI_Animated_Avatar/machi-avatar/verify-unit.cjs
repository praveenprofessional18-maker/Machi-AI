const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const src=fs.readFileSync(path.join(__dirname,'avatar.js'),'utf8');
class FakeElement extends EventTarget{
 constructor(){super();this.dataset={};this.classList={add(){}};this.style={setProperty(k,v){this[k]=v}};}
 append(){} replaceChildren(...nodes){this.children=nodes;} setAttribute(k,v){this[k]=v;}
}
global.window=global;
global.document={currentScript:null,createElement:()=>new FakeElement()};
global.Image=class{set src(v){this._src=v;this.naturalWidth=1024;this.naturalHeight=1536;queueMicrotask(()=>this.onload())}get src(){return this._src}};
global.matchMedia=()=>({matches:false});
global.requestAnimationFrame=f=>setTimeout(f,16);global.cancelAnimationFrame=clearTimeout;
require('./avatar.js');
(async()=>{
 const a=new MachiAvatar(new FakeElement());
 await new Promise(r=>setImmediate(r));
 assert(a.ready);
 for(const [s,f] of Object.entries({idle:0,listening:3,thinking:4,speaking:2,greeting:5,happy:0,explaining:7,error:8})){
  assert.equal(a.setState(s),true);assert.equal(a.root.dataset.state,s);assert.equal(a.frame,f);
 }
 assert.equal(a.setState('unknown'),false);
 a.setState('greeting');
 await new Promise(r=>setTimeout(r,220));
 assert.equal(a.frame,6);
 a.root.dispatchEvent(new CustomEvent('machi:state',{detail:{state:'thinking'}}));
 assert.equal(a.state,'thinking');
 const speech=new EventTarget();
 a.bindUtterance(speech);
 speech.dispatchEvent(new Event('start'));assert.equal(a.state,'speaking');
 speech.dispatchEvent(new Event('end'));assert.equal(a.state,'idle');
 const audio=new EventTarget();audio.paused=true;audio.ended=false;
 a.bindAudio(audio);
 audio.paused=false;audio.dispatchEvent(new Event('playing'));assert.equal(a.state,'speaking');
 audio.paused=true;audio.dispatchEvent(new Event('pause'));assert.equal(a.state,'idle');
 a.destroy();assert.equal(a.timer,null);assert.equal(a.root.children.length,0);
 console.log('PASS: 8 states, wave transition, invalid state handling, speech/audio event wiring, custom state event and cleanup (mock DOM).');
})().catch(e=>{console.error(e);process.exit(1)});
