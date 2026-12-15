const demo={id:'demo',title:'Last Light',artist:'HALO',provider:'Demo',duration:32};
const colorsOf=s=>s.split(' ').map(x=>'#'+x);
const state=Object.assign({queue:[demo],index:0,liked:[],recent:[],lists:{},volume:.8,repeat:0,
  shuffle:false,colors:colorsOf(palettes['Halo Mint']),themes:{},motion:{...defaults},presets:{},lyrics:{},offsets:{}},
  JSON.parse(localStorage.getItem('player')||'{}'));
const current=()=>state.queue[state.index];
let view='Home',rows=[],local=[],page='Home',ticket=0,drag=false,playlist=null,hover;
engine.position=state.position||0;engine.duration=current().duration;
function save(){
  state.position=engine.clock();
  try{localStorage.setItem('player',JSON.stringify(state))}catch{notice('Storage full. Changes could not be saved.')}
}
function notice(t){$('notice').textContent=t;$('notice').hidden=!t}
$('notice').onclick=()=>notice('');
const click=(id,fn)=>$(id).onclick=fn;
function el(parent,tag,text='',cls=''){
  const e=document.createElement(tag);parent.append(e);e.textContent=text;e.className=cls;return e;
}
function button(parent,text,handler,on=false){
  const b=el(parent,'button',text,on?'on':'');b.type='button';b.onclick=handler;return b;
}
const stamp=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const contains=(list,s)=>list.some(x=>x.id===s.id);
const without=(list,s)=>list.filter(x=>x.id!==s.id);
function named(obj,what,fn){
  const name=prompt(what)?.trim().slice(0,55);
  if(name&&!(name in Object.prototype)&&(!Object.hasOwn(obj,name)||confirm('Replace '+name+'?'))){
    fn(name);save();
  }
}
function studioView(v){
  view=v;
  $('stage').hidden=v==='Home';$('browser').hidden=v!=='Home';
  $('verse').hidden=v!=='Lyrics';$('back').hidden=$('hide').hidden=v==='Home';
  for(const id of ['motion','lyrics'])$(id).classList.toggle('on',v.toLowerCase()===id);
  document.body.classList.remove('cinema');
  if(v==='Lyrics')getLyrics();
}
function navigate(p,list=null){
  ticket++;page=p;playlist=list;studioView('Home');$('filters').replaceChildren();
  $('query').value='';$('status').textContent='';$('drawer').hidden=true;
  draw(list!==null?state.lists[list]:({Home:[demo],Library:local,Liked:state.liked,Recent:state.recent,Queue:state.queue})[p]||[]);
  if(p==='Trending'&&!list)search('');
}
function nav(){
  $('pages').replaceChildren();$('lists').replaceChildren();
  for(const p of ['Home','Library','Liked','Recent','Queue','Trending'])button($('pages'),p,()=>navigate(p));
  for(const p of Object.keys(state.lists))button($('lists'),p,()=>navigate(p,p));
}
function newList(s){
  named(state.lists,'Playlist name',n=>{state.lists[n]=s?[s]:[];nav();navigate(n,n)});
}
function like(s){
  state.liked=contains(state.liked,s)?without(state.liked,s):[s,...state.liked];
  save();updateTransport();draw(page==='Liked'&&!playlist?state.liked:rows);
}
function menu(s,i){
  const box=$('menuBody');box.replaceChildren();el(box,'h3',s.title);
  function action(label,fn){button(box,label,()=>{$('menu').close();fn();save()})}
  action('Play next',()=>{state.queue.splice(state.index+1,0,s);prepareNext();refreshQueue()});
  action('Add to queue',()=>{state.queue.push(s);refreshQueue()});
  if(!playlist&&page==='Queue'&&i!==state.index)action('Remove from queue',()=>{
    state.queue.splice(i,1);if(i<state.index)state.index--;refreshQueue();
  });
  if(playlist)action('Remove from playlist',()=>draw(state.lists[playlist]=without(rows,s)));
  action('New playlist',()=>newList(s));
  for(const [n,list] of Object.entries(state.lists))if(!contains(list,s))action('Add to '+n,()=>list.push(s));
  $('menu').showModal();
}
function refreshQueue(){if(page==='Queue'&&!playlist)draw(state.queue)}
let priming=false;
const prepared=new Map();
async function prime(s){
  if(priming||!s||s.provider==='Catalog'||s.id===current().id)return;
  priming=true;try{
    await rpc('prime',s.id);
    prepared.set(s.id,Date.now());
    if(prepared.size>3)prepared.delete(prepared.keys().next().value);
    for(const badge of document.querySelectorAll('[data-code]'))
      if(badge.dataset.code===s.id)badge.textContent='⚡';
  }catch{}finally{priming=false}
}
function prepareNext(){prime(state.queue[state.index+1])}
function draw(items){
  rows=items;$('hero').hidden=page!=='Home'||!!playlist;$('heading').textContent=page;
  $('removeList').hidden=!playlist;$('playAll').disabled=!items.length;
  $('results').replaceChildren();
  items.forEach((s,i)=>{
    const line=el($('results'),'div','','trackRow');
    const b=button(line,'',()=>choose(items,i));b.className='song';
    b.onmouseenter=()=>{clearTimeout(hover);hover=setTimeout(()=>prime(s),600)};
    b.onmouseleave=()=>clearTimeout(hover);
    const art=el(b,'span','♫','cover');
    if(s.cover?.startsWith('https://')){
      art.textContent='';const img=el(art,'img');img.alt='♫';img.src=s.cover;
    }
    const copy=el(b,'span','','copy');el(copy,'b',s.title);el(copy,'small',s.artist+' · '+s.provider);
    const badge=el(line,'span',Date.now()-prepared.get(s.id)<120000?'⚡':'');
    badge.dataset.code=s.id;badge.title='Opening audio prepared recently';
    el(line,'small',s.duration?stamp(s.duration):'');
    button(line,contains(state.liked,s)?'♥':'♡',()=>like(s));
    button(line,'•••',()=>menu(s,i));
  });
}
async function search(q){
  const id=++ticket;playlist=null;page=q?'Results':'Trending';studioView('Home');
  const providers=!q?['Audius']:q.includes('://')?['YouTube']:['YouTube','SoundCloud','Audius','IN','US'];
  let filter='All',pending=providers.length,failed=0;
  const results=q&&!q.includes('://')?local.filter(s=>(s.artist+' '+s.title).toLowerCase().includes(q.toLowerCase())):[];
  function show(){
    $('filters').replaceChildren();
    for(const f of new Set(['All',...results.map(s=>s.provider)]))
      button($('filters'),f,()=>{filter=f;show()},filter===f);
    draw(results.filter(s=>filter==='All'||s.provider===filter));
    $('status').textContent=pending?'Searching…':!results.length?'No tracks found. Check your connection or try a different search.':
      failed?'Some sources are unavailable.':'';
  }
  show();
  await Promise.all(providers.map(async p=>{
    try{
      const hits=await rpc('search',p,q);
      if(id!==ticket)return;
      for(const s of hits)if(!contains(results,s))results.push(s);
      if(p==='YouTube')prime(hits[0]);
    }catch{failed++}
    finally{pending--;if(id===ticket)show()}
  }));
}
let selection=0;
async function choose(items,i){
  const token=++selection,s=items[i];let song=s;
  if(s.provider==='Catalog'){
    notice('Finding a playable recording…');
    const q=s.title+' '+s.artist;
    const options=await rpc('search','YouTube',q).catch(()=>[]);
    if(selection!==token)return;
    const norm=t=>t.toLowerCase().replace(/[^\p{L}\p{N}]/gu,'');
    song=options.find(x=>Math.abs(s.duration-x.duration)<6&&norm(x.title).includes(norm(s.title))&&
      norm(x.artist+x.title).includes(norm(s.artist.split(/,| & /)[0])));
    if(!song){notice('Choose a recording from these results.');$('query').value=q;return search(q)}
    song={...song,title:s.title,artist:s.artist,cover:s.cover};
  }
  engine.stop();state.queue=items.slice();state.index=i;state.queue[i]=song;
  state.recent=[song,...without(state.recent,song)].slice(0,100);
  engine.position=0;engine.meta=null;engine.duration=song.duration;refreshQueue();
  if(view==='Lyrics')getLyrics();save();engine.start();
}
function advance(step,ended=false){
  const n=state.queue.length;
  let i=state.index+step;
  if(ended&&state.repeat===2)i=state.index;
  else if(state.shuffle&&n>1)i=(state.index+1+Math.floor(Math.random()*(n-1)))%n;
  else if(ended&&i>=n&&!state.repeat){engine.position=0;save();return}
  choose(state.queue,(i+n)%n);
}
function updateTransport(){
  const s=current();
  $('track').textContent=s.title+' · '+s.artist;
  $('heart').textContent=contains(state.liked,s)?'♥':'♡';
  $('play').textContent=engine.loading?'…':engine.playing?'Ⅱ':'▶';
  $('repeat').textContent=state.repeat===2?'↻¹':'↻';
  $('repeat').classList.toggle('on',!!state.repeat);$('shuffle').classList.toggle('on',!!state.shuffle);
  $('volume').value=state.volume;volume.gain.value=state.muted?0:state.volume;
  $('mute').textContent=state.muted?'×':'◖))';
  $('seek').max=engine.duration;$('end').textContent=stamp(engine.duration);
}
$('find').onsubmit=e=>{e.preventDefault();search($('query').value.trim())};
click('home',()=>navigate('Home'));click('back',()=>studioView('Home'));
click('queue',()=>navigate('Queue'));click('newList',()=>newList());
click('removeList',()=>{if(confirm('Delete this playlist?')){delete state.lists[playlist];nav();navigate('Home');save()}});
click('import',async()=>{
  const added=await rpc('import');local=await rpc('library');navigate('Library');
  if(!added.length)notice('No playable files added.');
});
click('demo',()=>{studioView('Motion');choose([demo],0)});
click('playAll',()=>choose(rows,0));click('play',()=>{selection++;engine.playing?engine.stop():engine.start();save()});
click('heart',()=>like(current()));click('next',()=>advance(1));click('prev',()=>advance(-1));
for(const id of ['mute','shuffle','repeat'])click(id,()=>{
  if(id==='repeat')state.repeat=(state.repeat+1)%3;
  else if(id==='mute')state.muted=!state.muted;else state.shuffle=!state.shuffle;
  updateTransport();save();
});
$('volume').oninput=e=>{state.volume=+e.target.value;state.muted=false;updateTransport();save()};
$('seek').oninput=()=>drag=true;
$('seek').onchange=e=>{drag=false;engine.seek(+e.target.value);save()};
click('motion',()=>studioView('Motion'));click('lyrics',()=>studioView('Lyrics'));click('track',()=>$('lyrics').click());
click('full',()=>rpc('fullscreen'));click('hide',()=>document.body.classList.toggle('cinema'));
$('stage').ondblclick=e=>{if(e.target.tagName!=='BUTTON')$('hide').click()};
document.onkeydown=e=>{
  if(e.key==='Escape'){document.body.classList.remove('cinema');$('drawer').hidden=true}
  if(e.key==='F11'){e.preventDefault();$('full').click()}
  if(e.ctrlKey&&e.key==='o'){e.preventDefault();$('import').click()}
  if(e.target.matches('input,select')||$('menu').open)return;
  if(e.code==='Space'){e.preventDefault();$('play').click()}
};
window.onunhandledrejection=e=>notice('Action failed. Please try again.');
let lyricTicket=0,lines=[],active=-1;
const offset=()=>state.offsets[current().id]||0;
function parseLrc(raw){
  const out=[],shift=Number(raw.match(/\[offset:([+-]?\d+)\]/i)?.[1]||0)/1000;
  for(const line of raw.split(/\r?\n/)){
    const re=/\[(\d+):(\d+(?:\.\d+)?)\]/g;
    for(const tag of line.matchAll(re))out.push({time:+tag[1]*60+Number(tag[2])-shift,text:line.replace(re,'').trim()||'♪'});
  }
  return out.sort((a,b)=>a.time-b.time);
}
async function getLyrics(force=false){
  const s=current(),id=s.id,n=++lyricTicket;
  active=-1;lines=[];$('words').replaceChildren();$('lyricStatus').textContent='Loading…';
  let raw=force?'':state.lyrics[id]||await rpc('sidecar',id).catch(()=>'');
  if(!raw&&(force||!['Demo','Local'].includes(s.provider)))
    raw=await rpc('lyrics',s.title,s.artist,s.duration).catch(()=>'');
  if(n!==lyricTicket||current().id!==id)return;
  if(raw&&force)state.lyrics[id]=raw;
  lines=parseLrc(raw||state.lyrics[id]||'');
  for(const line of lines)button($('words'),line.text,()=>engine.seek(line.time-offset()));
  $('lyricStatus').textContent=lines.length?s.artist+' · '+s.title:'No synced lyrics found. Import a timed LRC file.';
}
function readFile(ext,fn){
  const input=$('file');input.accept=ext;input.value='';
  input.onchange=async()=>{const f=input.files[0];if(!f)return;
    if(f.size>524288)return notice('Choose a file under 512 KB.');
    fn(await f.text());save()};
  input.click();
}
click('loadLrc',()=>{const id=current().id;readFile('.lrc',raw=>{
  if(!parseLrc(raw).length)return notice('No timed lines in this file.');
  state.lyrics[id]=raw;getLyrics();
})});
click('lookup',()=>{if(current().provider!=='Local'||confirm('Send title, artist and duration to LRCLIB?'))getLyrics(true)});
for(const [id,d] of [['minus',-.1],['timing',0],['plus',.1]])click(id,()=>{
  state.offsets[current().id]=d?offset()+d:0;save();
});
setInterval(()=>{
  const t=engine.clock();
  if(!drag)$('seek').value=t;
  $('now').textContent=stamp(drag?+$('seek').value:t);
  if(view!=='Lyrics')return;
  $('timing').textContent=offset().toFixed(1)+' s';
  let i=lines.length-1;while(i>=0&&lines[i].time>t+offset())i--;
  if(active!==i){
    $('words').children[active]?.classList.remove('active');active=i;
    const b=$('words').children[i];
    if(b){b.classList.add('active');b.scrollIntoView({block:'center',behavior:state.motion.reduce?'auto':'smooth'})}
  }
},80);
setInterval(()=>{if(engine.playing)save()},3000);
nav();navigate('Home');updateTransport();
rpc('library').then(list=>{local=list;if(page==='Library'&&!playlist)draw(local)});
requestAnimationFrame(render);

