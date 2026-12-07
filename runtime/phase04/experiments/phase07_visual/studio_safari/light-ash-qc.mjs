/** Six visually reviewed hair-core checkpoints on the single pinned light fixture. */
const LIGHT_ASH_ZONES=[
  ["root_left",126,82],["root_right",196,82],
  ["shaft_left",64,230],["shaft_right",250,230],
  ["ends_left",71,353],["ends_right",246,352]
];
// Unlike the lower-length checkpoints above, these patches sample the actual tips.
// The six core checks could all pass while crown and temple ribbons went warm.
const LIGHT_ASH_CONTOUR=[
  ["crown_left",145,60,10,22,28],["crown_right",208,69,7,23,18],
  ["near_part_left",152,76,10,23,29],
  ["temple_left",93,107,19,26,45],["temple_right",240,121,14,26,36],
  ["side_left",42,240,10,29,29],["side_right",257,172,8,40,21],
  ["lower_side_right",268,226,6,41,16]
];
const LIGHT_ASH_TIPS=[
  ["terminal_left",85,399,16,29,44],
  ["terminal_right",225,398,19,31,45],
  ["terminal_right_warm_lock",235,393,21,34,44]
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
  const measurePatch=([name,x,y,minDelta,maxWarmth,minClear])=>{
    const deltas=[],remaining=[];
    let clear=0,maxDrift=0;
    for(let b=y-3;b<=y+3;b++)for(let a=x-3;a<=x+3;a++){
      const i=3*(b*width+a);
      const delta=warmth(before,i)-warmth(after,i);
      deltas.push(delta);
      remaining.push(warmth(after,i));
      if(delta>=Math.min(9,minDelta))clear++;
      maxDrift=Math.max(maxDrift,Math.abs(luma(after,i)-luma(before,i)));
    }
    deltas.sort((a,b)=>a-b);
    remaining.sort((a,b)=>a-b);
    const median=deltas[24],residual=remaining[24];
    return {name,median,residual,clear,luminance_drift:Number(maxDrift.toFixed(2)),
      passed:median>=minDelta&&median<=32&&residual<=maxWarmth&&clear>=minClear&&maxDrift<=2.5};
  };
  const tips=LIGHT_ASH_TIPS.map(measurePatch), contour=LIGHT_ASH_CONTOUR.map(measurePatch);
  return {zones,tips,contour,spread,passed:[...tips,...contour].every(t=>t.passed)&&spread<=11&&zones.every(z=>
    z.median>=13&&z.median<=31&&z.clear>=103&&z.luminance_drift<=2.5)};
}
