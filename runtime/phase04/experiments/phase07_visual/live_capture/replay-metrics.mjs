/** Frozen Gray8 label encoding: 48 exposed skin, 96 visible fringe, 144
 * confirmed crown; crown may also carry one of the other two labels.
 * These marks are sampled engineering evidence, not professional truth. */
export function scorePixels(source,output,labels,protectedWrites){
 if(source.length!==labels.length||source.length!==output.length||source.length%4)throw Error('REPLAY_SHAPE_MISMATCH');
 const q={skin:0,skinChanged:0,fringe:0,fringeChanged:0,crown:0,warmCrown:0,lockViolations:protectedWrites};
 for(let i=0;i<labels.length;i+=4){
  const code=labels[i];
  if(code%48||code>240)throw Error('REPLAY_LABEL_UNRECOGNIZED');
  const d=Math.max(Math.abs(output[i]-source[i]),Math.abs(output[i+1]-source[i+1]),Math.abs(output[i+2]-source[i+2]));
  if(code===48||code===192){q.skin++;if(d)q.skinChanged++;}
  if(code===96||code===240){q.fringe++;if(d>=3)q.fringeChanged++;}
  if(code>=144){q.crown++;if(output[i]-output[i+1]>=14&&output[i]-output[i+2]>=26)q.warmCrown++;}
 }
 return q;
}
