"use strict";
const $=s=>document.querySelector(s), TAU=Math.PI*2, clamp=(x,a,b)=>x<a?a:x>b?b:x, mix=(a,b,t)=>a+(b-a)*t;
const smooth=(a,b,x)=>{x=clamp((x-a)/(b-a),0,1);return x*x*(3-2*x)};
const cv=$("#c"), gl=cv.getContext("webgl2",{alpha:false,antialias:false,depth:false,stencil:false,powerPreference:"high-performance"});
const fail=m=>{const f=$("#fail");f.textContent=m;f.style.display="grid"};
if(!gl){fail("This browser has WebGL turned off, so the star web can't be drawn here.");throw 0}
const touch=matchMedia("(pointer:coarse)").matches, still=matchMedia("(prefers-reduced-motion:reduce)").matches;
let seed=9;const rnd=()=>{seed=seed+0x6D2B79F5|0;let t=Math.imul(seed^seed>>>15,1|seed);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
const gauss=()=>Math.sqrt(-2*Math.log(1-rnd()))*Math.cos(TAU*rnd());

const sin=Math.sin,cos=Math.cos;

/* ───────── GL helpers ───────── */
const HF=gl.getExtension("EXT_color_buffer_float")||gl.getExtension("EXT_color_buffer_half_float");gl.getExtension("OES_texture_float_linear");
function prog(vs,fs){
  const p=gl.createProgram();
  for(const [t,s] of [[gl.VERTEX_SHADER,vs],[gl.FRAGMENT_SHADER,fs]]){
    const h=gl.createShader(t);gl.shaderSource(h,"#version 300 es\nprecision highp float;precision highp int;\n"+s);gl.compileShader(h);
    if(!gl.getShaderParameter(h,gl.COMPILE_STATUS)&&!gl.isContextLost())throw Error(gl.getShaderInfoLog(h)+s.slice(0,200));gl.attachShader(p,h)}
  gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS)&&!gl.isContextLost())throw Error(gl.getProgramInfoLog(p));
  const u={};for(let i=0,n=gl.getProgramParameter(p,gl.ACTIVE_UNIFORMS);i<n;i++){const a=gl.getActiveUniform(p,i),k=a.name.replace("[0]","");u[k]=gl.getUniformLocation(p,a.name)}
  return {p,u};
}
const buf=(data,use=gl.STATIC_DRAW)=>{const b=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferData(gl.ARRAY_BUFFER,data,use);return b};
function vao(attrs,index){ // [loc, buffer, size, stride, offset, divisor] in floats
  const v=gl.createVertexArray();gl.bindVertexArray(v);
  for(const [l,b,n,st,o,d] of attrs){gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.enableVertexAttribArray(l);gl.vertexAttribPointer(l,n,gl.FLOAT,false,st*4,o*4);if(d)gl.vertexAttribDivisor(l,d)}
  if(index){const e=gl.createBuffer();gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,e);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,index,gl.STATIC_DRAW)}
  gl.bindVertexArray(null);return v;
}
const update=(b,a)=>{gl.bindBuffer(gl.ARRAY_BUFFER,b);gl.bufferSubData(gl.ARRAY_BUFFER,0,a)};

