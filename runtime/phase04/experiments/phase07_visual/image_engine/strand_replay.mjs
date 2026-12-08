/** Controlled demonstration, never callable with customer images. */
import {pathToFileURL} from "node:url";
import {STRAND_WITNESS,PIXEL,classifySyntheticPlates,auditStrandEdits} from "./strand_witness.mjs";
import {SCENES,makeStrandFixture} from "./strand_fixture.mjs";

export function replayStrands(scene) {
  const f=makeStrandFixture(scene);
  const r=classifySyntheticPlates({...f,contract:STRAND_WITNESS});
  const candidate=f.original.slice();
  if(r.labels)for(let i=0;i<r.labels.length;i++){
    if(r.labels[i]!==PIXEL.OPAQUE_HAIR)continue;
    // Fixed diagnostic chroma delta: not a visual style, product formula or prediction.
    candidate[3*i]-=5;candidate[3*i+1]-=1;candidate[3*i+2]+=9;
  }
  const audit=auditStrandEdits({...f,candidate});
  return {scene,witness_status:r.status,witness_counts:r.counts,audit};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  console.log(JSON.stringify({scope:"SYNTHETIC_PAIRED_LAYER_FIXTURES_ONLY",
    single_photo_validated:false,phase_07_accepted:false,customer_release_authorized:false,
    rows:SCENES.map(replayStrands)},null,2));
}
