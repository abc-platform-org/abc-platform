import test from "node:test";
import assert from "node:assert/strict";
import {checkAddedSeams} from "./visual-guard.mjs";
import {auditOutput} from "../live_device/engine.mjs";

function frame(makeAlpha){
  const w=80,h=80,source=new Uint8Array(w*h*3).fill(100);
  const output=new Uint8Array(source), opacity=new Uint8Array(w*h), locks=new Uint8Array(w*h);
  const editable=new Uint8Array(w*h);
  for(let y=1;y<h-1;y++) for(let x=1;x<w-1;x++){
    const i=y*w+x,a=makeAlpha(x,y);
    opacity[i]=a;editable[i]=a>0;
    output[3*i]+=Math.round(30*a/255);
  }
  return {source,output,opacity,editable,locks,w,h};
}
test("a block recolor passes byte isolation but is withheld by seam QA",()=>{
  const f=frame(x=>x>=39&&x<=62 ? 255 : 0);
  assert.equal(auditOutput(f.source,f.output,f.editable,f.locks).passed,true);
  const risk=checkAddedSeams(f.source,f.output,f.opacity,f.w,f.h,8);
  assert.equal(risk.passed,false);
  assert.ok(risk.suspicious>100);
});
test("a graded recolor passes seam QA instead of hiding all color difference",()=>{
  const f=frame((x,y)=>Math.max(0,Math.min(255,(x-8)*18,(71-x)*18,(y-4)*18,(75-y)*18)));
  const risk=checkAddedSeams(f.source,f.output,f.opacity,f.w,f.h,8);
  assert.equal(risk.passed,true);
  assert.ok(risk.max>0);
});