const COMMON=`
uniform mat4 uV,uP;uniform float uT,uFocus,uAp,uPx,uDist,uIntro,uDpr;uniform vec4 uShock[4];
float coc(float d){return min(uAp*uPx*abs(1./d-1./uFocus),46.*uDpr);}
float fog(float d){return mix(1.,.20,smoothstep(uDist-.7,uDist+1.7,d))*smoothstep(.05,.22,d);}
float shock(vec3 p){float s=0.;for(int i=0;i<4;i++){float a=uShock[i].w;if(a>=0.){float d=distance(p,uShock[i].xyz)-a*.72;s+=exp(-d*d/(d>0.?.0012:.012))*exp(-a*1.05);}}return s;}
float birth(vec3 p){float d=length(p-vec3(0.,0.,0.));return smoothstep(0.,.25,uIntro*2.6-d);}
float spark0(vec3 p){float d=length(p-vec3(0.,0.,0.))-uIntro*2.6+.12;return uIntro<1.?exp(-d*d*90.)*(1.-uIntro):0.;}
const vec3 SAPH=vec3(.018,.165,.42),ICE=vec3(.10,.60,1.),CYAN=vec3(.30,.76,1.),MIST=vec3(.62,.88,1.),WHITE=vec3(.93,.985,1.);
`;
const BEZ=`
layout(location=0)in vec3 aA;layout(location=1)in vec3 aB;layout(location=2)in vec3 aC;layout(location=3)in vec3 aD;layout(location=4)in vec4 aI;
vec3 bez(float t){float s=1.-t;return s*s*s*aA+3.*s*s*t*aC+3.*s*t*t*aD+t*t*t*aB;}
`;
const pNeuron=prog(COMMON+`
layout(location=0)in vec2 aQ;layout(location=1)in vec3 aPos;layout(location=2)in vec4 aA;layout(location=3)in float aL;layout(location=4)in float aF;
out vec2 vD;out vec4 vI;out vec3 vC;out float vS;
void main(){
  vec3 p=aPos+.0022*vec3(sin(uT*.61+aA.z*40.),sin(uT*.53+aA.z*71.),sin(uT*.47+aA.z*23.));
  vec4 v=uV*vec4(p,1.);float d=-v.z;
  float age=uT-aF,fire=age>0.?exp(-age*1.5)*(1.-exp(-age*30.)):0.;
  float sh=shock(p)+spark0(p)*2.;
  float s=aA.x*(1.+.9*fire+.35*max(0.,aL-1.))*uPx/max(d,.02);
  float cap=(aL>2.4?30.:17.)*uDpr;s=s>cap*.5?cap*(1.-.5*exp(1.-s/(cap*.5))):s;if(aL>2.)s=max(s,8.5*uDpr*(aL-2.)/.6);float mn=.60*uDpr,dimmer=min(1.,s*s/(mn*mn));s=max(s,mn);
  float c=coc(d),R=s*6.5+c*1.25+1.5;
  float tw=.86+.14*sin(uT*(.7+aA.z*1.7)+aA.z*90.);
  vI=vec4(s,c,R,(dimmer*.75+.25)*tw*fog(d)*birth(p)*aL*(.16+.34*aA.z*aA.z*aA.z+.95*aA.y+.55*aA.w)*(1.+7.*fire+2.6*sh)+max(0.,aL-2.)*1.1);
  vC=mix(mix(ICE,CYAN,aA.z),MIST,clamp(aA.y*.5+aA.w*.5+fire,0.,1.));
  vS=aA.z;vD=aQ*R;
  gl_Position=uP*v;if(d<.03||vI.w<.002){gl_Position=vec4(2.,2.,2.,1.);return;}
  gl_Position.xy+=aQ*R*2.*gl_Position.w/vec2(uPx*2./uP[1][1]*uP[1][1]/uP[0][0],uPx*2./uP[1][1]);
}`,COMMON+`
in vec2 vD;in vec4 vI;in vec3 vC;in float vS;out vec4 o;
float h(float n){return fract(sin(n*91.7+vS*311.)*4375.5);}
float n1(float x){float i=floor(x),f=fract(x);f=f*f*(3.-2.*f);return mix(h(i),h(mod(i+1.,24.)),f);}
void main(){
  float s=vI.x,c=vI.y,R=vI.z,d=length(vD),x=d/s;if(d>R)discard;
  float nuc=exp(-x*x*1.7),halo=.20*exp(-x*.95)+.030*exp(-x*.42);
  vec3 col=mix(vC,WHITE,smoothstep(.12,.6,vI.w))*nuc*3.+vC*halo*2.4;
  float big=smoothstep(7.,22.,s/uDpr);
  if(big>0.){ // close up: a glass cell with a nucleus and dendrites
    float a=(atan(vD.y,vD.x)/6.28318+.5)*24.;
    float ray=pow(n1(a),5.)*exp(-x*.75)*smoothstep(.9,1.8,x);
    float in1=smoothstep(2.25,2.12,x),rim=pow(clamp(x/2.2,0.,1.),7.)*in1;
    vec2 l=vD/s-vec2(-.85,.95);
    float sw=n1(a*.5+x*5.+uT*.12)*n1(a+3.-x*7.);vec3 cell=WHITE*exp(-x*x*6.)*1.9+vC*(.24*exp(-x*1.7)+rim*.62+ray*.85+in1*(.03+.16*sw*x))+WHITE*exp(-dot(l,l)*16.)*.40;
    col=mix(col,cell+vC*.05*exp(-x*.5),big);
  }
  float rr=s*1.1+c,b=smoothstep(.35,1.9,c/s);
  float disc=smoothstep(rr,rr*.86-1.,d)*(.55+.65*smoothstep(.45*rr,rr*.95,d));
  vec3 bok=mix(SAPH*2.2,vC,.55)*disc*min(2.0*s*s/(rr*rr),1.)*1.9;
  col=mix(col,bok+vC*nuc*.10,b);
  o=vec4(col*min(vI.w,mix(9.,1.35,big))*smoothstep(R,R*.6,d),1.);
}`);
const pFiber=prog(COMMON+BEZ+`
layout(location=5)in vec2 aQ;layout(location=6)in float aL;layout(location=7)in vec4 aW;
uniform vec2 uRes;uniform float uGain;out vec3 vC;out float vE;out float vW;
void main(){
  float t=aQ.x;vec3 p=bez(t),q=bez(t+.02);
  vec4 v=uV*vec4(p,1.),w=uV*vec4(q,1.);float d=-v.z;
  vec4 a=uP*v,b=uP*w;
  float x=aW.w>0.?(uT-aW.x)/aW.y:-1.,u=aW.z>0.?t:1.-t,wave=0.,lead=0.;
  if(x>0.&&x<5.){float e=u-x;lead=exp(-e*e*160.)*step(x,1.15);wave=aW.w*(lead*5.+(e<0.?exp(e*2.6)*exp(-max(x-1.,0.)*1.6)*1.1:0.));}
  float c=coc(d)*.8,k=clamp(aL-1.,0.,1.6);
  float wd=(.00105+.0009*k+.0016*lead*aW.w)*uPx/max(d,.03),mn=.55*uDpr;
  float half_=max(wd,mn)+c;
  float ends=pow(abs(2.*t-1.),3.),flow=.8+.2*sin(t*9.-uT*(.5+aI.y)+aI.y*60.);
  float I=aI.x*uGain*(.42+.95*ends)*flow*aL*(1.+2.2*shock(p)+3.*spark0(p))+wave*.34;
  I*=max(wd,.32*uDpr)/half_*fog(d)*birth(p)*smoothstep(.06,.3,d);
  vC=(mix(mix(SAPH*1.35,ICE,clamp(.18+.5*ends*aI.z+.38*k,0.,1.)),MIST,clamp(wave*.3,0.,.9)))*I;
  vE=aQ.y;vW=half_;
  gl_Position=a;if(d<.04||-w.z<.04||I<.0006){gl_Position=vec4(2.,2.,2.,1.);return;}
  vec2 g=(b.xy/b.w-a.xy/a.w)*uRes;float l=length(g);g=l>1e-5?g/l:vec2(1.,0.);
  gl_Position.xy+=vec2(-g.y,g.x)*aQ.y*(half_*1.7)/uRes*2.*a.w;
}`,`in vec3 vC;in float vE;in float vW;out vec4 o;void main(){float e=vE*1.7;o=vec4(vC*exp(-e*e*1.6),1.);}`);
const pSpark=prog(COMMON+BEZ+`
layout(location=5)in vec2 aQ;uniform vec2 uRes;out vec3 vC;out vec2 vE;
void main(){
  float n=fract(uT*aI.y+aI.x*37.)*1.5-.05,L=.11/max(aI.w,.25),t=clamp(n-(1.-aQ.x)*L,0.,1.);
  vec3 p=bez(t);vec4 v=uV*vec4(p,1.),w=uV*vec4(bez(t+.015),1.);float d=-v.z,c=coc(d);
  float on=smoothstep(0.,.06,n)*smoothstep(1.+L,1.,n);
  float s=.0010*uPx/max(d,.03),mn=.50*uDpr,q=min(1.,s/mn);s=min(max(s,mn),1.5*uDpr);
  float h=aQ.x*aQ.x;vC=mix(ICE,MIST*1.5,pow(aQ.x,9.))*h*on*q*fog(d)*birth(p)*aI.z*1.75*s/(s+c*1.3);
  vE=aQ;vec4 a=uP*v,b=uP*w;gl_Position=a;
  if(on<=0.||d<.06||-w.z<.06||vC.b<.003&&aQ.x>.9){gl_Position=vec4(2.,2.,2.,1.);return;}
  vec2 g=(b.xy/b.w-a.xy/a.w)*uRes;float l=length(g);g=l>1e-5?g/l:vec2(1.,0.);
  gl_Position.xy+=vec2(-g.y,g.x)*aQ.y*(s*(.3+.7*aQ.x)*sqrt(clamp((1.-aQ.x)*9.,0.,1.)+.12)+c)*1.9/uRes*2.*a.w;
}`,`in vec3 vC;in vec2 vE;out vec4 o;void main(){float e=vE.y*1.8;o=vec4(vC*exp(-e*e)*smoothstep(1.,.86,vE.x),1.);}`);
const pMist=prog(COMMON+`
layout(location=0)in vec4 aPos;layout(location=1)in vec2 aK;uniform float uMist;out vec3 vC;out float vS;
void main(){vec3 p=aPos.xyz+.02*vec3(sin(uT*.07+aK.x*40.),sin(uT*.06+aK.x*70.),cos(uT*.05+aK.x*20.));vec4 v=uV*vec4(p,1.);float d=-v.z;
  float s=min(aPos.w*uPx/max(d,.05)*2.,500.);
  vC=mix(SAPH,ICE*.62,aK.x*aK.x*.55)*aK.y*uMist*fog(d)*birth(p)*smoothstep(.12,.9,d)*(1.+3.*shock(p)+4.*spark0(p));vS=aK.x;
  gl_PointSize=s;gl_Position=uP*v;if(d<.12)gl_Position=vec4(2.,2.,2.,1.);}`,
`in vec3 vC;in float vS;out vec4 o;
float h(vec2 p){p=fract(p*vec2(123.34,456.21)+vS);p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);}
void main(){vec2 q=gl_PointCoord*2.-1.;float d=dot(q,q);if(d>1.)discard;
  float w=n(q*1.6+vS*9.)*.6+n(q*3.7+vS*31.)*.4;o=vec4(vC*exp(-d*3.2)*(1.-d)*smoothstep(.18,.80,w),1.);}`);
