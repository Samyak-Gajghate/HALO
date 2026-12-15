const fragmentSource = `#version 300 es
precision highp float;
struct Settings {
 vec4 space; // aspect, time, scene, detail
 vec4 sound; // bass, mid, high, accent
 vec4 lo;
 vec4 hi;
 vec4 primary;
 vec4 secondary;
 vec4 viewport;
 vec4 controls; // glow, edge, scale, brightness
};
float hash(vec2 p){
 vec3 q=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
 q+=dot(q,q.yzx+33.33);
 return fract((q.x+q.y)*q.z);
}
float hashNoise(vec2 p){
 vec2 i=floor(p),f=fract(p);
 f=f*f*(3.-2.*f);
 return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);
}
vec2 turn(vec2 p,float a){return vec2(cos(a)*p.x-sin(a)*p.y,sin(a)*p.x+cos(a)*p.y);}
float fb(vec2 p){
 float z=0.,w=.52;
 for(int j=0;j<5;j++){z+=w*hashNoise(p);p=turn(p,0.71)*2.07+7.9;w*=.5;}
 return z;
}
float sq(float x){return x*x;}
float dust(vec2 p,float t,float detail){
 float s=0.;
 for(int i=0;i<3;i++){
  vec2 q=p*(18.+float(i)*25.)+vec2(.11*t,.05*t)*(1.+float(i));
  vec2 k=floor(q);
  float seed=hash(k+4.);
  vec2 d=fract(q)-.16-.68*vec2(hash(k),hash(k-2.));
  float v=dot(d,d);
  float a=smoothstep(.92-detail*.16,1.,seed);
  s+=a*(.62+.38*sin(t*(.6+seed*2.)+198.*seed))*(.001/(.001+v)+.45*exp(-v*50.));
 }
 return s;
}
float band(float x,Settings u){
 float j=clamp(x,0.,.9999)*7.;
 int i=int(j);
 float a=i<4 ? u.lo[i]:u.hi[i-4];
 int k=i+1;
 float b=k<4 ? u.lo[k]:u.hi[k-4];
 return mix(a,b,fract(j));
}
uniform Settings u;
out vec4 fragColor;
void main(){
 vec4 position=gl_FragCoord;
 vec2 uv=position.xy/u.primary.ww;
 uv.y=position.y/u.secondary.w;
 vec2 p=(uv-u.viewport.xy)*vec2(u.space.x,1.)/(u.controls.z*u.viewport.z);
 float t=u.space.y,detail=u.space.w;
 float B=u.sound.x,M=u.sound.y,H=u.sound.z,K=u.sound.w;
 float glow=u.controls.x;
 vec3 a=u.primary.rgb,b=u.secondary.rgb,w=vec3(1,.98,.95);
 vec3 col=vec3(.009,.011,.026);
 float r=length(p),theta=atan(p.y,p.x);
 int mode=int(u.space.z);
 if(mode==0){
  // Corona with an orbiting filament field, dark core and diffracted light.
  float R=.224+.017*B+.011*K;
  float x=r-R;
  vec2 n=p/max(r,.0001);
  float fil=fb(turn(n, -.23*t+1.4*x)*4.+vec2(.4*t,3.*x));
  float jets=fb(turn(n,.07*t+2.6*x)*vec2(21.,23.)+x*11.);
  float warp=fil*.044+jets*.018-.03;
  float q=x-warp*(.6+M);
  vec3 fire=mix(a,b,.5+.5*sin(theta*2.+t*.29+fil*4.));
  float corona=exp(-abs(q)*(14.-3.*B))*(.2+1.5*jets*fil);
  float halo=exp(-abs(x)*64.);
  float cloud=fb(p*3.+vec2(0,t*.04));
  col+=b*.23*cloud*cloud+a*.19*cloud+fire*corona*(.8+glow);
  col+=dust(p,t,detail)*(.65+H)*mix(a,w,.68);
  for(int j=0;j<5;j++){
    float v=abs(x-warp*(float(j)*.45+.1)-.003*sin(theta*(9.+float(j))+t+float(j)));
    col+=fire*(.16+.25*H)*exp(-v*620.)*(.4+jets);
  }
  col+=halo*(.38+glow*.5)*fire+w*exp(-abs(x)*520.)*(.65+B*.47);
  vec2 point=p-R*vec2(cos(.46*t),sin(.46*t));
  col+=mix(a,w,.6)*(.002/(.001+dot(point,point))+.8*exp(-abs(point.y)*560.-abs(point.x)*12.))*(.56+K);
  col=mix(.008+.065*fire*exp(22.*x),col,smoothstep(-.003,.0005,x));
 }else if(mode==1){
  // Dusk over a parallax archipelago with refracted reflections.
  float horizon=-.109,water=max(0.,horizon-p.y);
  vec2 q=vec2(p.x,abs(p.y-horizon)+horizon);
  float ripple=hashNoise(vec2(p.x*49.,p.y*560.+t*2.));
  q.x+=(ripple-.5)*water*.31;
  q.y+=water*.075*(hashNoise(vec2(q.x*30.,p.y*306.-t*1.4))-.5);
  vec2 sun=q-vec2(0.,.087);
  float d=length(sun);
  float R=.126+.012*B;
  col=mix(a*.86,b*.30,smoothstep(-.12,.30,q.y))*exp(-max(0.,q.y)*2.)+.017;
  col+=b*.38*fb(q*vec2(3.,17.)+t*.058);
  col+=dust(q,t,detail)*smoothstep(.04,.36,q.y)*(.5+H);
  col+=a*exp(-6.*d)*(.65+glow);
  float stripe=smoothstep(.05,.12,fract(q.y*53.-t*.11))+.75*smoothstep(.01,.11,q.y);
  col=mix(col,mix(a,w,.52+.45*smoothstep(-.05,.13,q.y)),(1.-smoothstep(R,R+.0015,d))*min(1.,stripe));
  for(int i=0;i<4;i++){
    float z=float(i);
    float h=fb(vec2(q.x*(3.+z)+.03*t*(1.+z),10.+z*7.));
    float ridge=horizon+.014+(h-.34)*(.15+.045*M)+abs(q.x)*(.32-.055*z)-.027*z;
    vec3 rock=mix(b*.35,a*.55,.5+.5*h)*(.9-.27*z)+.018;
    col=mix(col,rock,1.-smoothstep(ridge,ridge+.002,q.y));
  }
  if(water>0.){
    col*=vec3(.59,.64,.76);
    col+=a*(.24+H)*pow(ripple,6.)*exp(-4.*abs(q.x));
    col+=a*exp(-water*240.)*(.5+.45*K);
  }
 }else if(mode==2){
  // Woven light: gossamer sheets intersect at moving pressure nodes.
  col+=mix(a,b,.5+.5*p.x)*.11*exp(-2.*r);
  col+=dust(p,t,detail)*.32*(.3+H);
  float freq=band(.5+.5*sin(p.x*2.65),u);
  for(int i=0;i<3;i++){
    float z=float(i);
    float x=p.x*(4.3+z*.65)+.6*sin(t*.4+z);
    float center=(.084+B*.044)*sin(x+t*.61+z*2.)+.072*cos(1.6*x-t*.45+z);
    float width=(.041+.09*M+.046*freq)*(.65+.46*cos(x*.92+t*.7+z));
    float y=(p.y-center)/max(width,.003);
    float edge=abs(abs(y)-1.);
    float s=asin(clamp(y,-1.,1.))*(12.+detail*14.)+.42*x+t*(1.+.1*z);
    float strand=pow(.5+.5*cos(s),6.);
    vec3 silk=mix(a,b,.5+.5*cos(x*.5+z*2.-t*.4));
    col+=silk*(.05+.15*glow)*exp(-abs(p.y-center)*8.);
    col+=silk*(.16+strand*(.5+.55*H))*(1.-smoothstep(.95,1.03,abs(y)))*(.57+.42*sin(s*.14+z));
    col+=mix(silk,w,.23)*(.55+K*.5)*exp(-edge*29.);
  }
 }else if(mode==3){
  // Northern lights. Deep star field, curtains and a mirrored fjord.
  float floorY=-.23;
  float ripple=hashNoise(vec2(p.x*32.,p.y*410.+t*1.7));
  float refl=max(0.,floorY-p.y);
  vec2 q=vec2(p.x+refl*.17*(ripple-.5),abs(p.y-floorY)+floorY+refl*.12*(ripple-.5));
  col+=mix(b,a,.42)*.12*exp(-abs(q.y+.2)*4.);
  col+=dust(q,t,detail)*(.62+.85*H);
  for(int i=0;i<3;i++){
    float z=float(i),x=q.x+.075*q.y*sin(t*.27+z);
    float phase=4.2*x+.5*t+z*2.15;
    float root=-.018+.075*z+.09*cos(phase)+.043*sin(phase*2.2-t*.3)+.015*B;
    float curtain=q.y-root;
    float v=hashNoise(vec2(x*13.+t*.4,z+t*.12))*.7+.26*hashNoise(vec2(x*113.+t,z));
    float height=.1+.24*v+.12*M;
    float ray=smoothstep(-.04,.01,curtain)*exp(-max(0.,curtain)*3./height);
    vec3 color=mix(a,b,smoothstep(-.08,.19,curtain+.07*z));
    col+=color*v*ray*(.69+glow*.54+H*.3);
    col+=a*exp(-abs(curtain)*77.)*v*(.32+.28*K);
  }
  float ridge=floorY+.19*abs(q.x)+.12*(fb(q*vec2(8.,1.))-.36);
  col=mix(vec3(.01,.013,.036),col,smoothstep(ridge,ridge+.003,q.y));
  if(refl>0.)col=col*(.46+.17*ripple)+b*.09*ripple;
 }else{
  // Radial spectrum, orbiting lights and expanding impact rings.
  float angle=theta/6.2831853+.5;
  float idx=floor(angle*144.);
  float st=abs(fract(angle*144.)-.5);
  float power=band(abs(idx/72.-1.),u);
  float R=.162+.019*B;
  float wave=.028+.012*sin(17.*theta+t)+power*(.047+.067*hashNoise(vec2(idx,t*2.)));
  vec3 ink=mix(a,b,.5+.5*cos(theta*2.+t*.6));
  float bar=(1.-smoothstep(.23,.41,st))*smoothstep(R,R+.003,r)*(1.-smoothstep(R+wave,R+wave+.003,r));
  col+=ink*bar*(.62+power*.79);
  col+=ink*(.35+glow*.4)*exp(-abs(r-R)*15.);
  col+=mix(ink,w,.5)*exp(-abs(r-R)*440.);
  col+=ink*exp(-abs(r-R-.28*(1.-min(1.,K)))*130.)*K;
  col+=dust(p,t,detail)*(.36+H);
  for(int i=0;i<3;i++){
    vec2 s=turn(p,t*(.37+float(i)*.13)+float(i)*2.);
    s.y*=1.6+.5*float(i);
    float d=abs(length(s)-(.102+.008*M));
    col+=ink*.45*exp(-d*230.);
    s.x-=.10;
    col+=w*.000038/(.00004+dot(s,s));
  }
 }
 vec2 side=min(uv,1.-uv);
 vec2 fade=exp(-side*(26.-8.*B));
 col+=u.controls.y*(fade.x*mix(a,b,uv.y)*(.2+B)+fade.y*mix(b,a,uv.x)*(.16+H+.42*K));
 col*=1.-.33*smoothstep(.31,.75,length(uv-.5));
 col=1.-exp(-max(col,vec3(0.))*u.controls.w*1.34);
 col+=(hash(position.xy)-.5)*.013;
 fragColor=vec4(col,1.);
}
`;
