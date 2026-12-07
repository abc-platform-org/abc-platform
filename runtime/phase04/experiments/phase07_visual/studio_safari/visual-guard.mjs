/** Check added color seams, distinct from checking that protected pixels did not move. */
export function checkAddedSeams(source, output, opacity, width, height, limit) {
  let suspicious = 0, inspected = 0, max = 0;
  // Measure only transition pairs: original similar colors should not gain a hard chroma edge.
  const warmth=(pixels,index)=>pixels[index*3]-pixels[index*3+2];
  for(let y=1;y<height-1;y++) for(let x=1;x<width-1;x++){
    const i=y*width+x;
    for(const n of [i+1,i+width]){
      if(Math.abs(opacity[i]-opacity[n])<8 || (!opacity[i]&&!opacity[n]))continue;
      let originalDifference=0;
      for(let c=0;c<3;c++)originalDifference+=Math.abs(source[i*3+c]-source[n*3+c]);
      if(originalDifference>18)continue;
      inspected++;
      const seam=Math.abs((warmth(output,i)-warmth(source,i))-(warmth(output,n)-warmth(source,n)));
      max=Math.max(max,seam);
      if(seam>limit)suspicious++;
    }
  }
  return {inspected,suspicious,max,passed:inspected>=50&&suspicious===0};
}