const pDust=prog(COMMON+`
layout(location=0)in vec4 aPos;uniform float uMist;out vec3 vC;out float vB;
void main(){float r=fract(aPos.x*917.3+aPos.y*571.7+aPos.z*311.1);
  vec3 p=aPos.xyz+.006*vec3(sin(uT*.21+r*60.),sin(uT*.17+r*90.),cos(uT*.19+r*30.));vec4 v=uV*vec4(p,1.);float d=-v.z,c=coc(d);
  float tw=.6+.4*sin(uT*(.5+r*2.)+r*80.),s=(.0009+.0011*r*r)*uPx/max(d,.05),mn=.55*uDpr,q=min(1.,s*s/(mn*mn));s=max(s,mn);
  float sh=shock(p)+spark0(p)*3.;
  vC=mix(ICE,MIST,r*r)*aPos.w*tw*(.35+q*.65)*fog(d)*birth(p)*uMist*(.62+(r>.985?2.6:0.)+5.*sh)*s*s/((s+c)*(s+c));
  vB=min(1.,c/s*.5);gl_PointSize=(s+c)*2.6;gl_Position=uP*v;if(d<.08||vC.b<.004)gl_Position=vec4(2.,2.,2.,1.);}`,
`in vec3 vC;in float vB;out vec4 o;void main(){float d=length(gl_PointCoord-.5)*2.;o=vec4(vC*mix(exp(-d*d*4.),smoothstep(1.,.75,d)*.7,vB),1.);}`);
const pMote=prog(COMMON+`
layout(location=0)in vec4 aPos;uniform vec3 uTgt;out vec3 vC;out float vB;
void main(){vec3 dr=vec3(sin(uT*.05+aPos.w*30.),uT*.012*(aPos.w-.3)*3.,cos(uT*.043+aPos.w*50.))*.12;
  vec3 p=mod(aPos.xyz+dr-uTgt+1.8,3.6)-1.8+uTgt;vec4 v=uV*vec4(p,1.);float d=-v.z,c=coc(d);
  float s=max(.0016*uPx/max(d,.05),.55*uDpr);float edge=smoothstep(1.8,1.2,length(p-uTgt));
  vC=mix(ICE,CYAN,aPos.w)*.26*edge*smoothstep(.08,.35,d)*uIntro*(.5+.5*sin(uT*.6+aPos.w*70.))*s*s/((s+c)*(s+c))*(1.+c*.05);
  vB=min(1.,c/s*.4);gl_PointSize=(s+c)*2.4;gl_Position=uP*v;if(d<.06)gl_Position=vec4(2.,2.,2.,1.);}`,
`in vec3 vC;in float vB;out vec4 o;void main(){float d=length(gl_PointCoord-.5)*2.;o=vec4(vC*mix(exp(-d*d*4.),smoothstep(1.,.8,d)*(.5+.5*d),vB),1.);}`);
const FS=`out vec2 vU;void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);vU=p;gl_Position=vec4(p*2.-1.,0.,1.);}`;
const pDown=prog(FS,`in vec2 vU;uniform sampler2D uS;uniform vec2 uH;out vec4 o;void main(){
  vec3 c=texture(uS,vU).rgb*4.;c+=texture(uS,vU-uH).rgb+texture(uS,vU+uH).rgb+texture(uS,vU+vec2(uH.x,-uH.y)).rgb+texture(uS,vU-vec2(uH.x,-uH.y)).rgb;o=vec4(min(c/8.,vec3(24.)),1.);}`);
const pUp=prog(FS,`in vec2 vU;uniform sampler2D uS;uniform vec2 uH;uniform float uK;out vec4 o;void main(){
  vec3 c=texture(uS,vU+vec2(-uH.x*2.,0.)).rgb+texture(uS,vU+vec2(uH.x*2.,0.)).rgb+texture(uS,vU+vec2(0.,uH.y*2.)).rgb+texture(uS,vU-vec2(0.,uH.y*2.)).rgb;
  c+=2.*(texture(uS,vU+uH).rgb+texture(uS,vU-uH).rgb+texture(uS,vU+vec2(uH.x,-uH.y)).rgb+texture(uS,vU-vec2(uH.x,-uH.y)).rgb);o=vec4(c/12.*uK,1.);}`);
const pFinal=prog(FS,`in vec2 vU;uniform sampler2D uS,uB;uniform vec2 uRes,uC;uniform float uT,uR,uAura,uExp;out vec4 o;
float h(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+1.),f.x),f.y);}
void main(){
  vec2 q=(vU-uC)*vec2(uRes.x/uRes.y,1.)/uR;float d=length(q);
  float m=n(q*1.7+uT*.016)*.55+n(q*3.9-uT*.022+7.)*.3+n(q*8.1+uT*.03)*.15;
  vec3 c=texture(uS,vU).rgb+texture(uB,vU).rgb;
  c+=vec3(.006,.062,.150)*exp(-d*d*1.15)*smoothstep(.22,.85,m)*uAura;
  float pk=max(c.b,c.g);c*=1./(1.+pk*.22);c=1.-exp(-c*uExp);
  vec2 e=vU-.5;c*=1.-.55*smoothstep(.35,.95,length(e*vec2(1.05,1.)));
  c=pow(c,vec3(.92));c+=(h(gl_FragCoord.xy+fract(uT)*61.)-.5)/255.*1.4;
  o=vec4(max(c,0.),1.);}`);

/* ───────── static geometry ───────── */
const quad=buf(new Float32Array([-1,-1,1,-1,-1,1,1,1]));
let mist,dust,motes;
function sculpt(){ // starlight and mist gather on the real stars and the real filaments between them
  const n=G.nodes,F=G.F,M=touch?20000:38000,D=new Float32Array(M*4),long=[];for(let i=0;i<E;i++)if(G.len[i]>.3)long.push(i);
  const along=(e,t)=>{const o=e*16,s=1-t;return [0,1,2].map(c=>s*s*s*F[o+c]+3*s*s*t*F[o+6+c]+3*s*t*t*F[o+9+c]+t*t*t*F[o+3+c])};
  for(let i=0;i<M;i++){const r=rnd();let p,j,b;
    if(r<mix(.50,.42,few)){const x=n[Math.floor(rnd()*N)];p=[x.x,x.y,x.z];j=.045;b=.30}
    else if(r<mix(.90,.80,few)&&long.length){p=along(long[Math.floor(rnd()*long.length)],rnd());j=mix(.022,.030,few);b=.26}
    else{const a=rnd()*TAU,q=Math.pow(rnd(),mix(.5,1.5,few))*1.9;p=[cos(a)*q,gauss()*.28,sin(a)*q];j=.05;b=.20}
    D.set([p[0]+gauss()*j,p[1]+gauss()*j,p[2]+gauss()*j,b*(.35+.65*rnd())*mix(1,3.4,few)],i*4)}
  const db=buf(D);dust={n:M,v:vao([[0,db,4,4,0]])};
  const Q=touch?130:210,X=new Float32Array(Q*6);
  for(let i=0;i<Q;i++){const f=i%3===2&&long.length,x=n[Math.floor(rnd()*N)],p=f?along(long[Math.floor(rnd()*long.length)],.2+.6*rnd()):[x.x,x.y,x.z];
    X.set([p[0]+gauss()*.05,p[1]+gauss()*.05,p[2]+gauss()*.05,f?.13+.12*rnd():.16+.22*rnd(),rnd(),(.045+.055*rnd())*mix(1,1.5,few)],i*6)}
  const xb=buf(X);mist={n:Q,v:vao([[0,xb,4,6,0],[1,xb,2,6,4]])};
  const K=touch?420:800,m=new Float32Array(K*4);for(let i=0;i<K;i++)m.set([rnd()*3.6,rnd()*3.6,rnd()*3.6,rnd()],i*4);
  const mb=buf(m);motes={n:K,v:vao([[0,mb,4,4,0]])};
}

