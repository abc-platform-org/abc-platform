/** Integration checks with a small DOM harness; decoded bytes come from the same PNG/JPEG. */
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync} from "node:fs";
import {webcrypto} from "node:crypto";
import {runInNewContext} from "node:vm";
import test from "node:test";

const compiled = execFileSync("python", ["-c", `
import pathlib,sys,tempfile
script=pathlib.Path(sys.argv[1]); sys.path.insert(0,str(script.parent))
from build import build
with tempfile.TemporaryDirectory() as tmp:
  path=pathlib.Path(tmp)/"studio.html"
  build(path); print(path.read_text())
`,decodeURIComponent(new URL("build.py",import.meta.url).pathname)],{encoding:"utf8",maxBuffer:5*1024*1024});
const {assets, fixtures} = JSON.parse(compiled.match(/id="abc-color-data">(.*?)<\/script>/s)[1]);
const decoded = Object.fromEntries(Object.values(fixtures).map(f=>{
  const [width,height,bytes]=JSON.parse(execFileSync("python",["-c",`
import base64,io,json,sys
from PIL import Image
with Image.open(io.BytesIO(sys.stdin.buffer.read())) as source:
  image=source.convert("RGBA")
  print(json.dumps([image.width,image.height,base64.b64encode(image.tobytes()).decode()]))
`],{encoding:"utf8",input:Buffer.from(f.bytes,"base64")}));
  return [f.bytes,{width,height,raw:Buffer.from(bytes,"base64")}];
}));

class Element extends EventTarget {
  constructor() {
    super(); this.dataset={}; this.hidden=false;
    this.attrs={}; this.style={setProperty:(name,value)=>{this.attrs[name]=value;}};
    this.setAttribute=(name,value)=>{this.attrs[name]=value;};
    this.parentElement={previousElementSibling:{style:{setProperty(){}}}};
  }
  getContext() {
    return {
      createImageData:(w,h)=>({data:new Uint8ClampedArray(w*h*4)}),
      putImageData:frame=>{this.pixels=Uint8ClampedArray.from(frame.data);},
      drawImage:image=>{this.decoded=image.raw;},
      getImageData:()=>({data:Uint8ClampedArray.from(this.decoded)})
    };
  }
}
function setup() {
  const fields = new Map();
  const slot=new Element();
  slot.isConnected=true;
  slot.querySelector=id=>{if(!fields.has(id)) fields.set(id,new Element());return fields.get(id);};
  const document=new EventTarget(), window=new EventTarget();
  document.hidden=false;
  document.getElementById=()=>({textContent:JSON.stringify({assets,fixtures})});
  document.createElement=()=>new Element();
  window.isSecureContext=true;
  const navigator={onLine:true};
  let count=0;
  const code = [
    readFileSync(new URL("../live_device/engine.mjs",import.meta.url),"utf8"),
    readFileSync(new URL("../local_input/intake.mjs",import.meta.url),"utf8"),
    readFileSync(new URL("./visual-guard.mjs",import.meta.url),"utf8"),
    readFileSync(new URL("./light-ash-qc.mjs",import.meta.url),"utf8"),
    readFileSync(new URL("./portrait.mjs",import.meta.url),"utf8"),
    readFileSync(new URL("./trial.js",import.meta.url),"utf8"),
  ].join("\n").replace(/^import [^\n]+\n/gm,"").replace(/^export /gm,"");
  const realm={window,document,navigator,location:{pathname:"/studio"},atob,File,Blob,
                 Uint8Array,Uint8ClampedArray,AbortController,crypto:webcrypto,
                 createImageBitmap:async b=>{ count++; return {...decoded[Buffer.from(await b.arrayBuffer()).toString("base64")],close(){}}; }};
  runInNewContext(code,realm);
  realm.ABC_COLOR_TRIAL.mount(slot,"fa");
  const $=id=>slot.querySelector("#abc-trial-"+id);
  $("sample").value="png"; $("palette").value="COPPER";
  const status=()=>$("status").dataset.result;
  const event=(node,name)=>node.dispatchEvent(new Event(name));
  const offline=()=>{navigator.onLine=false;event(window,"offline");};
  return {$,window,document,navigator,event,offline,status,count:()=>count,
          unmount:()=>realm.ABC_COLOR_TRIAL.unmount()};
}
async function settle(s,target) {
  for(let attempt=0;attempt<90;attempt++){
    if(s.status()===target)return;
    await new Promise(resolve=>setTimeout(resolve,4));
  }
  assert.equal(s.status(),target);
}
test("no processing online; all four portraits and both pixel controls render both palettes",async()=>{
  const s=setup();
  assert.equal(s.$("run").disabled,true);
  s.event(s.$("run"),"click"); assert.equal(s.count(),0);
  s.offline();
  for(const ext of ["portrait","light","curl","fringe","png","jpg"]) for(const palette of ["COPPER","ASH"]){
    s.$("sample").value=ext;s.$("palette").value=palette;
    s.event(s.$("palette"),"change");
    s.event(s.$("run"),"click");await settle(s,"ok");
    assert.equal(s.$("result").hidden,false);
    assert.ok(s.$("after").width>1);
    assert.notDeepEqual(s.$("after").pixels,s.$("before").pixels);
  }
  s.navigator.onLine=true;s.event(s.window,"online");
  assert.equal(s.$("result").hidden,true); assert.equal(s.$("after").width,1);
  assert.equal(s.$("run").disabled,true);
  s.unmount();
});
test("negative control stops before decoding; leaving the pane cancels a pending result",async()=>{
  const s=setup();s.offline();
  s.event(s.$("negative"),"click");await settle(s,"refused");
  assert.equal(s.count(),0);assert.equal(s.$("result").hidden,true);
  s.event(s.$("run"),"click");s.document.hidden=true;
  s.event(s.document,"visibilitychange");
  await new Promise(resolve=>setTimeout(resolve,30));
  assert.equal(s.status(),"stopped");assert.equal(s.$("result").hidden,true);
  s.unmount();
});

test("full before and after keep the same canvases and compare restores the slider",async()=>{
  const s=setup();s.offline();
  s.$("sample").value="portrait";
  s.event(s.$("run"),"click");await settle(s,"ok");
  const board=s.$("board"), slider=s.$("split");
  s.event(s.$("full-before"),"click");
  assert.equal(board.attrs["--abc-side"],"100%");
  assert.equal(s.$("full-before").attrs["aria-pressed"],"true");
  assert.equal(slider.parentElement.hidden,true);
  s.event(s.$("full-after"),"click");
  assert.equal(board.attrs["--abc-side"],"0%");
  assert.equal(s.$("full-before").attrs["aria-pressed"],"false");
  assert.equal(s.$("full-after").attrs["aria-pressed"],"true");
  s.event(s.$("both"),"click");
  assert.equal(board.attrs["--abc-side"],"50%");
  assert.equal(slider.parentElement.hidden,false);
  slider.value="72";s.event(slider,"input");
  assert.equal(board.attrs["--abc-side"],"72%");
  assert.equal(s.count(),1,"switching views must never recompute the look");
  s.event(s.$("clear"),"click");
  assert.equal(s.$("result").hidden,true);
  assert.equal(board.attrs["--abc-side"],"50%");
  s.unmount();
});
