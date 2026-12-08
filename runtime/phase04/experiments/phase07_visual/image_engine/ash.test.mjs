import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import test from "node:test";
import {ASH_CONTRACT,renderNaturalAsh} from "./ash.mjs";

const copy3=(b,i)=>b.subarray(3*i,3*i+3);
const warmth=([r,g,b])=>(r+g)/2-b;
const fixture=(width=112,height=94, choice="straight",shift=0)=>{
  const size=width*height;
  const rgb=new Uint8Array(size*3),support=new Uint8Array(size),locked=new Uint8Array(size);
  const matte=new Uint8Array(size),confidence=new Uint8Array(size).fill(255);
  for(let y=0;y<height;y++) for(let x=0;x<width;x++){
    const i=y*width+x,u=(x-shift)/width,v=y/height;
    const wave=choice==="curly"?0.032*Math.sin(v*55):0;
    const root=(u-0.5)**2/0.28**2+(v-0.32)**2/0.19**2<1&&v<0.30;
    const side=v>=0.25 && v<0.86 && (Math.abs(u-0.30-wave)<0.11 || Math.abs(u-0.70-wave)<0.11);
    support[i]=Number(root||side);
    locked[i]=Number(!support[i]);
    matte[i]=support[i]*255;
    const light=choice==="dark"?60:choice==="warm-light"?176:122;
    const texture=Math.round(8*Math.sin(x/3)+5*Math.cos(y/4));
    const base=light+texture-(root?19:0);
    // The background can have the exact hair RGB; spatial guidance must win.
    rgb.set([base+34,base+16,base-17],3*i);
  }
  return {contract:ASH_CONTRACT,width,height,rgb,support,locked,matte,confidence};
};

for(const [width,height,shape,shift] of [[112,94,"straight",0],[140,160,"curly",8],[92,132,"dark",-4],[184,124,"warm-light",10]]){
  test(`shape-independent composition: ${shape} ${width}x${height}`,()=>{
    const f=fixture(width,height,shape,shift), before=f.rgb.slice(), result=renderNaturalAsh(f);
    assert.equal(result.status,"REVIEW_ONLY",JSON.stringify(result.qa));
    assert.equal(result.customer_release_authorized,false);
    assert.notEqual(result.pixels,f.rgb);
    assert.deepEqual(f.rgb,before);
    let top=0, sides=0, ends=0;
    for(let i=0;i<f.support.length;i++){
      if(f.locked[i]) assert.deepEqual(copy3(result.pixels,i),copy3(f.rgb,i));
      else if(warmth(copy3(f.rgb,i))-warmth(copy3(result.pixels,i))>=9){
        const y=Math.floor(i/width)/height;
        if(y<0.26)top++;else if(y<0.71)sides++;else ends++;
      }
    }
    assert.ok(top>=40&&sides>=90&&ends>=30,[top,sides,ends].join("/"));
    assert.ok(result.qa.max_luma_drift<=1&&result.qa.max_added_seam<=10);
  });
}

test("missing, malformed, contradictory or uncertain guidance returns no pixels",()=>{
  const f=fixture(), i=f.support.indexOf(1);
  const bad=f.matte.slice(); bad[0]=255;
  const locks=f.locked.slice(); locks[i]=1;
  const weak=f.confidence.slice().fill(180);
  const variants=[
    [{...f,contract:"unknown"},"UNSUPPORTED_CONTRACT"],
    [{...f,width:1e6},"INPUT_SIZE_UNSUPPORTED"],
    [{...f,confidence:null},"CANONICAL_BUFFERS_REQUIRED"],
    [{...f,matte:bad},"MATTE_REGION_CONFLICT"],
    [{...f,locked:locks},"MATTE_REGION_CONFLICT"],
    [{...f,confidence:weak},"BOUNDARY_CONFIDENCE_INSUFFICIENT"]
  ];
  for(const [input,reason] of variants){
    const r=renderNaturalAsh(input);
    assert.equal(r.reason,reason);
    assert.equal(r.pixels,null);
  }
});

test("an originally neutral image does not receive a blue tint or a false preview",()=>{
  const f=fixture();
  for(let i=0;i<f.rgb.length;i+=3) f.rgb.fill(f.rgb[i],i,i+3);
  assert.equal(renderNaturalAsh(f).reason,"INSUFFICIENT_VISIBLE_EFFECT");
  assert.equal(renderNaturalAsh(f).pixels,null);
});

test("an abrupt opacity stripe is rejected even though it is entirely inside the allowed hair",()=>{
  const f=fixture();
  for(let i=0;i<f.matte.length;i++) if(f.matte[i]&&i%f.width<f.width*0.3) f.matte[i]=12;
  const r=renderNaturalAsh(f);
  assert.equal(r.status,"UNAVAILABLE");
  assert.equal(r.reason,"INDEPENDENT_PIXEL_QA_FAILED");
  assert.equal(r.qa.isolation.passed,true);
  assert.equal(r.pixels,null);
});

const adapter=fileURLToPath(new URL("./portrait_benchmark.py",import.meta.url));
const synthetic=JSON.parse(execFileSync("python",[adapter],{encoding:"utf8",maxBuffer:8*1024*1024}));
for(const {name,width,height,rgb,matte,locked,support} of synthetic) {
  test("photographic synthetic fixture: "+name,()=>{
    const unpack=s=>new Uint8Array(Buffer.from(s,"base64"));
    const f={contract:ASH_CONTRACT,width,height,rgb:unpack(rgb),matte:unpack(matte),
      support:unpack(support),locked:unpack(locked),confidence:new Uint8Array(width*height).fill(255)};
    const result=renderNaturalAsh(f);
    assert.equal(result.status,"REVIEW_ONLY",JSON.stringify(result.qa)+" "+result.reason);
    assert.ok(result.qa.changed_warmth>=450);
    assert.equal(result.qa.isolation.changed_outside,0);
    assert.equal(result.qa.isolation.changed_protected,0);
    assert.deepEqual(renderNaturalAsh(f).pixels,result.pixels);
  });
}

test("dense fine strands recover color without tinting identical pixels beyond the certified matte",()=>{
  const f=fixture(112,94,"straight",0);
  // An auxiliary strand just six pixels wide has no pixel far from an edge.
  // Fixed masks are the oracle even though RGB is continuous into the background.
  for(let y=44;y<68;y++)for(let x=53;x<59;x++){
    const i=y*f.width+x;
    f.support[i]=1; f.locked[i]=0; f.matte[i]=235;
  }
  const r=renderNaturalAsh(f);
  assert.equal(r.status,"REVIEW_ONLY");
  assert.equal(r.qa.fine_edge_adopted,true);
  let stronger=0;
  for(let y=48;y<64;y++)for(let x=53;x<59;x++){
    const i=y*f.width+x;
    if(warmth(copy3(f.rgb,i))-warmth(copy3(r.pixels,i))>=10)stronger++;
  }
  assert.ok(stronger>=40,`only ${stronger} strand pixels recovered`);
  assert.equal(r.qa.isolation.changed_protected,0);
  assert.equal(r.qa.isolation.changed_outside,0);
  assert.ok(r.qa.max_luma_drift<=1&&r.qa.max_added_seam<=10);
});
