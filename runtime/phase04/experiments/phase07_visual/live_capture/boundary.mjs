/** ABC-L07 boundary candidate. Pure raster refinement of the private preview.
 * Lab only: classifier scores are not ground-truth skin labels.
 * The skin veto never opens; the method tests color mixing before modifying
 * an existing tight hair/skin transition or extending a colored crown edge. */
const Q=Float32Array.from({length:256},(_,i)=>{const x=i/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
const W=[.2126,.7152,.0722];
const y=(r,g,b)=>W[0]*r+W[1]*g+W[2]*b;
const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
const read=(p,i)=>[Q[p[i*4]],Q[p[i*4+1]],Q[p[i*4+2]]];
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);
const dirs=[[-1,0],[1,0],[0,-1],[0,1]];
const dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
const sub=(a,b)=>a.map((v,i)=>v-b[i]);
function nearest(mask,w,h,limit){
 const n=w*h,ref=new Int32Array(n).fill(-1),depth=new Uint8Array(n).fill(255),q=new Int32Array(n);
 let tail=0;
 for(let i=0;i<n;i++)if(mask[i]){ref[i]=i;depth[i]=0;q[tail++]=i;}
 for(let j=0;j<tail;j++){
  const i=q[j];if(depth[i]>=limit)continue;
  const x=i%w,v=i/w|0;
  for(const [dx,dy] of dirs){
   const xx=x+dx,yy=v+dy,k=yy*w+xx;
   if(xx<0||xx>=w||yy<0||yy>=h||ref[k]>=0)continue;
   ref[k]=ref[i];depth[k]=depth[i]+1;q[tail++]=k;
  }
 }
 return {ref,depth};
}
function fit(X,F,B){
 const d=sub(F,B),m=sub(X,B),D=dot(d,d);
 if(D<.021||Math.abs(dot(d,W))<.072)return null;
 const a=dot(m,d)/D;
 return [a,dist(m,d.map(v=>v*a))];
}
function family(a,b){
 // Compare chromaticity and intensity separately: scalp highlights may have
 // higher intensity, but beige background with similar brightness must not
 // be made opaque solely because it touches hair.
 const A=a.reduce((x,v)=>x+v,0),B=b.reduce((x,v)=>x+v,0);
 if(Math.min(A,B)<.040||Math.max(A/B,B/A)>2.15)return false;
 return dist(a.map(v=>v/A),b.map(v=>v/B))<.105;
}
export function refineBoundary({rgba,width:w,height:h,hair,skin,other,face},base){
 const n=w*h;
 const hardSkin=new Uint8Array(n),fg=new Uint8Array(n);
 const alpha=new Float32Array(base.alpha),foreground=new Int32Array(base.foreground),lock=new Uint8Array(base.lock);
 const skinRadius=clamp(Math.round(.085*face.height),9,23);
 const rootRadius=clamp(Math.round(.065*face.width),6,17);
 for(let i=0;i<n;i++){
  if(skin[i]>=.78&&hair[i]<.22)hardSkin[i]=1;
  if(!lock[i]&&base.alpha[i]>=.97&&hair[i]>=.82&&skin[i]<.12&&other[i]<.25)fg[i]=1;
 }
 const S=nearest(hardSkin,w,h,skinRadius),F=nearest(fg,w,h,rootRadius);
 let softened=0,recovered=0,removed=0;
 for(let i=0;i<n;i++){
  if(lock[i]||F.ref[i]<0||F.depth[i]===0)continue;
  const x=i%w,v=i/w|0;
  if(x<face.x-.85*face.width||x>face.x+1.85*face.width||
      v<face.y-1.22*face.height||v>face.y+.48*face.height)continue;
  const X=read(rgba,i),f=read(rgba,F.ref[i]);
  if(S.ref[i]>=0){
   if(alpha[i]<=0)continue; // No painted-area expansion through the contact belt.
   const b=read(rgba,S.ref[i]),mix=fit(X,f,b);
   if(!mix)continue;
   const [a,e]=mix;
   if(e<=.030&&a<.095&&skin[i]>.23){
    alpha[i]=0;foreground[i]=-1;removed++;
   }else if(a>.095&&a<.90&&e<=.043&&alpha[i]>a+.095){
    alpha[i]=a;foreground[i]=F.ref[i];softened++;
   }
  }else if(alpha[i]<.93&&v<face.y+.095*face.height&&
           hair[i]>=.20&&skin[i]<.145&&other[i]<.66&&family(X,f)){
   const local=dirs.reduce((z,[dx,dy])=>{
    const xx=x+dx,vv=v+dy;
    return z+(xx>=0&&xx<w&&vv>=0&&vv<h&&
      (base.alpha[vv*w+xx]>.58||hair[vv*w+xx]>.39));
   },0);
   if(local>=2){
    alpha[i]=Math.max(alpha[i],clamp(.94-F.depth[i]/(rootRadius*4),.60,.94));
    foreground[i]=i;recovered++;
   }
  }
 }
 return {...base,lock,alpha,foreground,refined:{softened,recovered,removed}};
}
