'use strict';
/* ABC visual proof: static, original procedural geometry. No camera, IO or customer data. */
(() => {
  const TAU=2*Math.PI, $=s=>document.querySelector(s), canvas=$('#sculpt');
  const view={front:{a:0,n:'روبه‌رو'},side:{a:Math.PI/2,n:'نیم‌رخ'},back:{a:Math.PI,n:'پشت'}};
  const buttons=[...document.querySelectorAll('[data-view]')], compareButton=$('#compare'), switchButton=$('#switch');
  const valid=['front','side','back'];
  const query=new URLSearchParams(location.search);
  let current=valid.includes(query.get('view'))?query.get('view'):'front';
  let angle=view[current].a, compare=false, gl=null, paint=null, fixed=query.get('mode')==='still', drag=null, frame=0, free=false;
  const near=(x,y)=>Math.atan2(Math.sin(x-y),Math.cos(x-y));
  const g=(n,w)=>Math.exp(-((n/w)**2));
  const clamp=(x,l,h)=>Math.max(l,Math.min(x,h));
  const div=(a,n)=>a.map(x=>x/n), sub=(a,b)=>a.map((x,i)=>x-b[i]);
  const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const norm=a=>div(a,Math.hypot(...a)||1);
  const verts=[];
  const mat={
    face:[.25,.224,.25,.29], hair:[.135,.090,.130,.63],
    lips:[.33,.205,.227,.26],lid:[.15,.118,.137,.22],base:[.127,.097,.134,.52],
    ring:[.50,.255,.138,.64],cloth:[.13,.116,.16,.22]
  };
  function surface(fn,U,V,col,flip=false){
    const grid=[];
    for(let j=0;j<=V;j++)for(let i=0;i<=U;i++){
      const u=i/U,v=j/V, e=.00016;
      const p=fn(u,v), du=sub(fn(u+e,v),fn(u-e,v)),dv=sub(fn(u,v+e),fn(u,v-e));
      const n=norm(flip?cross(dv,du):cross(du,dv));
      grid.push([...p,...n,...col]);
    }
    for(let j=0;j<V;j++)for(let i=0;i<U;i++){
      const a=(U+1)*j+i,b=a+1,c=a+U+1,d=c+1;
      for(const index of [a,b,d,a,d,c])verts.push(...grid[index]);
    }
  }
  function sphere(cx,cy,cz,rx,ry,rz,col,U=28,V=18){
    surface((u,v)=>{const a=u*TAU,b=clamp(v,.0002,.9998)*Math.PI;
      return [cx+rx*Math.sin(b)*Math.sin(a),cy+ry*Math.cos(b),cz+rz*Math.sin(b)*Math.cos(a)];
    },U,V,col,true);
  }
  function head(){
    // Interpolated transverse sections, shaped asymmetrically at the front face.
    const rings=[[-.656,.042,.09,.184],[-.60,.24,.23,.135],[-.51,.366,.31,.105],[-.34,.459,.372,.035],[-.16,.504,.409,-.025],[.05,.529,.444,-.051],[.24,.52,.47,-.063],[.43,.514,.476,-.081],[.61,.48,.442,-.10],[.76,.41,.38,-.112],[.9,.30,.30,-.122],[.98,.16,.16,-.12],[1.015,.025,.030,-.12]];
    function profile(y){
      const i=Math.min(rings.length-2,Math.max(0,rings.findIndex((r,k)=>k>0&&r[0]>=y)-1));
      const a=rings[i],b=rings[i+1],pm=rings[Math.max(0,i-1)],pn=rings[Math.min(rings.length-1,i+2)];
      const h=b[0]-a[0],t=clamp((y-a[0])/h,0,1),t2=t*t,t3=t2*t;
      return [1,2,3].map(k=>(2*t3-3*t2+1)*a[k]+(t3-2*t2+t)*h*(b[k]-pm[k])/(b[0]-pm[0])+(-2*t3+3*t2)*b[k]+(t3-t2)*h*(pn[k]-a[k])/(pn[0]-a[0]));
    }
    function face(a,y){
      const [rx,rz,zc]=profile(y), h=Math.abs(near(a,0)), f=Math.max(0,Math.cos(a))**4;
      const broad=.052*g(h-.55,.27)*g(y+.03,.24);
      const socket=-.071*g(h-.43,.19)*g(y-.223,.09);
      const brow=.071*g(h-.43,.22)*g(y-.327,.074);
      const nose=.239*g(h,.20)*g(y-.014,.115)+.125*g(h,.141)*g(y-.17,.211)+.05*g(h-.19,.11)*g(y+.04,.095);
      const lip=.060*g(h,.32)*g(y+.257,.088)-.017*g(h,.33)*g(y+.274,.013);
      return [rx*Math.sin(a),y,zc+rz*Math.cos(a)+f*(broad+socket+brow+nose+lip)];
    }
    surface((u,v)=>face(u*TAU,-.656+v*1.670),96,72,mat.face);
    for(const side of [-1,1]){
      sphere(side*.507,-.046,-.035,.111,.213,.135,mat.face);
      sphere(side*.556,-.064,.048,.035,.105,.046,mat.lid,16,12);
      surface((u,v)=>{
        const t=u*2-1,h=.14*v+.35,a=side*(.235+.357*u);
        const yy=.23+.031*(1-t*t)+.012*side*t+(h-.42)*(.10+.23*(1-t*t));
        const p=face(a,yy);return [p[0],p[1],p[2]+.0025];
      },23,5,mat.lid,side===1);
    }
    surface((u,v)=>{
      const t=u*2-1,a=t*.33;
      const y=-.27+.021*Math.abs(t)-.024*(1-t*t)+v*.058*(1-t*t);
      const p=face(a,y);return [p[0],p[1],p[2]+.0025];
    },32,8,mat.lips);
    surface((u,v)=>{
      const a=u*TAU,y=-1.15+.76*v;
      const r=.274+.062*(1-clamp(v,0,1))**2+.028*v**2;
      return [r*Math.sin(a),y,-.17+.12*v+(.31-.065*v)*Math.cos(a)];
    },48,18,mat.face);
    surface((u,v)=>{
      const a=u*TAU, y=-1.33+.17*v+.24*v**2*Math.abs(Math.cos(a))**5;
      const r=.97-.38*v**.8;
      return [r*Math.sin(a),y,-.14+r*.47*Math.cos(a)];
    },80,24,mat.cloth);
  }
  function hair(){
    const cap=(a,t,extra=0)=>{
      const front=(Math.cos(a)+1)/2;
      const lower=-.35+.72*front+.23*Math.max(0,Math.cos(a))**7;
      const b=.01+clamp(t,.001,1.015)*(1.76-.32*front);
      const y=lower+(1.214-lower)*(Math.cos(b)-Math.cos(1.77-.32*front))/(1-Math.cos(1.77-.32*front));
      const crown=1+.075*Math.sin(3*a+.4)*Math.sin(b);
      const r=Math.sin(b)*crown;
      return [(.581+extra)*r*Math.sin(a)-.028*(1-t),y+extra*.49,-.078+(.523+extra)*r*Math.cos(a)];
    };
    surface((u,v)=>cap(u*TAU,v),88,34,mat.hair,true);
    // Independent swept ribbons model a wave of raised locks, rather than a flat texture.
    for(let i=0;i<49;i++){
      const a0=TAU*(i+.16*Math.sin(i*2.4))/49;
      const front=Math.max(0,Math.cos(a0)), overt=.048+.087*front;
      const col=[.125+.054*(.5+.5*Math.sin(i*2.41)),.081+.027*(.5+.5*Math.sin(i*1.94)),.113+.063*(.5+.5*Math.cos(i*1.14)),.62];
      surface((u,v)=>{
        const t=.14+.847*v, flow=a0+(.51+.48*front)*Math.sin(v*Math.PI*.95)+.19*v;
        const w=(u-.5)*(.135+.10*front)*Math.sin(Math.PI*clamp(v,.001,.999))**.56;
        const surge=(overt+.026*Math.sin(v*12+i*.67))*Math.sin(Math.PI*clamp(v,.001,.999))**.8;
        const r=1-(Math.abs(u-.5)*1.98)**2;
        return cap(flow+w,t,surge*r+.004);
      },6,24,col,true);
    }
  }
  function plinth(y0,y1,r,col){
    surface((u,v)=>{const a=u*TAU;return[r*Math.sin(a),y0+(y1-y0)*v,r*.79*Math.cos(a)];},92,3,col);
    surface((u,v)=>{const a=u*TAU,t=r*v;return[t*Math.sin(a),y1,t*.79*Math.cos(a)];},92,3,col,true);
  }
  function create(){
    const g=canvas.getContext('webgl',{alpha:true,antialias:true,premultipliedAlpha:false,powerPreference:'low-power'});
    if(!g)throw Error('webgl-unavailable');
    head();hair();plinth(-1.50,-1.31,.99,mat.base);plinth(-1.44,-1.429,1.002,mat.ring);
    const vs=`attribute vec3 p; attribute vec3 n; attribute vec4 material;
      uniform vec2 scale; uniform float yaw;
      varying vec3 P; varying vec3 N; varying vec4 M;
      void main(){
        float c=cos(yaw),s=sin(yaw);
        mat3 rot=mat3(c,0.,-s,0.,1.,0.,s,0.,c);
        vec3 q=rot*p; vec3 m=rot*n;
        float t=.14;
        mat3 tilt=mat3(1.,0.,0.,0.,cos(t),-sin(t),0.,sin(t),cos(t));
        P=tilt*q;N=tilt*m;M=material;
        float z=1.-.098*P.z;
        gl_Position=vec4(P.x*scale.x/z,(P.y+.13)*scale.y/z,-P.z*.37,1.);
      }`;
    const fs=`precision mediump float;
      varying vec3 P; varying vec3 N; varying vec4 M;
      void main(){
        vec3 n=normalize(N), v=normalize(vec3(0.,.12,4.5)-P);
        vec3 L=normalize(vec3(-.6,.8,1.1)), C=normalize(vec3(-1.2,.35,-.3)), R=normalize(vec3(1.1,.25,-.25));
        float facing=max(dot(n,v),0.);
        float d=max(dot(n,L),0.); float left=max(dot(n,C),0.);float right=max(dot(n,R),0.);
        float spec=pow(max(dot(n,normalize(L+v)),0.),mix(21.,51.,M.a));
        vec3 key=vec3(1.,.88,.89)*(d*.94+.13);
        vec3 purple=vec3(.59,.30,1.)*left; vec3 copper=vec3(1.,.52,.26)*right;
        vec3 c=M.rgb*(key+purple*.84+copper*.82)+spec*(.07+M.a*.74)*vec3(.94,.78,1.);
        c+=(purple*.19+copper*.21)*pow(1.-facing,1.65);
        gl_FragColor=vec4(pow(clamp(c,0.,1.),vec3(.75)),1.);
      }`;
    const program=g.createProgram();
    for(const [kind,source] of [[g.VERTEX_SHADER,vs],[g.FRAGMENT_SHADER,fs]]){
      const sh=g.createShader(kind);g.shaderSource(sh,source);g.compileShader(sh);
      if(!g.getShaderParameter(sh,g.COMPILE_STATUS))throw Error('shader');g.attachShader(program,sh);
    }
    g.linkProgram(program);if(!g.getProgramParameter(program,g.LINK_STATUS))throw Error('link');
    g.useProgram(program);g.enable(g.DEPTH_TEST);
    const buf=g.createBuffer();g.bindBuffer(g.ARRAY_BUFFER,buf);g.bufferData(g.ARRAY_BUFFER,new Float32Array(verts),g.STATIC_DRAW);
    const count=verts.length/10;verts.length=0;canvas.dataset.triangles=String(count/3);
    for(const [name,n,ofs] of [['p',3,0],['n',3,12],['material',4,24]]){
      const at=g.getAttribLocation(program,name);g.enableVertexAttribArray(at);g.vertexAttribPointer(at,n,g.FLOAT,false,40,ofs);
    }
    const scale=g.getUniformLocation(program,'scale'),yaw=g.getUniformLocation(program,'yaw');
    const drawView=(a,x,w,h)=>{
      g.viewport(x,0,w,h);
      const sy=Math.min(.584,.89*w/h);
      g.uniform2f(scale,sy*h/w,sy);g.uniform1f(yaw,-a);g.drawArrays(g.TRIANGLES,0,count);
    };
    gl=g;
    return function(){
      if(canvas.hidden||gl.isContextLost())return;
      const b=canvas.getBoundingClientRect(),ratio=Math.min(window.devicePixelRatio||1,1.75);
      const w=Math.min(1440,Math.max(1,Math.round(b.width*ratio))),h=Math.min(1000,Math.max(1,Math.round(b.height*ratio)));
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      g.viewport(0,0,w,h);g.clearColor(0,0,0,0);g.clear(g.COLOR_BUFFER_BIT|g.DEPTH_BUFFER_BIT);
      if(compare){
        const split=w>>1;
        drawView(view[secondary()].a,0,split,h);drawView(angle,split,w-split,h);
      }else drawView(angle,0,w,h);
    };
  }
  const secondary=()=>current==='back'?'front':'back';
  function show(announce=true){
    const still=fixed||!paint, a=$('#still-a'),b=$('#still-b');
    canvas.hidden=still;$('#stills').hidden=!still;
    if(still){a.src=current+'.webp';a.alt='نمای '+view[current].n+' تندیس آزمایشی';b.hidden=!compare;if(compare){b.src=secondary()+'.webp';b.alt='نمای '+view[secondary()].n+' از همان تندیس';}}
    $('#mode').textContent=still?'نمای ثابت':'مدل سه‌بعدی تعاملی';
    const label=free&&!still?'زاویهٔ آزاد':view[current].n;
    $('#labels').textContent=label+(compare?' و '+view[secondary()].n:'');
    compareButton.setAttribute('aria-pressed',String(compare));
    compareButton.textContent=compare?'بستن مقایسه':'مقایسه با نمای '+view[secondary()].n;
    switchButton.hidden=!paint;switchButton.textContent=still?'مدل سه‌بعدی':'نمای ثابت';switchButton.setAttribute('aria-pressed',String(still));
    buttons.forEach(b=>b.setAttribute('aria-pressed',String(!free&&b.dataset.view===current)));
    if(announce)$('#feedback').textContent=(compare?'مقایسهٔ ':'نمای ')+$('#labels').textContent+(still?' · ثابت':'');
    paint?.();
  }
  buttons.forEach(b=>b.addEventListener('click',()=>{current=b.dataset.view;angle=view[current].a;free=false;show();}));
  compareButton.addEventListener('click',()=>{compare=!compare;if(compare){angle=view[current].a;free=false;}show();});
  switchButton.addEventListener('click',()=>{fixed=!fixed;angle=view[current].a;free=false;show();});
  canvas.addEventListener('pointerdown',e=>{if(fixed||compare||!e.isPrimary||e.button!==0)return;drag={x:e.clientX,a:angle,id:e.pointerId};canvas.setPointerCapture(e.pointerId);});
  canvas.addEventListener('pointermove',e=>{
    if(!drag||drag.id!==e.pointerId||Math.abs(e.clientX-drag.x)<3)return;
    angle=drag.a+(e.clientX-drag.x)*.011;free=true;
    if(!frame)frame=requestAnimationFrame(()=>{frame=0;show(false);});
  });
  for(const event of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(event,()=>{if(drag){drag=null;show();}});
  canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();paint=null;free=false;show();});
  try{if(!fixed)paint=create();}catch{}
  if('ResizeObserver' in window)new ResizeObserver(()=>paint?.()).observe($('#stage'));
  else addEventListener('resize',()=>paint?.(),{passive:true});
  show();
})();
