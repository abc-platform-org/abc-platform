/* Candidate for camera frames: resolve thin foreground over two matching
 * exposed skin flanks and recover local opacity in linear light, not by
 * blurring the semantic mask. Pixels without paired evidence stay unchanged. */
const LINEAR=Float32Array.from({length:256},(_,v)=>{
 const x=v/255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;
});
const at=(p,i,j)=>LINEAR[p[4*i+j]];
const dot=(a,b)=>a.reduce((sum,v,j)=>sum+v*b[j],0);
const L=[.2126,.7152,.0722];
const color=(p,i)=>[at(p,i,0),at(p,i,1),at(p,i,2)];
const dist=(a,b)=>Math.hypot(...a.map((v,j)=>v-b[j]));
const axes=[[0,1],[1,1],[1,0],[1,-1]];
export function traceStrand({rgba,width:w,height:h},i,skinSeed,coreSeed,coreAnchor,skinAnchor=-1){
 const x=i%w,y=i/w|0;
 if(x<5||y<5||x>=w-5||y>=h-5||coreAnchor<0)return null;
 const F=color(rgba,coreAnchor),est=skinAnchor<0?null:color(rgba,skinAnchor);
 let best=null;
 for(const [dx,dy] of axes){
  const stride=dx+w*dy,side=dy-w*dx;
  for(const radius of [1,2,3,4,5]){
   const left=i-radius*side,right=i+radius*side;
   if(!skinSeed[left]||!skinSeed[right])continue;
   const U=color(rgba,left),V=color(rgba,right);
   if(dist(U,V)>.067)continue;
   const B=U.map((v,j)=>(v+V[j])/2);
   if(est && dist(B,est)>.12)continue;
   const axis=F.map((v,j)=>v-B[j]),power=dot(axis,axis);
   if(power<.022||Math.abs(dot(axis,L))<.090)continue;
   function fit(p){
    const C=color(rgba,p).map((v,j)=>v-B[j]),alpha=dot(C,axis)/power;
    return [alpha,dist(C,axis.map(v=>v*alpha))];
   }
   const [alpha,error]=fit(i);
   if(alpha<.15||alpha>1.13||error>.038)continue;
   // Follow the local strand in either direction. Require two additional
   // aligned pixels or a connected core, never a solitary skin dot.
   const supports=[-1,1].some(sign=>[1,2].every(d=>{
    const p=i+sign*d*stride;
    if(coreSeed[p])return true;

    const [a,e]=fit(p);return a>=.10&&a<=1.17&&e<=.052;
   }));
   if(!supports)continue;
   const score=error+dist(U,V)*.28+radius*.005;
   if(!best||score<best.score)best={alpha:Math.min(1,alpha),score};
  }
 }
 return best?.alpha??null;
}
