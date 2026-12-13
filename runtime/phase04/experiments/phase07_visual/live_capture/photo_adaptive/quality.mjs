/** Local diagnostic admission only. Passing this function cannot promote
 * a candidate, infer independent consent, or mark an iPhone run complete. */
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
const int=n=>Number.isSafeInteger(n)&&n>=0;
const sha=b=>createHash('sha256').update(b).digest('hex');
const FROZEN='0ac45b3f13b211b5fbb3b0f4c1c016f6839e833f1df0d76dc787c3551bf6e1cf';
const RULES=Object.freeze({strandMinPercent:85,skinMaxWrites:0,warmMaxRemaining:0});
const arms=['baseline','conservative','balanced'];

export function evaluateDevelopment(frozenManifestBytes,report){
 if(sha(frozenManifestBytes)!==FROZEN)throw Error('UNREGISTERED_DEVELOPMENT_COHORT');
 const expected=JSON.parse(frozenManifestBytes);
 if(report.id!=='ABC-L07-PHOTO-ADAPTIVE-10'||report.renderer!=='UNCHANGED_ASH_BROWN'||
    report.inputSha256!==sha(frozenManifestBytes)||report.networkRequests!==0||
    ['releaseAccepted','independentReview','physicalIphone','routedInStudio'].some(k=>report[k]!==false))
   throw Error('UNBOUND_OR_NONLOCAL_DEVELOPMENT_REPORT');
 if(!Array.isArray(report.results)||report.results.length!==expected.cases.length)
   throw Error('INCOMPLETE_ROWS');
 const rows=new Map();
 for(const r of report.results){
  if(rows.has(r.id))throw Error('DUPLICATE_RESULT_ID');
  rows.set(r.id,r);
 }
 const summary={};
 for(const name of arms){
  const findings=[];
  for(const c of expected.cases){
   const r=rows.get(c.id);
   if(!r||r.expected!==c.expected||
      [0,24,48,72,96,144].some(k=>!int(c.labels[k])||r.labels?.[k]!==c.labels[k]))
    throw Error('UNBOUND_CASE_OR_DENOMINATOR');
   const e=[];
   if(c.expected==='withhold'){
    if(r.status!=='RETAKE_REQUIRED'||arms.some(a=>a in r))e.push('NEGATIVE_RENDERED');
   }else if(c.expected==='portrait'&&r.status==='RETAKE_REQUIRED'){
    if(arms.some(a=>a in r))throw Error('WITHHOLD_CANNOT_HAVE_PIXELS');
    e.push('EXPECTED_PORTRAIT_NOT_RENDERED');
   }else if(c.expected==='portrait'&&r.status==='REPLAYED'){
    const v=r[name];
    if(!v||['skin','skinChanged','strand','strandChanged','crown','sourceWarm','warmRemaining',
      'mixed','mixedChanged','protectedWrites'].some(k=>!int(v[k]))||
      [v.skin,v.strand,v.crown,v.mixed].some((n,k)=>n!==c.labels[[48,96,144,72][k]])||
      v.skinChanged>v.skin||v.strandChanged>v.strand||v.mixedChanged>v.mixed||
      v.sourceWarm>v.crown||v.warmRemaining>v.sourceWarm)
     throw Error('INVALID_PIXEL_COUNTS');
    if(!v.skin||!v.strand||!v.crown)e.push('NO_DETERMINATE_COVERAGE');
    if(v.skinChanged>RULES.skinMaxWrites)e.push('SKIN_CHANGED');
    if(v.protectedWrites!==0)e.push('LOCKED_SOURCE_CHANGED');
    if(100*v.strandChanged<RULES.strandMinPercent*v.strand)e.push('STRANDS_BELOW_85_PERCENT');
    if(v.warmRemaining>RULES.warmMaxRemaining)e.push('WARM_RESIDUAL_ON_MARKED_HAIR');
   }else throw Error('INVALID_CASE_STATE');
   findings.push({id:c.id,status:r.status,reasons:e});
  }
  summary[name]={status:findings.some(r=>r.reasons.length)?'REJECTED':'DEVELOPMENT_ONLY_PASS',findings};
 }
 return {id:'ABC-L07-DEVELOPMENT-QUALITY-10',inputSha256:report.inputSha256,rules:RULES,
  summary,releaseAccepted:false,independentReview:'NOT_EVALUATED',physicalIphone:'NOT_EVALUATED'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [manifest,report]=process.argv.slice(2);
 if(!manifest||!report)throw Error('Supply exact frozen inputs and their replay report');
 console.log(JSON.stringify(evaluateDevelopment(readFileSync(manifest),JSON.parse(readFileSync(report))),null,2));
}
