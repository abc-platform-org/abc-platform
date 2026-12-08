/** Deterministic scenes: geometry/alpha written before classifier or recolorer sees RGB. */
export const SCENES = Object.freeze(["STRAIGHT", "CROSSED", "DIM", "WARM_SIMILAR", "MIRRORED", "NO_HAIR"]);
export function makeStrandFixture(scene) {
  if(!SCENES.includes(scene))throw new TypeError("unknown synthetic strand scene");
  const width=80,height=64,n=width*height;
  const alpha=new Uint8Array(n),hardLock=new Uint8Array(n),reviewedRegion=new Uint8Array(n);
  const original=new Uint8Array(n*3),darkPlate=original.slice(),lightPlate=original.slice();
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const i=y*width+x,p=3*i,u=scene==="MIRRORED"?width-1-x:x;
    const visible=y>7&&y<56&&u>6&&u<73;
    const bend=scene==="CROSSED"?Math.sin(y/8)*7:Math.sin(y/14)*3;
    const crossing=scene==="CROSSED"?Math.abs(u-(51-y/3-bend)):Infinity;
    const dist=Math.min(Math.abs(u-(22+y/4+bend)),Math.abs(u-(45-y/9+bend)),crossing);
    const a=visible&&scene!=="NO_HAIR"?(dist<.75?255:dist<1.35?167:dist<1.9?42:0):0;
    alpha[i]=a;
    // Eyebrow band and crop edge are locked even when a strand occludes them.
    hardLock[i]=Number(y>=47&&y<=50||x<=4);
    reviewedRegion[i]=Number(visible);
    const tone=scene==="DIM"?63:scene==="WARM_SIMILAR"?150:112;
    const streak=Math.round(5*Math.sin(y/5));
    const hair=[tone+37+streak,tone+15+streak,tone-14+streak];
    // WARM_SIMILAR contains skin pixels with the exact same RGB as hair.
    const skin=scene==="WARM_SIMILAR"?hair:[tone+49,tone+24,tone+8];
    for(let c=0;c<3;c++){
      const premult=Math.round(hair[c]*a/255);
      darkPlate[p+c]=premult;
      lightPlate[p+c]=premult+255-a;
      original[p+c]=premult+Math.round(skin[c]*(255-a)/255);
    }
  }
  return {scene,width,height,alpha,hardLock,reviewedRegion,original,darkPlate,lightPlate};
}
