/** Engineering admission for the off-route patch candidate.
 * This never authorizes customer release. Independent appearance, consent
 * and physical Safari sit outside pixel scoring and must not be inferred. */
const V=['native','jpeg45','dim28'];
const whole=v=>Number.isSafeInteger(v)&&v>=0;
export function assessPatchReport(report){
 const fail=new Set();
 const rows=report.heldoutStrict;
 if(!Array.isArray(rows)||!rows.length)throw Error('INVALID_HOLDOUT');
 const cases=new Map();
 for(const r of rows){
  if(typeof r.id!=='string'||!r.id||!V.includes(r.variant)||
     !['markedSkin','skinPredictedHair','markedFringe','fringeFound'].every(k=>whole(r[k]))||
     r.skinPredictedHair>r.markedSkin||r.fringeFound>r.markedFringe)
   throw Error('INVALID_SAMPLE_SCORES');
  if(!cases.has(r.id))cases.set(r.id,new Set());
  const used=cases.get(r.id);
  if(used.has(r.variant))throw Error('DUPLICATE_VARIANT');
  used.add(r.variant);
  if(!r.markedSkin||!r.markedFringe)fail.add('INSUFFICIENT_LABELS');
  if(r.skinPredictedHair)fail.add('MARKED_SKIN_PROPOSED_AS_HAIR');
  if(100*r.fringeFound<85*r.markedFringe)fail.add('FRINGE_COVERAGE_BELOW_85_PERCENT');
 }
 if(cases.size<10||[...cases.values()].some(v=>v.size!==V.length))fail.add('INSUFFICIENT_FROZEN_CASES');
 if(report.independentReview!==true)fail.add('NO_INDEPENDENT_REVIEW');
 if(report.physicalIphone!==true)fail.add('NO_PHYSICAL_SAFARI_TEST');
 return Object.freeze({engineeringStatus:fail.size?'REJECTED':'READY_FOR_SEPARATE_RELEASE_REVIEW',
                        reasons:Object.freeze([...fail]),releaseAccepted:false});
}