/* ───────── graph ───────── */
const GALAXY=new URLSearchParams(location.search).get("galaxy"),wish=(p,q="")=>"api/"+p+"?"+new URLSearchParams({...(GALAXY?{galaxy:GALAXY}:{}),...(q?{id:q}:{})});
let few=0; // 0: thousands of notes, 1: a couple of hundred or less. A small web gets larger stars and stronger strands, so it glows like a full one
let G=null,ix=new Map(),adj=[],N=0,E=0,neu,fib,spk;
let lit,litTo,fire,eLit,eLitTo,eWave,litMoving=0;
const SEG=touch?20:26,NEVER=-1e4;
const hash=(a,b)=>{const x=sin(a*127.1+b*311.7)*43758.5453;return x-Math.floor(x)};
function sweep(a,b,t){const ra=Math.hypot(a[0],a[2]),rb=Math.hypot(b[0],b[2]),ta=Math.atan2(a[2],a[0]);let d=Math.atan2(b[2],b[0])-ta;d-=Math.round(d/TAU)*TAU;
  const r=mix(ra,rb,t),w=ta+d*t;return [cos(w)*r,mix(a[1],b[1],t),sin(w)*r]}
function wire(){ // everything that depends on nodes/edges
  const n=G.nodes,e=G.edges;N=n.length;E=e.length;few=clamp(Math.log2(2400/Math.max(1,N))/3.5,0,1);ix=new Map(n.map((x,i)=>[x.id,i]));
  adj=n.map(()=>[]);e.forEach(([a,b,k],i)=>{adj[a].push([b,i,k]);adj[b].push([a,i,k])});
  n.forEach((x,i)=>x.d=adj[i].length);
  const now=Date.now()/1000,P=new Float32Array(N*3),A=new Float32Array(N*4);
  n.forEach((x,i)=>{P.set([x.x,x.y,x.z],i*3);const hub=clamp(Math.log2(1+x.d)/mix(7.5,4.5,few),0,1),h=hub*hub*hub;
    A.set([mix(.0024,.0046,few)+mix(.0088,.0150,few)*h,mix(h,.16+.84*h,few),hash(i+1,3),Math.exp(-(now-x.m)/172800)],i*4)});
  const oldLit=lit,oldFire=fire;lit=new Float32Array(N).fill(1);litTo=new Float32Array(N).fill(1);fire=new Float32Array(N).fill(NEVER);
  if(oldLit){lit.set(oldLit.subarray(0,N));fire.set(oldFire.subarray(0,N))}
  if(neu)[neu.p,neu.a,neu.l,neu.f].forEach(b=>gl.deleteBuffer(b));
  neu={p:buf(P),a:buf(A),l:buf(lit,gl.DYNAMIC_DRAW),f:buf(fire,gl.DYNAMIC_DRAW)};
  neu.v=vao([[0,quad,2,2,0],[1,neu.p,3,3,0,1],[2,neu.a,4,4,0,1],[3,neu.l,1,1,0,1],[4,neu.f,1,1,0,1]]);
  // filaments: long ones gather into swept bridges between clusters, short ones curl around their own cluster
  const F=new Float32Array(E*16),L=G.lobes.map(l=>l.c);
  G.len=new Float32Array(E);
  e.forEach(([a,b,k],i)=>{const p=n[a],q=n[b],o=i*16,pa=[p.x,p.y,p.z],qa=[q.x,q.y,q.z],len=Math.hypot(q.x-p.x,q.y-p.y,q.z-p.z);G.len[i]=len;
    const j=s=>(hash(i+1,s)-.5),c1=[0,0,0],c2=[0,0,0],far=smooth(.18,.6,len);
    const P1=sweep(pa,qa,1/3),P2=sweep(pa,qa,2/3); // the arc turns around the core, so every strand follows the swirl
    if(p.l!==q.l){const g=.62*far,A=sweep(L[p.l],L[q.l],1/3),B=sweep(L[p.l],L[q.l],2/3);for(let v=0;v<3;v++){P1[v]=mix(P1[v],A[v],g);P2[v]=mix(P2[v],B[v],g)}}
    for(let v=0;v<3;v++){const w=.05+.13*len,x=P1[v]+j(v+5)*w,y=P2[v]+j(v+9)*w;c1[v]=(-5*pa[v]+18*x-9*y+2*qa[v])/6;c2[v]=(2*pa[v]-9*x+18*y-5*qa[v])/6}
    const hubby=Math.max(p.d,q.d),thin=1/(1+hubby/70),kind=[1,.62,.5][k];
    F.set([...pa,...qa,...c1,...c2,(.020+.085*thin)*kind*mix(1,.5,far)*(hash(i,17)>mix(.90,.80,few)?mix(5.2,13.,few):mix(.85,5.6,few)),hash(i,2),clamp(Math.log2(hubby)/7,0,1),len],o)});
  G.F=F;eLit&&(eLit.old=1);const oldE=eLit,oldW=eWave;eLit=new Float32Array(E).fill(1);eLitTo=new Float32Array(E).fill(1);eWave=new Float32Array(E*4);
  if(fib){[fib.b,fib.l,fib.w].forEach(b=>gl.deleteBuffer(b))}
  const T=[];for(let i=0;i<=SEG;i++)T.push(i/SEG,-1,i/SEG,1);
  fib={b:buf(F),t:fib?fib.t:buf(new Float32Array(T)),l:buf(eLit,gl.DYNAMIC_DRAW),w:buf(eWave,gl.DYNAMIC_DRAW)};
  const inst=b=>[[0,b,3,16,0,1],[1,b,3,16,3,1],[2,b,3,16,6,1],[3,b,3,16,9,1],[4,b,4,16,12,1]];
  fib.v=vao([...inst(fib.b),[5,fib.t,2,2,0],[6,fib.l,1,1,0,1],[7,fib.w,4,4,0,1]]);
  // action potentials ride real fibers
  const S=Math.min(touch?480:760,Math.round(E*mix(1,.8,few))),D=new Float32Array(S*16);
  for(let i=0;i<S;i++){const s=Math.floor(rnd()*E),r=F.subarray(s*16,s*16+16);D.set(r,i*16);
    if(rnd()<.5){D.set(r.subarray(3,6),i*16);D.set(r.subarray(0,3),i*16+3);D.set(r.subarray(9,12),i*16+6);D.set(r.subarray(6,9),i*16+9)}
    D.set([rnd(),(.10+.12*rnd())/Math.max(.35,r[15]*1.5),.45+.55*rnd(),r[15]],i*16+12)}
  if(spk)gl.deleteBuffer(spk.b);const sb=buf(D);spk={b:sb,n:S,v:vao([...inst(sb),[5,fib.t,2,2,0]])};
  $("#count").innerHTML=`${N.toLocaleString()} neuron${N===1?"":"s"}<i> · ${E.toLocaleString()} synapses</i>`;
  relight();
}
const pos=i=>[G.nodes[i].x,G.nodes[i].y,G.nodes[i].z];

