import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createContext,Script} from "node:vm";
import {webcrypto} from "node:crypto";
import test from "node:test";

const path=process.env.ABC_QUAL_HTML;
if(!path)throw new Error("Set ABC_QUAL_HTML to the exact generated HTML");
const html=readFileSync(path,"utf8");
const payload=JSON.parse(html.match(/id="data">([\s\S]*?)<\/script>/)[1]);
const code=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const engine=new Script(code+"\nDeviceQualification;").runInContext(createContext({
  crypto:webcrypto,TextEncoder,TextDecoder,performance,Uint8Array,atob
}));
const guards={
  node_result_is_not_safari:true,
  expected:["NO_REVIEW_portrait-fixture","NO_REVIEW_light","TAMPERED_REVIEW","WRONG_FRAME","PROTECTED_OUTPUT",
    "CONSENT_WITHDRAWN","STALE_RECEIPT","NO_REVIEW_curl","NO_REVIEW_fringe"]
};
test("exact device bundle runs all nine gates against one reviewed and four unreviewed proposals",async()=>{
  const {report,visual}=await engine.run(payload,()=>true);
  assert.equal(report.technical_result,"SYNTHETIC_DEVICE_CHECKS_PASS",JSON.stringify(report.rows));
  assert.equal(report.rows.map(r=>r.key).join("|"),guards.expected.join("|"));
  assert.ok(report.rows.every(r=>r.pass));
  assert.equal(report.reference_inference_executed_on_device,false);
  assert.equal(report.phase_07_accepted,false);
  assert.ok(visual&&visual.after.some((b,i)=>b!==visual.before[i]));
  assert.doesNotMatch(html,/<input[^>]+type=["']file|<script[^>]+src=|<link[^>]+href=|fetch\(|getUserMedia|localStorage/);
  engine.zero([visual.before,visual.after]);
  assert.ok(visual.before.every(b=>b===0)&&visual.after.every(b=>b===0));
});
test("denied or interrupted local runs return no preview",async()=>{
  await assert.rejects(engine.run(payload,()=>false),/OFFLINE_REQUIRED/);
  let checks=0;
  await assert.rejects(engine.run(payload,()=>++checks<4),/LOCAL_RUN_STOPPED/);
});

test("mobile UI gates online clicks, displays same-frame output and clears it at reconnect",async()=>{
  class Button extends EventTarget{
    constructor(){super();this.hidden=false;this.disabled=false;this.dataset={};this.children=[];}
    setAttribute(name,value){this[name]=value;}
    append(node){this.children.push(node);}
    replaceChildren(){this.children=[];}
    getContext(){return {createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),putImageData:()=>{}};}
  }
  const nodes={};
  const doc=new EventTarget(),win=new EventTarget(),nav={onLine:true};
  doc.hidden=false;doc.getElementById=id=>nodes[id]??=new Button();doc.createElement=()=>new Button();
  doc.getElementById("data").textContent=JSON.stringify(payload);
  Object.assign(win,{isSecureContext:true,innerWidth:440,innerHeight:836});
  new Script(code).runInContext(createContext({
    crypto:webcrypto,TextEncoder,TextDecoder,performance,Uint8Array,Uint8ClampedArray,atob,
    document:doc,window:win,navigator:nav
  }));
  assert.equal(nodes.run.disabled,true);
  assert.equal(nodes.visual.hidden,true);
  nav.onLine=false;win.dispatchEvent(new Event("offline"));
  assert.equal(nodes.run.disabled,false);
  nodes.run.dispatchEvent(new Event("click"));
  const limit=Date.now()+10000;
  while(nodes.report.hidden&&Date.now()<limit)await new Promise(r=>setTimeout(r,30));
  assert.equal(nodes.visual.hidden,false);
  assert.equal(JSON.parse(nodes.receipt.value).offline_observed,true);
  assert.equal(nodes["view-label"].textContent,"بعد کامل");
  nodes.before.dispatchEvent(new Event("click"));
  assert.equal(nodes["view-label"].textContent,"قبل کامل");
  nav.onLine=true;win.dispatchEvent(new Event("online"));
  assert.equal(nodes.visual.hidden,true);
  assert.equal(nodes.report.hidden,true);
  assert.equal(nodes.receipt.value,"");
  assert.equal(nodes.canvas.width,1);
});
