const vm = require('node:vm'), fs = require('node:fs'), assert = require('node:assert/strict');
let tick, now=0, position=2500, playing=true, reduced={matches:false}, strokes=[], frames=0;
const ctx=new Proxy({
    clearRect(){frames++;strokes=[]},
    lineTo(x,y){strokes.push([x,y])},
    createRadialGradient(){return {addColorStop(){}}}
}, {get(obj,name){return obj[name]??(()=>{});}});
const canvas={clientWidth:800,style:{},isConnected:true,setAttribute(){},getContext(){return ctx}};
const document={body:{appendChild(){}},getElementById(){},createElement(){return canvas}};
const scope={document,Spicetify:{Player:{getProgress:()=>position,getDuration:()=>10000,isPlaying:()=>playing}},
    devicePixelRatio:2,matchMedia:()=>reduced,requestAnimationFrame(cb){tick=cb},
    getComputedStyle:()=>({getPropertyValue:()=>'#00ffdd'})};
vm.runInNewContext(fs.readFileSync("apps/lyrics-app/halo-tide.js","utf8"),scope);
function frame(){tick(now+=40)}
frame();
assert.equal(canvas.width,1600);
assert.equal(strokes[0][0],200);
assert.equal(strokes.length,1153);
const start=JSON.stringify(strokes);
playing=false;frame();frame();assert.equal(frames,1);
position=8500;frame();assert.equal(strokes[0][0],680);
position=2500;frame();assert.equal(JSON.stringify(strokes),start);
reduced.matches=true;frame();assert.equal(strokes.length,1);
document.hidden=true;position=9500;frame();assert.equal(strokes[0][0],200);
console.log('PASS: playback ribbon, pause, seek, reproducibility, reduced motion and inactive view');