/* a wave that travels real edges, hop by hop */
let T0=performance.now(),now=0;const shocks=[];
function ignite(i,power=1,hops=3){
  const seen=new Map([[i,now]]);let front=[i],budget=power>.8?900:420;fire[i]=now;
  for(let h=0;h<hops&&budget>0;h++){const next=[],cap=h?Math.max(5,16-h*5):70,s=power*[1,.62,.4,.25][h];
    for(const a of front){const at=seen.get(a);let ns=adj[a];if(ns.length>cap)ns=[...ns].sort((x,y)=>x[2]-y[2]||hash(x[1],h)-hash(y[1],h)).slice(0,cap);
      for(const [b,e] of ns){if(budget--<=0)break;const dur=.38+G.len[e]*.95;
        if(seen.has(b)&&seen.get(b)<at)continue;
        eWave.set([at,dur,G.edges[e][0]===a?1:-1,s],e*4);
        if(!seen.has(b)){seen.set(b,at+dur);fire[b]=at+dur;next.push(b)}}}
    front=next}
  update(neu.f,fire);update(fib.w,eWave);
  if(power>.6){shocks.push({p:pos(i),t:now});if(shocks.length>4)shocks.shift()}
}

/* ───────── focus states ───────── */
let sel=-1,lobe=-1,hits=null,hover=-1;
function relight(){
  if(!G)return;
  if(sel>=0){litTo.fill(.12);eLitTo.fill(.10);
    const near=adj[sel],many=near.length>60;
    for(const [b,e] of near){for(const [c,f] of adj[b].slice(0,many?3:14)){if(litTo[c]<.5)litTo[c]=.5;if(eLitTo[f]<.4)eLitTo[f]=many?.16:.42}}
    for(const [b,e,k] of near){litTo[b]=many?1.45:1.75;eLitTo[e]=many?2.2:5.5-k*1.2}
    litTo[sel]=2.6}
  else if(hits){litTo.fill(.07);eLitTo.fill(.05);for(const i of hits)litTo[i]=hits.length>250?1.6:2.22;for(let i=0;i<E;i++)if(litTo[G.edges[i][0]]>1&&litTo[G.edges[i][1]]>1)eLitTo[i]=1.35}
  else if(lobe>=0){const n=G.nodes;for(let i=0;i<N;i++)litTo[i]=n[i].l===lobe?1.35:.10;
    for(let i=0;i<E;i++){const a=n[G.edges[i][0]].l===lobe,b=n[G.edges[i][1]].l===lobe;eLitTo[i]=a&&b?1.35:a||b?.38:.05}}
  else{litTo.fill(1);eLitTo.fill(1)}
  if(hover>=0&&sel<0){litTo[hover]=Math.max(2.2,litTo[hover]);for(const [b,e] of adj[hover].slice(0,80)){eLitTo[e]=2;litTo[b]=Math.max(1.5,litTo[b])}}
  litMoving=1;
}
const ago=m=>{const s=Date.now()/1000-m;return s<90?"just now":s<5400?Math.round(s/60)+" min ago":s<129600?Math.round(s/3600)+" h ago":new Date(m*1e3).toLocaleDateString("en-US",{month:"short",day:"numeric",year:"numeric"})};
function select(i,quiet){
  sel=i;hover=-1;const n=G.nodes[i];lobe=-1;tabs();relight();ignite(i,.7,2);
  const near=Math.min(...adj[i].slice(0,40).map(a=>G.len[a[1]]).filter(l=>l>.03),.4);
  fly({t:pos(i),d:clamp(.72+near*.5,.78,.95)*(innerHeight>innerWidth?1.25:1)});
  $("#card h1").textContent=n.t;$("#meta").textContent=`${G.lobes[n.l].label} · ${ago(n.m)}`;
  const tx=$("#text");tx.className="";tx.textContent=n.s;$("#body").scrollTop=0;
  $("#kinh").textContent=n.d+(n.d===1?" connected memory":" connected memories");
  const kin=[...adj[i]].sort((a,b)=>a[2]-b[2]||G.nodes[b[0]].m-G.nodes[a[0]].m).slice(0,60),box=$("#kin");
  box.replaceChildren(...kin.map(([b,,k])=>{const el=document.createElement("button"),s=document.createElement("span"),t=document.createElement("i");
    s.textContent=G.nodes[b].t;t.textContent=["linked","same topic","same days"][k];el.append(s,t);el.onclick=()=>select(b);return el}));
  $("#card").classList.add("on");document.body.classList.add("open");
  fetch(wish("note",n.id)).then(r=>r.json()).then(d=>{if(sel===i&&(d.excerpt||d.desc))tx.textContent=(d.excerpt||"").startsWith(d.desc)?d.excerpt:[d.desc,d.excerpt].filter(Boolean).join("\n\n")}).catch(()=>{});
  tagSet();
}
$("#text").onclick=e=>e.currentTarget.classList.toggle("all");
function clear(){sel=-1;$("#card").classList.remove("on");document.body.classList.remove("open");relight();tagSet()}
function tabs(){[...$("#lobes").children].forEach((b,i)=>{const on=i-1===lobe;b.classList.toggle("on",on);b.setAttribute("aria-pressed",on)})}
function toLobe(k){
  if(sel>=0)clear();hits=null;$("#q").value="";$("#hits").textContent="";lobe=k;tabs();relight();tagSet();
  if(k<0)return home();
  const m=G.nodes.filter(n=>n.l===k),c=[0,0,0];m.forEach(n=>{c[0]+=n.x;c[1]+=n.y;c[2]+=n.z});c.forEach((_,i)=>c[i]/=m.length||1);
  const spread=Math.sqrt(m.reduce((s,n)=>s+(n.x-c[0])**2+(n.y-c[1])**2+(n.z-c[2])**2,0)/(m.length||1)),l=G.lobes[k].c;
  const out=Math.hypot(l[0],l[2])>.15?Math.atan2(l[0]*1.5,l[2]):cam.yaw,pit=clamp(l[1]*.9,-.35,.6);
  fly({t:c,d:clamp(spread*3.4,.95,1.9)*(innerHeight>innerWidth?1.7:1),yaw:out+.25,pitch:pit});
  const top=G.nodes.reduce((b,n,i)=>n.l===k&&(b<0||n.d>G.nodes[b].d)?i:b,-1);if(top>=0)ignite(top,.7,2);
}

/* ───────── camera ───────── */
const portrait=()=>innerHeight>innerWidth;
const HOME=()=>({t:[0,-.07,0],d:portrait()?6.4:3.6,yaw:portrait()?.62:.35,pitch:portrait()?.80:.64});
const cam={t:[0,-.07,0],d:5.2,yaw:.2,pitch:.32,vy:0,vp:0,want:null,sx:0,sy:0,idle:0},goal={t:[0,-.07,0],d:2.7,yaw:1.1,pitch:.2};
let ease=1.6;
function fly(o){let y=o.yaw;if(y!==undefined){y+=Math.round((goal.yaw-y)/TAU)*TAU;goal.yaw=y}
  if(o.pitch!==undefined)goal.pitch=o.pitch;goal.t=[...o.t];goal.d=o.d;cam.vy=cam.vp=0;ease=0;cam.idle=0}
