/** Node-only benchmark connector. It returns counters, never the composed bytes. */
import {readFileSync} from "node:fs";
import {ASH_CONTRACT,renderNaturalAsh} from "./ash.mjs";
const payload=JSON.parse(readFileSync(0,"utf8"));
const decode=s=>new Uint8Array(Buffer.from(s,"base64"));
const {width,height}=payload;
const rgb=decode(payload.rgb), reference=decode(payload.reference);
const buffers=Object.fromEntries(["matte","support","locked","confidence"].map(key=>[key,decode(payload[key])]));
let result;
try {
  result=renderNaturalAsh({contract:ASH_CONTRACT,rgb,width,height,...buffers});
  let outside=0,locked=0;
  if(result.pixels) for(let i=0;i<reference.length;i++){
    const pos=i*3;
    if(result.pixels[pos]===rgb[pos]&&result.pixels[pos+1]===rgb[pos+1]&&result.pixels[pos+2]===rgb[pos+2])continue;
    if(reference[i]&1)locked++;
    if(!(reference[i]&2))outside++;
  }
  process.stdout.write(JSON.stringify({engine_status:result.status,engine_reason:result.reason,
    changed_reference_locked:locked,changed_outside_reference_envelope:outside,qa:result.qa}));
} finally {
  rgb.fill(0);reference.fill(0);result?.pixels?.fill(0);
  for(const bytes of Object.values(buffers))bytes.fill(0);
}
