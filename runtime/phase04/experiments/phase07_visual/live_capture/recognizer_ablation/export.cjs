/* Instrument the pinned offline build, without changing its product bundle.
 * Only the two individual scalp confidence maps reach the local scorer. */
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const [html,manifest,out]=process.argv.slice(2);
assert(html&&manifest&&out,'Expected private HTML, frozen manifest and a local output directory');
function replaceOnce(s,key,edit){
 assert.equal(s.split(key).length,2,'Pinned hook changed');
 return s.replace(key,edit);
}
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'abc-ablation-'));
try{
 const allowed=JSON.parse(fs.readFileSync(path.join(__dirname,'../strand_segment/sources.v24.json'))).cases;
 const m=JSON.parse(fs.readFileSync(manifest));
 assert.deepEqual(m.cases,allowed.map(({id,source,sha256})=>({id,source,sha256})));
 const a=path.join(tmp,'local.html'),b=path.join(tmp,'export.cjs');
 const production=fs.readFileSync(html,'utf8');
 fs.writeFileSync(a,replaceOnce(production,'return {hair:x,skin:s,other,face:box};',
  'return {hair:x,skin:s,other,face:box,binary:a[1].slice(),multiclass:b[1].slice()};'));
 let bridge=fs.readFileSync(path.join(__dirname,'../segment_anything/export-evidence.cjs'),'utf8');
 bridge=replaceOnce(bridge,"return {status:'FROZEN_FIELDS'",`
  // Replace only the hair field; keep face and semantic-skin rules unchanged.
  const solo={};
  for(const source of ['binary','multiclass']){
    let variant;
    try{
     variant=ABCMatte.buildMatte({...frame,...fields,hair:fields[source],strands:true});
     solo[source]={alpha:pack(variant.alpha),lock:pack(variant.lock,1)};
    }catch(e){solo[source]={reason:e.message};}
    finally{ABCMatte.disposeMatte(variant);}
  }
  return {status:'FROZEN_FIELDS'`);
 bridge=replaceOnce(bridge,'hair:pack(fields.hair),','solo,binary:pack(fields.binary),multiclass:pack(fields.multiclass),hair:pack(fields.hair),');
 bridge=replaceOnce(bridge,"['hair','skin','other']","['hair','skin','other','binary','multiclass']");
 fs.writeFileSync(b,bridge);
 const r=spawnSync(process.execPath,[b,a,manifest,out],{stdio:'inherit'});
 if(r.error)throw r.error;
 assert.equal(r.status,0,'Offline field export failed');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