function home(){fly(HOME())}
function step(dt){
  ease=Math.min(1,ease+dt*.9);const k=1-Math.exp(-dt*mix(1.1,4.6,ease*ease)),kr=1-Math.exp(-dt*(drag?16:mix(1.1,6,ease*ease)));
  goal.yaw+=cam.vy*dt;goal.pitch+=cam.vp*dt;const f=Math.exp(-dt*3.2);cam.vy*=f;cam.vp*=f;
  cam.idle+=dt;if(!still&&!drag)goal.yaw+=dt*smooth(1.5,6,cam.idle)*(sel>=0?.035:.055);
  goal.pitch=clamp(goal.pitch,-1.35,1.4);
  for(let i=0;i<3;i++)cam.t[i]+=(goal.t[i]-cam.t[i])*k;
  cam.d*=Math.exp(Math.log(goal.d/cam.d)*k);cam.yaw+=(goal.yaw-cam.yaw)*kr;cam.pitch+=(goal.pitch-cam.pitch)*kr;
  const open=sel>=0,wide=innerWidth>640,ks=1-Math.exp(-dt*3);
  cam.sx+=((open&&wide?-Math.min(.36,330/innerWidth):0)-cam.sx)*ks;cam.sy+=((open?(wide?0:.34):(wide?.02:-.02))-cam.sy)*ks;
}
const Vm=new Float32Array(16),Pm=new Float32Array(16),FOV=Math.tan(.335);
function matrices(){
  const cp=cos(cam.pitch),z=[cp*sin(cam.yaw),sin(cam.pitch),cp*cos(cam.yaw)],x=[cos(cam.yaw),0,-sin(cam.yaw)];
  const y=[z[1]*x[2]-z[2]*x[1],z[2]*x[0]-z[0]*x[2],z[0]*x[1]-z[1]*x[0]],e=cam.t.map((c,i)=>c+z[i]*cam.d);
  for(let i=0;i<3;i++){Vm[i*4]=x[i];Vm[i*4+1]=y[i];Vm[i*4+2]=z[i];Vm[i*4+3]=0}
  Vm[12]=-(x[0]*e[0]+x[1]*e[1]+x[2]*e[2]);Vm[13]=-(y[0]*e[0]+y[1]*e[1]+y[2]*e[2]);Vm[14]=-(z[0]*e[0]+z[1]*e[1]+z[2]*e[2]);Vm[15]=1;
  const a=innerWidth/innerHeight,nr=.02,fr=20;Pm.fill(0);Pm[0]=1/(FOV*a);Pm[5]=1/FOV;Pm[8]=-cam.sx;Pm[9]=-cam.sy;Pm[10]=-(fr+nr)/(fr-nr);Pm[11]=-1;Pm[14]=-2*fr*nr/(fr-nr);
}
function project(p){const x=Vm[0]*p[0]+Vm[4]*p[1]+Vm[8]*p[2]+Vm[12],y=Vm[1]*p[0]+Vm[5]*p[1]+Vm[9]*p[2]+Vm[13],d=-(Vm[2]*p[0]+Vm[6]*p[1]+Vm[10]*p[2]+Vm[14]);
  return [(.5+.5*(x*Pm[0]/d+cam.sx))*innerWidth,(.5-.5*(y*Pm[5]/d+cam.sy))*innerHeight,d]}
function pick(x,y,reach){let best=-1,bs=1e9;for(let i=0;i<N;i++){if(lit[i]<.3)continue;const n=G.nodes[i],q=project([n.x,n.y,n.z]);if(q[2]<.08)continue;
  const d=Math.hypot(q[0]-x,q[1]-y);if(d>reach)continue;const s=d+Math.max(0,q[2]-cam.d+.6)*13-Math.min(9,n.d*.12)-(lit[i]-1)*5;if(s<bs){bs=s;best=i}}return best}

/* ───────── input ───────── */
let drag=null;const ptr=new Map();
const zoom=k=>{const d=goal.d*k;if(k<1&&d<.42){ // keep going: push the focus point forward and fly through the web
    const m=(goal.d-Math.max(d,.3))*.9+.012,cp=cos(cam.pitch),z=[cp*sin(cam.yaw),sin(cam.pitch),cp*cos(cam.yaw)];
    const t=goal.t.map((c,i)=>c-z[i]*m);if(Math.hypot(...t)<1.7)goal.t=t}
  goal.d=clamp(d,.3,portrait()?8:5);cam.idle=0;ease=1};
cv.addEventListener("pointerdown",e=>{cv.setPointerCapture(e.pointerId);ptr.set(e.pointerId,[e.clientX,e.clientY]);cam.vy=cam.vp=0;cam.idle=0;ease=1;
  drag={x:e.clientX,y:e.clientY,moved:ptr.size>1,t:performance.now(),pan:e.button===2||e.shiftKey};document.activeElement!==cv&&$("#q").blur()});
cv.addEventListener("pointermove",e=>{
  if(!ptr.has(e.pointerId)){if(e.pointerType==="mouse")mouse=[e.clientX,e.clientY];return}
  const o=ptr.get(e.pointerId),dx=e.clientX-o[0],dy=e.clientY-o[1];cam.idle=0;
  const pan=(x,y)=>{const s=2*FOV*cam.d/innerHeight,cp=cos(cam.pitch),sp=sin(cam.pitch),sy=sin(cam.yaw),cy=cos(cam.yaw);
    const t=[goal.t[0]-(cy*x+sp*sy*y)*s*1+0,goal.t[1]+cp*y*s,goal.t[2]+(sy*x-sp*cy*y)*s];if(Math.hypot(...t)<1.9)goal.t=t};
  if(ptr.size===2){const [a,b]=[...ptr.values()],d0=Math.hypot(a[0]-b[0],a[1]-b[1]);ptr.set(e.pointerId,[e.clientX,e.clientY]);
    const [c,d]=[...ptr.values()],d1=Math.hypot(c[0]-d[0],c[1]-d[1]);if(d0>8&&d1>8)zoom(d0/d1);pan(dx*.5,dy*.5);return}
  ptr.set(e.pointerId,[e.clientX,e.clientY]);
  if(Math.hypot(e.clientX-drag.x,e.clientY-drag.y)>(e.pointerType==="touch"?9:4))drag.moved=true;
  if(!drag.moved)return;cv.classList.add("grab");
  if(drag.pan)return pan(dx,dy);
  const s=(touch?.0062:.0052)*clamp(cam.d/2,.45,1);goal.yaw-=dx*s;goal.pitch+=dy*s;
  const dt=Math.max(.008,(performance.now()-drag.t)/1000);drag.t=performance.now();cam.vy=mix(cam.vy,-dx*s/dt*.55,.35);cam.vp=mix(cam.vp,dy*s/dt*.55,.35)});
