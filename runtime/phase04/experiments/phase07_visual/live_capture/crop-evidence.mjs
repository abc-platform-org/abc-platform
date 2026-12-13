/** Second-scale diagnostic only. Reuse the pinned on-device segmentation
 * within a face-anchored crop without adding a model, API, or second photo. */
export function faceCrop(frame){
 const {width:w,height:h,face:f}=frame;
 const x=Math.max(0,Math.floor(f.x-.58*f.width)),y=Math.max(0,Math.floor(f.y-.86*f.height));
 const right=Math.min(w,Math.ceil(f.x+1.58*f.width)),bottom=Math.min(h,Math.ceil(f.y+1.12*f.height));
 const width=right-x,height=bottom-y;
 if(width<96||height<96||width*height>.83*w*h)return null;
 const rgba=new Uint8ClampedArray(4*width*height);
 for(let row=0;row<height;row++){
  const i=4*((y+row)*w+x);rgba.set(frame.rgba.subarray(i,i+4*width),4*row*width);
 }
 return {x,y,width,height,rgba};
}
export function fuseCrop(frame,crop,local,lock){
 const {width:w,face:f}=frame;
 const hair=new Float32Array(frame.hair),skin=new Float32Array(frame.skin),other=new Float32Array(frame.other);
 // Keep detector-crop border seams and the original lock out of the experiment.
 const safe=8;
 for(let y=safe;y<crop.height-safe;y++)for(let x=safe;x<crop.width-safe;x++){
  const i=(y+crop.y)*w+x+crop.x,j=y*crop.width+x;
  if(lock[i])continue;
  const inForehead=y+crop.y>=f.y-.32*f.height&&y+crop.y<=f.y+.32*f.height;
  const was=hair[i],fine=local.hair[j],s=local.skin[j];
  if(s>.74&&fine<.23){skin[i]=Math.max(skin[i],s);hair[i]=Math.min(was,fine);}
  // Never promote a pixel on the strength of one crop alone.
  else if(fine>.64&&was>.24&&s<.20&&skin[i]<.28){
   hair[i]=Math.max(was,(inForehead?.42:.30)*was+(inForehead?.58:.70)*fine);
   other[i]=Math.min(other[i],Math.max(.22,local.other[j]));
  }
 }
 return {...frame,hair,skin,other};
}
