/* Replay the frozen v26 challenger on this separate cohort. Redirect only the
 * admitted data manifest in a temporary script; never modify its inference. */
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const assert=require('node:assert/strict'),{spawnSync}=require('node:child_process');
const src=path.resolve(__dirname,'../native_head_context');
const tmp=fs.mkdtempSync(path.join(os.tmpdir(),'abc-independent-'));
try{
 const original=fs.readFileSync(path.join(src,'export.cjs'),'utf8');
 const replacements=[
  ["'./context.cjs'",JSON.stringify(path.join(src,'context.cjs'))],
  ["path.join(__dirname,'../strand_segment/sources.v24.json')",JSON.stringify(path.join(__dirname,'sources.v28.json'))],
  ["path.join(__dirname,'../segment_anything/export-evidence.cjs')",JSON.stringify(path.resolve(src,'../segment_anything/export-evidence.cjs'))],
 ];
 let script=original;
 for(const [before,after] of replacements){
  assert.equal(script.split(before).length,2,'FROZEN_V26_ENTRYPOINT_CHANGED');
  script=script.replace(before,()=>after);
 }
 const dest=path.join(tmp,'frozen.cjs');fs.writeFileSync(dest,script);
 const r=spawnSync(process.execPath,[dest,...process.argv.slice(2)],{stdio:'inherit'});
 if(r.error)throw r.error;
 assert.equal(r.status,0,'Independent browser replay did not complete');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
