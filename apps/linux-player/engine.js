// Schedule exact sample boundaries against the Web Audio clock. A late request
// freezes the playhead at the last scheduled sample instead of drifting ahead.
const $=id=>document.getElementById(id);
const waiters=new Map();
let serial=0,port;
const connected=new Promise(resolve=>new QWebChannel(qt.webChannelTransport,c=>{
  port=c.objects.halo;
  port.reply.connect((id,raw,ok)=>{
    const done=waiters.get(id);
    if(!done)return;
    waiters.delete(id);
    const result=JSON.parse(raw);
    if(ok)done.resolve(result);else done.reject(new Error(result));
  });
  resolve();
}));
async function rpc(op,...args){
  await connected;
  return new Promise((resolve,reject)=>{
    const id=++serial;
    waiters.set(id,{resolve,reject});
    port.send(id,op,JSON.stringify(args));
  });
}
const context=new AudioContext(), analyser=context.createAnalyser(), volume=context.createGain();
analyser.fftSize=4096;
analyser.smoothingTimeConstant=.72;
const visualDelay=context.createDelay(1), audioDelay=context.createDelay(1);
const silent=context.createGain();
silent.gain.value=0;
visualDelay.connect(analyser).connect(silent).connect(context.destination);
audioDelay.connect(volume).connect(context.destination);
const freq=new Uint8Array(analyser.frequencyBinCount);
const engine={
  generation:0,playing:false,loading:false,nodes:[],position:0,duration:0,meta:null,
  clock(){
    return this.playing && this.nodes.length ?
      Math.min(this.limit,Math.max(this.position,context.currentTime-this.origin)):this.position;
  },
  stop(){
    this.position=this.clock();
    ++this.generation;
    this.playing=false;this.loading=false;
    for(const n of this.nodes){n.onended=null;n.stop();n.disconnect()}
    this.nodes=[];
    updateTransport();
  },
  seek(t){
    const resume=this.playing;
    this.stop();
    this.position=Math.max(0,Math.min(this.duration,t));
    if(resume)this.start();
    updateTransport();
  },
  async start(retry=false){
    const id=current().id, gen=++this.generation;
    this.playing=true;this.loading=true;
    updateTransport();notice('');
    try{
      await context.resume();
      if(gen!==this.generation)return;
      const meta=this.meta||await rpc('open',id,retry);
      if(gen!==this.generation)return;
      this.meta=meta;
      const edges=[0];
      for(const f of meta.frames)edges.push(edges[edges.length-1]+f);
      this.duration=edges[edges.length-1]/meta.rate;
      current().duration=this.duration;
      if(this.position>=this.duration-.001)this.position=0;
      const start=edges.findIndex(t=>t>this.position*meta.rate)-1;
      if(view==='Lyrics')getLyrics();
      for(let i=start;i<meta.frames.length;i++){
        if(gen!==this.generation)return;
        const raw=await rpc('audio',id,i);
        if(gen!==this.generation)return;
        const binary=atob(raw),bytes=new Uint8Array(binary.length);
        for(let j=0;j<bytes.length;j++)bytes[j]=binary.charCodeAt(j);
        const samples=new Int16Array(bytes.buffer);
        const buf=context.createBuffer(2,meta.frames[i],meta.rate);
        for(let c=0;c<2;c++){
          const channel=buf.getChannelData(c);
          for(let j=0;j<channel.length;j++)channel[j]=samples[j*2+c]/32768;
        }
        while(this.nodes.length>=2 && gen===this.generation)
          await new Promise(resolve=>setTimeout(resolve,120));
        if(gen!==this.generation)return;
        const node=context.createBufferSource();
        node.buffer=buf;
        node.connect(visualDelay);node.connect(audioDelay);
        const segment=edges[i]/meta.rate;
        const offset=i===start?Math.max(0,this.position-segment):0;
        const when=Math.max(context.currentTime+.025,this.nodes.length?this.origin+segment:0);
        this.origin=when-segment-offset;
        this.limit=edges[i+1]/meta.rate;
        this.nodes.push(node);
        node.onended=()=>{
          if(gen!==this.generation)return;
          node.disconnect();
          this.nodes=this.nodes.filter(n=>n!==node);
          if(!this.nodes.length){
            this.position=this.limit;
            if(i===meta.frames.length-1){this.stop();advance(1,true)}
            else{this.loading=true;updateTransport()}
          }
        };
        node.start(when,offset);
        this.loading=false;updateTransport();
        if(i===start){save();prepareNext()}
      }
    }catch(err){
      if(gen!==this.generation)return;
      this.stop();this.meta=null;
      if(!retry && !['Local','Demo'].includes(current().provider)){
        notice('Reconnecting…');
        setTimeout(()=>{if(this.generation===gen+1)this.start(true)},550);
      }else notice('Could not play this recording. Press Play to retry or choose another result.');
    }
  }
};
