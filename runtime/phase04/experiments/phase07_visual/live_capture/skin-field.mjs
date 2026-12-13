/** Judge strand opacity against a local sloped skin background, rather than
 * borrowing the color of whichever single skin pixel happens to be nearest.
 * Automatic one-frame experiment; it has no knowledge of replay labels. */
const Q=Float32Array.from({length:256},(_,v)=>{const x=v/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
const W=[.2126,.7152,.0722];
const rgb=(p,i)=>[Q[p[4*i]],Q[p[4*i+1]],Q[p[4*i+2]]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1],a[2]-b[2]];
const norm=a=>Math.hypot(...a);
const STEP=[[1,0],[1,1],[0,1],[-1,1],[-1,0],[-1,-1],[0,-1],[1,-1]];
const D=[2,4,7,11,15,21];
function fitSkin(samples){
 if(samples.length<8)return null;
 // Weighted least-squares plane with location expressed relative to the
 // target. A plane requires independent samples on more than one ray.
 let a=0,b=0,c=0,d=0,e=0,f=0;
 const v=[[0,0,0],[0,0,0],[0,0,0]];
 for(const [x,y,k,p] of samples){
  a+=k;b+=k*x;c+=k*y;d+=k*x*x;e+=k*x*y;f+=k*y*y;
  for(let j=0;j<3;j++){v[j][0]+=k*p[j];v[j][1]+=k*x*p[j];v[j][2]+=k*y*p[j];}
 }
 const A=d*f-e*e,B=c*e-b*f,C=b*e-c*d,D=a*f-c*c,E=b*c-a*e,F=a*d-b*b;
 const det=a*A+b*B+c*C;
 if(det<.001||a<1.25)return null;
 const q=v.map((t)=>[(A*t[0]+B*t[1]+C*t[2])/det,(B*t[0]+D*t[1]+E*t[2])/det,(C*t[0]+E*t[1]+F*t[2])/det]);
 if(q.some(k=>k[0]<.015||k[0]>.98||Math.abs(k[1])>.35||Math.abs(k[2])>.35))return null;
 const error=samples.reduce((acc,[x,y,k,p])=>acc+k*norm(q.map((v,j)=>v[0]+x*v[1]+y*v[2]-p[j])),0)/a;
 return error<=.048?q.map(v=>v[0]):null;
}
function alphaOf(X,F,B){
 const v=sub(F,B),m=sub(X,B),power=dot(v,v);
 if(power<.024||Math.abs(dot(v,W))<.09)return null;
 const alpha=dot(m,v)/power;
 return [alpha,norm(sub(m,v.map(t=>t*alpha)))];
}
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
export function rebuildContact(frame,base,{restore=false}={}){
 const {width:w,height:h,face,hair,skin,other,rgba}=frame;
 const n=w*h,alpha=new Float32Array(base.alpha),lock=new Uint8Array(base.lock),foreground=new Int32Array(base.foreground);
 const field=new Float32Array(n).fill(-1),refs=new Int32Array(n).fill(-1);
 const startX=Math.max(0,Math.floor(face.x-.23*face.width)),endX=Math.min(w,Math.ceil(face.x+1.23*face.width));
 const startY=Math.max(0,Math.floor(face.y-.25*face.height)),endY=Math.min(h,Math.ceil(face.y+.42*face.height));
 let softness=0,clearSkin=0,restored=0,supported=0;
 for(let y=startY;y<endY;y++)for(let x=startX;x<endX;x++){
  const i=y*w+x;
  // Reliable skin is a zero-alpha witness for neighboring trace geometry.
  if(skin[i]>=.83&&hair[i]<.19){field[i]=0;continue;}
  if(lock[i]||hair[i]<.10||skin[i]<.11||other[i]>.58)continue;
  const X=rgb(rgba,i),samples=[];let anchor=-1,best=Infinity,ray=0;
  for(const [dx,dy] of STEP){
   let vote=false;
   for(const step of D){
    const xx=x+dx*step,yy=y+dy*step,p=yy*w+xx;
    if(xx<0||xx>=w||yy<0||yy>=h)break;
    if(skin[p]>=.72&&hair[p]<.24){
     const k=1/(1+.16*step);
     samples.push([dx*step/21,dy*step/21,k,rgb(rgba,p)]);vote=true;
    }
    if(base.alpha[p]>=.96&&hair[p]>=.79&&skin[p]<=.14&&other[p]<.38){
     const F=rgb(rgba,p),d=step+10*norm(sub(F,X));
     if(d<best){anchor=p;best=d;}
    }
   }
   if(vote)ray++;
  }
  if(anchor<0||ray<3)continue;
  const B=fitSkin(samples);if(!B)continue;
  const r=alphaOf(X,rgb(rgba,anchor),B);
  if(!r)continue;
  const [a,e]=r;
  if(a<-.075||a>1.1||e>.036)continue;
  supported++;
  field[i]=clamp(a,0,1);refs[i]=anchor;
  if(a<.10&&skin[i]>.21&&base.alpha[i]>0){alpha[i]=0;foreground[i]=-1;clearSkin++;}
  else if(a<base.alpha[i]-.11&&a>.10){alpha[i]=a;foreground[i]=anchor;softness++;}
 }
 if(restore){
  for(let y=startY+2;y<endY-2;y++)for(let x=startX+2;x<endX-2;x++){
   const i=y*w+x,a=field[i];
   if(lock[i]||alpha[i]>.08||a<.21||a>.94||hair[i]<.28||skin[i]>.59)continue;
   // Two axial neighbors must also show the same positive residual. The
   // two perpendicular neighbors must have credible underlying skin.
   for(const [u,v] of STEP.slice(0,4)){
    const j=u+v*w,s=v-u*w;
    if(field[i+j]>.15&&field[i-j]>.15&&field[i+2*s]>=0&&field[i+2*s]<.12&&field[i-2*s]>=0&&field[i-2*s]<.12){
     alpha[i]=a;foreground[i]=refs[i];restored++;break;
    }
   }
  }
 }
 field.fill(0);refs.fill(0);
 return {...base,alpha,foreground,lock,fieldStats:{softness,clearSkin,restored,supported}};
}
