/** Secondary subtractive check for false-opaque hair at the forehead/temple.
 * A low semantic skin value is not sufficient evidence to recolor. Restrict
 * veto to neighborhoods with matched *observed* skin on multiple rays and
 * visibly distinct high-confidence hair nearby. Never add opacity. */
const directions=[[-1,-1],[0,-1],[1,-1],[-1,0],[1,0],[-1,1],[0,1],[1,1]];
const distance=(rgba,i,j)=>Math.hypot(
 rgba[4*i]-rgba[4*j],rgba[4*i+1]-rgba[4*j+1],rgba[4*i+2]-rgba[4*j+2]);
export function vetoSkinLookalikes({rgba,width:w,height:h,skin,hair,face},m){
 const alpha=new Float32Array(m.alpha),foreground=new Int32Array(m.foreground),lock=new Uint8Array(m.lock);
 const radius=Math.max(5,Math.min(20,Math.round(face.width*.12)));
 let vetoed=0;
 for(let i=0;i<alpha.length;i++){
  if(alpha[i]<=0||lock[i])continue;
  const x=i%w,y=i/w|0;
  if(x<face.x-.12*face.width||x>face.x+1.12*face.width||
     y<face.y-.18*face.height||y>face.y+.52*face.height)continue;
  let skinMatches=0,skinMin=Infinity,hairMin=Infinity;
  for(const [dx,dy] of directions){
   let seenSkin=false,seenHair=false;
   for(let d=2;d<=radius;d++){
    const xx=x+dx*d,yy=y+dy*d,k=yy*w+xx;
    if(xx<0||yy<0||xx>=w||yy>=h)break;
    if(!seenSkin&&skin[k]>=.74&&hair[k]<.27){
     const delta=distance(rgba,i,k);
     if(delta<=24)skinMatches++;
     skinMin=Math.min(delta,skinMin);
     seenSkin=true;
    }
    if(!seenHair&&d>=5&&m.alpha[k]===1&&hair[k]>=.80&&skin[k]<.15){
     hairMin=Math.min(distance(rgba,i,k),hairMin);seenHair=true;
    }
    if(seenHair&&seenSkin)break;
   }
  }
  if(skinMatches>=2&&Number.isFinite(hairMin)&&skinMin+12<hairMin){
   alpha[i]=0;foreground[i]=-1;lock[i]=1;vetoed++;
  }
 }
 // Any translucent candidate anchored to a newly protected source is
 // suppressed as well. Do not substitute a different source color.
 for(let i=0;i<alpha.length;i++)if(alpha[i]>0&&lock[foreground[i]]){
  alpha[i]=0;foreground[i]=-1;vetoed++;
 }
 return {...m,alpha,foreground,lock,vetoed};
}
