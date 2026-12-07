import assert from "node:assert/strict";
import test from "node:test";
import {makeRehearsal} from "./session.mjs";

const fixtures = {ok:{width:1,height:1}, bad:{width:1,height:1}};
function runtime(opts={}) {
  let display=null, readBytes, outBytes;
  const unit=makeRehearsal({
    fixtures, makeFile:x=>new File([[1,2,3]],"synthetic.rgb"),
    read:async()=>readBytes=Uint8Array.of(1,2,3),
    compute:item=>{
      outBytes=Uint8Array.of(2,2,3);
      return item===fixtures.ok?{status:"REVIEW_ONLY",pixels:outBytes,editable:Uint8Array.of(1),
        audit:{passed:true,changed_outside:0,changed_protected:0}}
        :{status:"UNAVAILABLE",pixels:null};
    },
    draw:out=>{display=out;},clear:()=>{display=null;return true;},
    ...opts,
  });
  return {unit,snapshot:()=>({display,readBytes,outBytes})};
}

test("good synthetic preview is visible, then input, output and display are cleared",async()=>{
  const {unit,snapshot}=runtime();
  const s=await unit.run("ok");
  assert.equal(s.status,"PAINTED_SYNTHETIC");
  assert.deepEqual(Object.keys(s),["status","outside","protected"]);
  const bytes=snapshot();
  assert.ok(bytes.display && unit.hasActive());
  const result=unit.purge();
  assert.deepEqual(result,{working_input_zero:true,working_output_zero:true,
    synthetic_file_reference_released:true,display_cleared:true,active_after:false});
  assert.ok(bytes.readBytes.every(x=>x===0)&&bytes.outBytes.every(x=>x===0));
  assert.equal(snapshot().display,null);
});

test("blocked or invalid input cannot preserve an earlier preview",async()=>{
  const {unit,snapshot}=runtime();
  await unit.run("ok");
  assert.equal((await unit.run("bad")).status,"BLOCKED_NO_OUTPUT");
  assert.equal(snapshot().display,null);
  assert.equal(unit.hasActive(),false);
  assert.equal((await unit.run(new File(["real"],"photo.jpg"))).status,"UNKNOWN_FIXTURE");
});

test("late read after purge is wiped without resetting a later session",async()=>{
  let resolve;
  const delayed=new Promise(done=>{resolve=done;});
  let calls=0;
  const {unit,snapshot}=runtime({read:()=>calls++?Promise.resolve(Uint8Array.of(5,6,7)):delayed});
  const old=unit.run("ok");
  unit.purge();
  assert.equal((await unit.run("ok")).status,"PAINTED_SYNTHETIC");
  const next=snapshot().display,last=Uint8Array.of(1,2,3);
  resolve(last);
  assert.equal((await old).status,"STALE_DROPPED");
  assert.deepEqual([...last],[0,0,0]);
  assert.equal(snapshot().display,next);
  assert.ok(unit.hasActive());
});

test("late compute cannot paint and its buffers are wiped after purge",async()=>{
  let finish,started;
  const computeRan=new Promise(done=>{started=done;});
  const delayed=new Promise(done=>{finish=done;});
  const {unit,snapshot}=runtime({compute:()=>{started();return delayed;}});
  const old=unit.run("ok");
  await computeRan;
  unit.purge();
  const stale=Uint8Array.of(6,5,4), mask=Uint8Array.of(1);
  finish({status:"REVIEW_ONLY",pixels:stale,editable:mask,audit:{passed:true}});
  assert.equal((await old).status,"STALE_DROPPED");
  assert.deepEqual([...stale,...mask],[0,0,0,0]);
  assert.equal(snapshot().display,null);
  assert.equal(unit.hasActive(),false);
});
