/** Six visually reviewed hair-core checkpoints on the single pinned light fixture. */
const LIGHT_ASH_ZONES=[
  ["root_left",126,82],["root_right",196,82],
  ["shaft_left",64,230],["shaft_right",250,230],
  ["ends_left",71,353],["ends_right",246,352]
];
// Unlike the lower-length checkpoints above, these patches sample the actual tips.
const LIGHT_ASH_TIPS=[
  ["terminal_left",85,399,11,34,33],
  ["terminal_right",225,398,15,35,42],
  ["terminal_right_warm_lock",235,393,19,34,44]
];
export function checkLightAshCoverage(before,after,width) {
  function warmth(bytes,i){return (bytes[i]+bytes[i+1])/2-bytes[i+2];}
  function luma(bytes,i){return .30*bytes[i]+.59*bytes[i+1]+.11*bytes[i+2];}
  const zones=LIGHT_ASH_ZONES.map(([name,x,y])=>{
    const deltas=[];
    let luminanceDrift=0, clear=0;
    for(let b=y-5;b<=y+5;b++)for(let a=x-5;a<=x+5;a++){
      const i=3*(b*width+a);
      const delta=warmth(before,i)-warmth(after,i);
      deltas.push(delta);
      if(delta>=10)clear++;
      luminanceDrift=Math.max(luminanceDrift,Math.abs(luma(after,i)-luma(before,i)));
    }
    deltas.sort((a,b)=>a-b);
    return {name,median:deltas[60],clear,luminance_drift:Number(luminanceDrift.toFixed(2))};
  });
  const medians=zones.map(z=>z.median);
  const spread=Math.max(...medians)-Math.min(...medians);
  const tips=LIGHT_ASH_TIPS.map(([name,x,y,minDelta,maxWarmth,minClear])=>{
    const deltas=[],remaining=[];
    let clear=0,maxDrift=0;
    for(let b=y-3;b<=y+3;b++)for(let a=x-3;a<=x+3;a++){
      const i=3*(b*width+a);
      const delta=warmth(before,i)-warmth(after,i);
      deltas.push(delta);
      remaining.push(warmth(after,i));
      if(delta>=9)clear++;
      maxDrift=Math.max(maxDrift,Math.abs(luma(after,i)-luma(before,i)));
    }
    deltas.sort((a,b)=>a-b);
    remaining.sort((a,b)=>a-b);
    const median=deltas[24],residual=remaining[24];
    return {name,median,residual,clear,luminance_drift:Number(maxDrift.toFixed(2)),
      passed:median>=minDelta&&median<=25&&residual<=maxWarmth&&clear>=minClear&&maxDrift<=2.5};
  });
  return {zones,tips,spread,passed:tips.every(t=>t.passed)&&spread<=7&&zones.every(z=>
    z.median>=13&&z.median<=22&&z.clear>=103&&z.luminance_drift<=2.5)};
}
