/** Independent Python-reference parity and negative tests for the offline port. */
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {auditOutput,runTrial} from "./engine.mjs";

const fixtures=JSON.parse(await readFile(process.argv[2],"utf8"));
const counts={preview:0,stopped:0};
for (const item of Object.values(fixtures)) {
  const source=Uint8Array.from(Buffer.from(item.rgb_b64,"base64"));
  const original=Buffer.from(source);
  for (const [variant,expected] of Object.entries(item.expected)) {
    const result=runTrial({...item,rgb:source,variant});
    assert.equal(result.status,expected.status,item.key+":"+variant);
    assert.equal(result.reason,expected.reason,item.key+":"+variant);
    assert.equal(result.customer_release_authorized,false);
    assert.equal(result.identity_verified,false);
    assert.deepEqual(Buffer.from(source),original);
    if(expected.status!=="REVIEW_ONLY") {
      assert.equal(result.pixels,null);
      assert.equal(result.editable,null);
      counts.stopped++;
      continue;
    }
    const dims=Buffer.alloc(8);
    dims.writeUInt32BE(item.width);
    dims.writeUInt32BE(item.height,4);
    const match=createHash("sha256").update(dims).update(result.pixels).digest("hex");
    assert.equal(match,expected.digest,item.key+":"+variant+" output differs from Python");
    assert.equal(result.audit.changed_inside,expected.changed_inside);
    assert.equal(result.audit.changed_outside,0);
    assert.equal(result.audit.changed_protected,0);
    counts.preview++;
  }
}
assert.deepEqual(counts,{preview:96,stopped:24});
// Exact single-pixel fault: changing red under an absolute lock is never accepted.
assert.deepEqual(auditOutput(Uint8Array.of(0,0,0,0,0,0),Uint8Array.of(4,0,0,1,0,0),
  Uint8Array.of(1,0),Uint8Array.of(0,1)),{changed_inside:1,changed_outside:1,changed_protected:1,passed:false});
const first=Object.values(fixtures)[0];
assert.equal(runTrial({...first,rgb:new Uint8Array(1),variant:"COPPER"}).pixels,null);
console.log(JSON.stringify(counts),"output bytes, boundary and protections match the Python reference");