const up=e=>{const d=drag;if(!ptr.delete(e.pointerId))return;if(ptr.size){drag.moved=true;return}
  drag=null;cv.classList.remove("grab");if(performance.now()-d.t>90)cam.vy=cam.vp=0;
  if(e.type==="pointerup"&&!d.moved&&G){const i=pick(e.clientX,e.clientY,e.pointerType==="touch"?30:18);if(i>=0)select(i);else if(sel>=0)clear()}};
cv.addEventListener("pointerup",up);cv.addEventListener("pointercancel",up);cv.addEventListener("contextmenu",e=>e.preventDefault());
cv.addEventListener("wheel",e=>{e.preventDefault();zoom(Math.exp(clamp(e.deltaY*(e.deltaMode?16:1),-160,160)*(e.ctrlKey?.009:.0022)))},{passive:false});
for(const t of ["gesturestart","gesturechange"])document.addEventListener(t,e=>e.preventDefault(),{passive:false});
let mouse=null;cv.addEventListener("pointerleave",()=>mouse=null);
setInterval(()=>{if(!G||drag||touch)return;const h=mouse?pick(mouse[0],mouse[1],14):-1;if(h!==hover){hover=h;cv.classList.toggle("hit",h>=0);relight();tagSet()}},70);
$("#reset").onclick=()=>{hits=null;$("#q").value="";$("#hits").textContent="";toLobe(-1)};
$("#shut").onclick=clear;
$("#fire").onclick=()=>{if(!G)return;const i=G.nodes.reduce((b,n,i)=>n.m>G.nodes[b].m?i:b,0);ignite(i,1,4);toast("Latest memory",G.nodes[i].t,i)};
const q=$("#q");q.oninput=()=>{if(!G)return;if(sel>=0)clear();lobe=-1;tabs();const w=q.value.toLowerCase().split(/[\s_\-]+/).filter(Boolean);
  if(!w.length)hits=null;else{hits=[];const sc=new Map();G.nodes.forEach((n,i)=>{const t=(n.t+" "+n.id).toLowerCase(),s=n.s.toLowerCase();let v=0;
    for(const x of w){const a=t.includes(x),b=a||s.includes(x);if(!b)return;v+=a?(new RegExp("\\b"+x.replace(/\W/g,"\\$&")).test(t)?4:2):.6}
    hits.push(i);sc.set(i,v+Math.log2(1+n.d)*.12+Math.exp(-(Date.now()/1e3-n.m)/1e6)*.6)});hits.sort((a,b)=>sc.get(b)-sc.get(a))}
  $("#hits").textContent=hits?hits.length:"";relight();tagSet()};
q.onkeydown=e=>{if(e.key==="Enter"&&hits&&hits.length){const i=hits[0];q.blur();select(i)}else if(e.key==="Escape"){q.value="";q.oninput();q.blur()}};
addEventListener("keydown",e=>{if(e.target===q)return;if(e.key==="/"){e.preventDefault();q.focus()}else if(e.key==="Escape"){sel>=0?clear():toLobe(-1)}});

/* ───────── floating names ───────── */
const tagBox=$("#tags");let tags=[];
function tagSet(){
  const want=new Map();
  if(sel>=0){want.set(sel,1);[...adj[sel]].sort((a,b)=>a[2]-b[2]||G.nodes[b[0]].d-G.nodes[a[0]].d).slice(0,touch?5:7).forEach(a=>want.set(a[0],0))}
  else{if(hits)hits.slice(0,touch?4:6).forEach((h,i)=>want.set(h,i?0:1));if(hover>=0)want.set(hover,1)}
  tags=tags.filter(t=>{if(want.has(t.i)){t.el.className=want.get(t.i)?"hot":"";want.delete(t.i);return true}t.el.style.opacity=0;setTimeout(()=>t.el.remove(),380);return false});
  for(const [i,h] of want){const el=document.createElement("div");el.textContent=G.nodes[i].t;el.className=h?"hot":"";tagBox.append(el);tags.push({i,el,w:Math.min(230,el.offsetWidth)})}
}
function tagMove(){const used=[],edge=innerWidth-(sel>=0&&innerWidth>640?336:8);
  for(const t of [...tags].sort((a,b)=>(b.el.className==="hot")-(a.el.className==="hot"))){const p=project(pos(t.i)),x=p[0]+13,y=p[1]-8;
    let ok=p[2]>.1&&x>4&&x+t.w<edge&&y>52&&y<innerHeight-(sel>=0&&innerWidth<=640?innerHeight*.46:56);
    if(ok)for(const u of used)if(x<u[0]+u[2]+6&&u[0]<x+t.w+6&&Math.abs(y-u[1])<17){ok=false;break}
    if(ok)used.push([x,y,t.w]);t.el.style.opacity=ok?1:0;t.el.style.transform=`translate3d(${x.toFixed(1)}px,${y.toFixed(1)}px,0)`}}
let toastT,toastI=-1;const tb=$("#toast");
function toast(a,b,i){toastI=i;tb.children[0].textContent=a;tb.children[1].textContent=b;tb.classList.add("on");clearTimeout(toastT);toastT=setTimeout(()=>tb.classList.remove("on"),5200)}
tb.onclick=()=>{if(toastI>=0){tb.classList.remove("on");select(toastI)}};

/* ───────── render targets + frame ───────── */
const cap=()=>Math.min(devicePixelRatio||1,2,Math.sqrt((touch?1.5e6:3.1e6)/(innerWidth*innerHeight)));let quality=1,scale=cap(),W=0,H=0,sceneT,mips=[];
function target(w,h){const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
  HF?gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA16F,w,h,0,gl.RGBA,gl.HALF_FLOAT,null):gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
  for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);
  const f=gl.createFramebuffer();gl.bindFramebuffer(gl.FRAMEBUFFER,f);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t,0);return {t,f,w,h}}
function resize(){scale=cap()*quality;const w=Math.max(2,Math.round(innerWidth*scale)),h=Math.max(2,Math.round(innerHeight*scale));if(w===W&&h===H)return;W=w;H=h;cv.width=w;cv.height=h;
  for(const m of [sceneT,...mips])if(m){gl.deleteTexture(m.t);gl.deleteFramebuffer(m.f)}
  sceneT=target(w,h);mips=[];for(let i=0,a=w>>1,b=h>>1;i<6&&a>8&&b>8;i++,a>>=1,b>>=1)mips.push(target(a,b))}
addEventListener("resize",()=>{const d=HOME();if(sel<0&&lobe<0)goal.d=d.d});
function pass(p,src,dst,k){gl.useProgram(p.p);gl.bindFramebuffer(gl.FRAMEBUFFER,dst?dst.f:null);gl.viewport(0,0,dst?dst.w:W,dst?dst.h:H);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,src.t);
  gl.uniform1i(p.u.uS,0);p.u.uH&&gl.uniform2f(p.u.uH,(p===pDown?.5:.5)/src.w*(p===pDown?1:1),.5/src.h);p.u.uK&&gl.uniform1f(p.u.uK,k);gl.drawArrays(gl.TRIANGLES,0,3)}
const shockU=new Float32Array(16),empty=gl.createVertexArray();let intro=0,last=0,slow=0,frames=0,fps=60;
function use(p,foc,ap){gl.useProgram(p.p);const u=p.u;gl.uniformMatrix4fv(u.uV,false,Vm);gl.uniformMatrix4fv(u.uP,false,Pm);
  gl.uniform1f(u.uT,now);gl.uniform1f(u.uFocus,foc);gl.uniform1f(u.uAp,ap);gl.uniform1f(u.uPx,H/2/FOV);gl.uniform1f(u.uDist,cam.d);gl.uniform1f(u.uIntro,intro);gl.uniform1f(u.uDpr,scale);u.uShock&&gl.uniform4fv(u.uShock,shockU)}
