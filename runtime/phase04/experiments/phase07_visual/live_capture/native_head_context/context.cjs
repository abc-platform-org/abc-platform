/* Frozen geometry for two views from one exposure; no label-driven crops.
 * Keep integer source coordinates to avoid any round-trip resampling of RGB. */
function views(face,w,h){
 const bound=(a,l,r)=>Math.min(r,Math.max(l,a));
 const cx=face.x+face.width/2;
 function crop(wide,tall,above){
  const width=bound(Math.ceil(wide*face.width),1,w),height=bound(Math.ceil(tall*face.height),1,h);
  const x=bound(Math.round(cx-width/2),0,w-width);
  const y=bound(Math.round(face.y-above*face.height),0,h-height);
  return {x,y,width,height};
 }
 return {head:crop(2.7,2.6,1.2),forehead:crop(1.75,1.5,.65)};
}
function projected(mode,head,detail,base,w,h){
 // Outside the fixed detail view, preserve the original field.
 const p=new Float32Array(base);
 const B=detail.box,H=head.box;
 for(let y=B.y;y<B.y+B.height;y++)for(let x=B.x;x<B.x+B.width;x++){
  if(x<H.x||x>=H.x+H.width||y<H.y||y>=H.y+H.height)continue;
  const i=y*w+x,d=(y-B.y)*B.width+x-B.x,q=(y-H.y)*H.width+x-H.x;
  p[i]=mode==='headOnly'?head.values[q]:Math.sqrt(head.values[q]*detail.values[d]);
 }
 return p;
}
module.exports={views,projected};
