import test from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {checkLightAshCoverage} from "./light-ash-qc.mjs";
const w=320,h=480;
const fixture=()=>Uint8Array.from({length:w*h*3},(_,i)=>[190,170,135][i%3]);
function recolor(before, effect) {
  const output=before.slice();
  for(let i=0;i<w*h;i++)if(effect(i%w,Math.floor(i/w))){
    output[i*3]-=8;output[i*3+1]+=1;output[i*3+2]+= Math.floor(i/w)>380 ? 19 : 16;
  }
  return output;
}
test("a faint edit or edit isolated to one part cannot satisfy coverage",()=>{
  const s=fixture();
  const faint=Uint8Array.from(s,(value,i)=>value+(i%3===2?3:0));
  assert.equal(checkLightAshCoverage(s,faint,w).passed,false);
  assert.equal(checkLightAshCoverage(s,recolor(s,(_,y)=>y>160&&y<300),w).passed,false);
  assert.equal(checkLightAshCoverage(s,recolor(s,()=>true),w).passed,true);
  const missesTips=checkLightAshCoverage(s,recolor(s,(_,y)=>y<380),w);
  assert.ok(missesTips.zones.every(z=>z.median>=13));
  assert.ok(missesTips.tips.every(t=>!t.passed));
  assert.equal(missesTips.passed,false);
});
test("the pinned 0.3.5 replay leaves all seven other output hashes unchanged",()=>{
  const read=(name)=>JSON.parse(readFileSync(new URL(name,import.meta.url),"utf8"));
  const history=read("qualification.synthetic.v034.json");
  const actual=JSON.parse(execFileSync(process.execPath,[fileURLToPath(new URL("qualification-report.mjs",import.meta.url))],{encoding:"utf8"}));
  assert.deepEqual(actual,read("qualification.synthetic.v035.json"));
  for(const a of actual.rows){
    const old=history.rows.find(b=>b.fixture===a.fixture&&b.palette===a.palette);
    assert.ok(old);
    assert.equal(a.original_rgb_sha256,old.original_rgb_sha256);
    if(a.fixture==="ABC-L07-PORTRAIT-LIGHT"&&a.palette==="ASH"){
      assert.notEqual(a.output_rgb_sha256,old.output_rgb_sha256);
      assert.equal(a.tonal_coverage.passed,true);
      assert.deepEqual(a.tonal_coverage.zones,old.tonal_coverage.zones);
      assert.ok(a.tonal_coverage.tips.every(t=>t.passed));
      // Compare against the exact previous report, not a moving threshold alone.
      for(const [i,tip] of a.tonal_coverage.tips.entries())
        assert.ok(tip.residual<old.tonal_coverage.tips[i].residual);
      assert.equal(a.pixel_isolation.changed_protected,0);
      assert.equal(a.pixel_isolation.changed_outside,0);
      assert.equal(a.added_seam_check.suspicious,0);
    }else assert.equal(a.output_rgb_sha256,old.output_rgb_sha256);
  }
});
