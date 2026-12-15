const scenes=['Eclipse','Daybreak','Silk','Fjord','Resonance','Orbit'];
const inks=['ff8035 994dff','ff6a43 803dfd','47cfff ff549d','35ffc1 7365ff','48eaff e745ff','a5ffcb 5be5ff'];
const defaults={scene:'Eclipse',palette:'Scene',first:'#ff8035',second:'#994dff',gain:1,speed:1,
  zoom:1,glow:1,edge:.8,detail:.75,brightness:1,sync:0,reduce:matchMedia('(prefers-reduced-motion: reduce)').matches,
  behind:true,style:'Focus',size:34};
const canvas=$('gpu'),orbit=$('fallback'),pen=orbit.getContext('2d');
let gl,program,shaderError;
function initGL(){
  try{
    gl=canvas.getContext('webgl2',{alpha:false,antialias:false});
    if(!gl)throw Error('WebGL 2 unavailable');
    program=gl.createProgram();
    function shader(type,source){
      const s=gl.createShader(type);
      gl.shaderSource(s,source);gl.compileShader(s);
      if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s));
      gl.attachShader(program,s);
    }
    shader(gl.VERTEX_SHADER,`#version 300 es
    layout(location=0) in vec2 vertex;
    void main(){gl_Position=vec4(vertex,0.,1.);}`);
    shader(gl.FRAGMENT_SHADER,fragmentSource);
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program));
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,3,-1,-1,3]),gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.vertexAttribPointer(0,2,gl.FLOAT,false,0,0);
    shaderError=null;
  }catch(e){shaderError=e.message;console.error(shaderError);gl=null}
}
canvas.onwebglcontextlost=e=>{e.preventDefault();gl=null};
canvas.onwebglcontextrestored=initGL;
initGL();
const rgb=hex=>hex.slice(1).match(/../g).map(x=>parseInt(x,16)/255);
let lastFrame=0,time=0,accent=0,average=0,beat=0,bands=Array(8).fill(0);
function render(now){
  requestAnimationFrame(render);
  const m=state.motion;
  const visible=view==='Motion'||view==='Lyrics'&&m.behind;
  document.body.classList.toggle('focus',visible);
  if(!visible||now-lastFrame<(m.reduce?65:16))return;
  time+=Math.min(.06,(now-lastFrame)/1000)*m.speed*(m.reduce?.12:1);
  lastFrame=now;
  analyser.getByteFrequencyData(freq);
  let from=3;
  bands=[85,160,320,640,1300,2600,5400,14000].map(hz=>{
    const end=Math.min(freq.length,Math.round(hz*analyser.fftSize/context.sampleRate));
    let sum=0;
    for(let i=from;i<end;i++)sum+=freq[i]*freq[i];
    const energy=Math.sqrt(sum/Math.max(1,end-from))/255;
    from=end;
    return Math.min(1,energy*energy*m.gain*(m.reduce?.35:1.4));
  });
  const bass=(bands[0]+bands[1])/2;
  average=.93*average+.07*bass;
  accent*=.86;
  if(now-beat>215&&bass>average*1.15+.05){accent=bass;beat=now}
  const scene=scenes.indexOf(m.scene);
  const [a,b]=m.palette==='Custom'?[m.first,m.second]:m.palette==='Theme'?
    [state.colors[0],state.colors[5]]:inks[scene].split(' ').map(x=>'#'+x);
  const useGL=gl&&scene!==5;
  canvas.hidden=!useGL;orbit.hidden=!!useGL;
  const target=useGL?canvas:orbit;
  const scale=Math.min(devicePixelRatio,Math.sqrt((500000+800000*m.detail)/(innerWidth*innerHeight)));
  const w=Math.round(innerWidth*scale),h=Math.round(innerHeight*scale);
  const center=.5-$('drawer').offsetWidth/innerWidth/2;
  if(target.width!==w||target.height!==h){target.width=w;target.height=h}
  if(useGL){
    gl.viewport(0,0,w,h);
    const set=(key,...v)=>gl.uniform4f(gl.getUniformLocation(program,'u.'+key),...v);
    set('space',w/h,time,scene,m.detail);
    set('sound',bass,(bands[3]+bands[4])/2,bands[6],accent);
    set('lo',...bands.slice(0,4));set('hi',...bands.slice(4));
    set('primary',...rgb(a),w);set('secondary',...rgb(b),h);
    set('viewport',center,.51,.89,0);set('controls',m.glow,m.edge,m.zoom,m.brightness);
    gl.drawArrays(gl.TRIANGLES,0,3);
  }else{
    pen.fillStyle='#050611';pen.fillRect(0,0,w,h);
    pen.save();pen.translate(w*center,h/2);pen.scale(h*m.zoom,h*m.zoom);
    pen.globalCompositeOperation='lighter';
    const grad=pen.createRadialGradient(0,0,0,0,0,.68);
    grad.addColorStop(0,a+'09');grad.addColorStop(.38,b+'32');grad.addColorStop(1,a+'00');
    pen.globalAlpha=Math.min(1,m.glow*m.brightness);pen.fillStyle=grad;pen.fillRect(-2,-2,4,4);
    pen.lineWidth=.0012;
    for(let j=0;j<20+m.detail*44;j++){
      pen.strokeStyle=j%2?a:b;pen.globalAlpha=Math.min(1,(.09+bands[j%8]*.18)*m.brightness);
      pen.beginPath();
      for(let k=0;k<=180;k++){
        const t=k*Math.PI/90,r=.22+.04*Math.sin(t*3+time+j*.09)+.05*accent+
          (.018+.08*bands[j%8])*Math.cos(t*5-time*2+j*.13)+.001*j;
        pen.lineTo(r*Math.cos(t),r*Math.sin(t));
      }
      pen.stroke();
    }
    pen.restore();
  }
}