function frame(ts){
  requestAnimationFrame(frame);const raw=(ts-last)/1000;last=ts;const dt=clamp(raw,.001,.05);if(!G||gl.isContextLost())return;
  now=(ts-T0)/1000;
  if(now>3600){ // keep shader clocks small on a screen that stays open for days
    const s=now;T0=ts;now=0;for(let i=0;i<N;i++)fire[i]-=s;for(let i=0;i<E;i++)eWave[i*4]-=s;shocks.length=0;update(neu.f,fire);update(fib.w,eWave)}
  // hold 60: drop internal resolution first, blur second
  if(raw<.25){fps=mix(fps,1/raw,.05);if(++frames>90){if(fps<50){if(++slow>45){slow=0;frames=30;if(quality>.6)quality*=.86;else document.body.classList.add("lite")}}else slow=0}}
  resize();intro=Math.min(1,intro+dt/(still?.01:2.6));step(dt);matrices();
  if(litMoving){const k=1-Math.exp(-dt*5);let m=0;for(let i=0;i<N;i++){const d=litTo[i]-lit[i];lit[i]+=d*k;if(d>.004||d<-.004)m=1}
    for(let i=0;i<E;i++){const d=eLitTo[i]-eLit[i];eLit[i]+=d*k;if(d>.004||d<-.004)m=1}update(neu.l,lit);update(fib.l,eLit);litMoving=m}
  shockU.fill(-1);shocks.forEach((s,i)=>{const a=now-s.t;if(a<5)shockU.set([...s.p,a],i*4)});
  const near=1-smooth(.7,2.4,cam.d),foc=mix(Math.max(.3,cam.d-.42),cam.d,smooth(1.9,.8,cam.d)*0+near),ap=mix(.0085,.0070,near)*mix(1,.62,smooth(1.2,.4,cam.d));
  gl.bindFramebuffer(gl.FRAMEBUFFER,sceneT.f);gl.viewport(0,0,W,H);gl.clearColor(0,0,0,1);gl.clear(gl.COLOR_BUFFER_BIT);
  gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);
  const focus=sel>=0||hits||lobe>=0;mistK+=((sel>=0?.30:focus?.42:1)-mistK)*(1-Math.exp(-dt*4));
  use(pMist,foc,ap);gl.uniform1f(pMist.u.uMist,mistK);gl.bindVertexArray(mist.v);gl.drawArrays(gl.POINTS,0,mist.n);
  use(pDust,foc,ap);gl.uniform1f(pDust.u.uMist,mistK);gl.bindVertexArray(dust.v);gl.drawArrays(gl.POINTS,0,dust.n);
  use(pFiber,foc,ap);gl.uniform2f(pFiber.u.uRes,W,H);gl.uniform1f(pFiber.u.uGain,mix(1,1.5,near));gl.bindVertexArray(fib.v);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,SEG*2+2,E);
  use(pSpark,foc,ap);gl.bindVertexArray(spk.v);gl.uniform2f(pSpark.u.uRes,W,H);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,SEG*2+2,focus?spk.n>>2:spk.n);
  use(pMote,foc,ap);gl.uniform3fv(pMote.u.uTgt,cam.t);gl.bindVertexArray(motes.v);gl.drawArrays(gl.POINTS,0,motes.n);
  use(pNeuron,foc,ap);gl.bindVertexArray(neu.v);gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,4,N);
  gl.bindVertexArray(empty);gl.disable(gl.BLEND);
  let s=sceneT;for(const m of mips){pass(pDown,s,m);s=m}
  gl.enable(gl.BLEND);for(let i=mips.length-1;i>0;i--)pass(pUp,mips[i],mips[i-1],.70);gl.disable(gl.BLEND);
  const c=project([0,0,0]);gl.useProgram(pFinal.p);gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,W,H);
  gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,sceneT.t);gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,mips[0].t);
  const u=pFinal.u;gl.uniform1i(u.uS,0);gl.uniform1i(u.uB,1);gl.uniform2f(u.uRes,W,H);gl.uniform2f(u.uC,c[0]/innerWidth,1-c[1]/innerHeight);gl.uniform1f(u.uT,now%1000);
  gl.uniform1f(u.uR,clamp(.95/(FOV*Math.max(c[2],.7)),.2,1.3));gl.uniform1f(u.uAura,intro);gl.uniform1f(u.uExp,1.25);gl.drawArrays(gl.TRIANGLES,0,3);
  tagMove();
}
let mistK=1;
cv.addEventListener("webglcontextlost",e=>{e.preventDefault();setTimeout(()=>location.reload(),800)});

/* ───────── live feed ───────── */
function merge(d){let grew=false;for(const n of d.nodes){const i=ix.get(n.id);if(i===undefined){ix.set(n.id,G.nodes.length);G.nodes.push(n);grew=true}else Object.assign(G.nodes[i],{t:n.t,s:n.s,m:n.m})}
  const have=new Set(G.edges.map(e=>e[0]*1e5+e[1]));for(const [a,b,k] of d.edges){let i=ix.get(a),j=ix.get(b);if(i===undefined||j===undefined)continue;if(i>j)[i,j]=[j,i];if(!have.has(i*1e5+j)){have.add(i*1e5+j);G.edges.push([i,j,k]);grew=true}}
  if(grew)wire()}
let build=null;
function listen(){const dot=$("#live");if(dot)dot.classList.remove("off");
  setInterval(()=>{if(!G||!G.nodes.length||still||document.hidden)return;const i=Math.floor(Math.random()*G.nodes.length);ignite(i,0.9,3)},4800)}
function example(){ // the made-up homelab says that it is one, and the way to your own notes is one press away
  const a=$("#own");if(G.example){$("#id b").textContent="Example galaxy";a.href="?galaxy=mine";a.textContent=G.demo?"Show the small demo":"Show my notes"}
  else if(G.nodes.length<60){a.href="?galaxy=full";a.textContent="See a full example"}
  a.hidden=!a.textContent}
async function start(){
  for(let w=1;;w=Math.min(8,w*2)){try{const r=await fetch(wish("graph"));if(!r.ok)throw 0;G=await r.json();break}catch{await new Promise(r=>setTimeout(r,w*1000))}}
  build=G.build;wire();sculpt();example();
  const mk=(t,l,k)=>{const b=document.createElement("button");b.textContent=t;b.title=l;b.onclick=()=>{toLobe(k);b.scrollIntoView({behavior:"smooth",inline:"center",block:"nearest"})};return b};
  $("#lobes").append(mk("All","Everything",-1),...G.lobes.map((l,i)=>mk(l.short,l.label,i)));tabs();
  Object.assign(goal,HOME());cam.d=goal.d*1.7;cam.yaw=goal.yaw-1.1;ease=.35;T0=last=performance.now();
  document.body.classList.add("ready");requestAnimationFrame(frame);listen();
}
window.vg={select:id=>select(typeof id==="number"?id:ix.get(id)),ignite,toLobe,cam,goal,get fps(){return fps},get scale(){return scale},get G(){return G},get ix(){return ix}};
start();