const controls=$('controls'),roles=['button','main','sidebar','player','card','text','subtext'];
function apply(){
  const m=state.motion,css=document.documentElement.style;
  roles.forEach((role,i)=>css.setProperty('--'+role,state.colors[i]));
  css.setProperty('--contrast',rgb(state.colors[0]).reduce((v,x,i)=>v+x*[.3,.59,.11][i],0)>.55?'#090910':'white');
  css.setProperty('--glass',state.colors[1]+'50');
  css.setProperty('--size',m.size+'px');css.setProperty('--lyric',state.colors[0]);
  $('words').className=m.style.toLowerCase();document.body.classList.toggle('still',m.reduce);
  visualDelay.delayTime.value=Math.max(0,-m.sync/1000);
  audioDelay.delayTime.value=Math.max(0,m.sync/1000);
}
function drawer(title){
  $('drawer').hidden=false;$('drawerTitle').textContent=title;controls.replaceChildren();
}
function field(obj,key,label,spec){
  const row=el(controls,'label'),caption=el(row,'span',label);
  const select=Array.isArray(spec)&&typeof spec[0]==='string';
  const input=el(row,select?'select':'input');
  if(select)for(const v of spec)input.add(new Option(v,v));
  else if(Array.isArray(spec)){
    input.type='range';[input.min,input.max,input.step]=spec;
  }else input.type=spec;
  input.value=obj[key];input.checked=!!obj[key];
  function format(){if(input.type==='range')caption.textContent=label+'  '+input.value}
  format();
  input.oninput=()=>{
    obj[key]=input.type==='range'?+input.value:input.type==='checkbox'?input.checked:input.value;
    format();apply();save();
  };
}
function presets(obj,kind,read,write,refresh){
  el(controls,'h4',kind.toUpperCase());
  button(controls,'Save as…',()=>named(obj,'Name',n=>{obj[n]=read();refresh()}));
  for(const [n,v] of Object.entries(obj)){
    const row=el(controls,'div','','row');
    button(row,n,()=>{write(v);apply();save();refresh()});
    button(row,'Delete',()=>{if(confirm('Delete '+n+'?')){delete obj[n];save();refresh()}});
  }
}
function studio(){
  if(view==='Home')studioView('Motion');
  drawer('Studio');
  const m=state.motion;
  if(shaderError)el(controls,'p','WebGL 2 unavailable. Using Orbit.');
  field(m,'scene','Scene',scenes);
  field(m,'palette','Palette',['Scene','Theme','Custom']);
  field(m,'first','Custom A','color');field(m,'second','Custom B','color');
  for(const [key,label,min,max,step] of [
    ['gain','Music',0,1.8],['speed','Speed',.25,2],['zoom','Zoom',.6,1.45],
    ['glow','Glow',0,1.5],['edge','Edge',0,1.6],['detail','Detail',0,1],
    ['brightness','Brightness',.35,1.7],['sync','Sync (ms)',-400,250,10]
  ])field(m,key,label,[min,max,step||.05]);
  field(m,'reduce','Reduce motion','checkbox');
  el(controls,'h4','LYRICS');
  field(m,'behind','Animate behind lyrics','checkbox');
  field(m,'style','Transition',['Focus','Rise','Classic']);field(m,'size','Text size',[22,54,1]);
  button(controls,'Reset Studio',()=>{state.motion={...defaults};apply();save();studio()});
  presets(state.presets,'Presets',()=>({...m}),v=>state.motion={...v},studio);
}
function importThemes(text){
  let name,colors,count=0;
  function commit(){
    if(name&&!(name in Object.prototype)&&colors.filter(Boolean).length===roles.length){
      let n=name,k=2;while(Object.hasOwn(state.themes,n))n=name+' '+k++;
      state.colors=state.themes[n]=colors;state.colors=colors.slice();count++;
    }
  }
  for(const line of text.split(/\r?\n/)){
    const title=line.trim().match(/^\[([^\]]{1,55})\]$/);
    if(title){commit();name=title[1];colors=[];continue}
    const pair=line.match(/^\s*(\w+)\s*=\s*#?([\da-f]{6})\s*(?:;.*)?$/i);
    if(name&&pair&&roles.includes(pair[1]))colors[roles.indexOf(pair[1])]='#'+pair[2];
  }
  commit();if(!count)notice('No complete HALO palettes found.');apply();themes();
}
function themes(){
  drawer('Themes');
  for(const [name,s] of Object.entries(palettes)){
    const b=button(controls,'●  '+name,()=>{state.colors=colorsOf(s);apply();save();themes()});
    b.style.color='#'+s.split(' ')[0];b.style.background='#'+s.split(' ')[1];
  }
  el(controls,'h4','CUSTOM COLORS');
  roles.forEach((key,i)=>field(state.colors,i,key,'color'));
  button(controls,'Import .ini',()=>readFile('.ini',importThemes));
  button(controls,'Export .ini',()=>rpc('export','[HALO]\n'+roles.map((r,i)=>r+' = '+state.colors[i].slice(1)).join('\n')+'\n'));
  presets(state.themes,'Saved themes',()=>state.colors.slice(),v=>state.colors=v.slice(),themes);
}
click('studio',studio);click('themes',themes);click('close',()=>$('drawer').hidden=true);
apply();
