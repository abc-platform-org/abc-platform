/** A synthetic-only rehearsal; callers choose a fixture key, never an input file. */
export function makeRehearsal({fixtures, compute, makeFile, draw, clear, read}) {
  let epoch=0, current=null;
  function wipe(bytes) {
    if(bytes instanceof Uint8Array) bytes.fill(0);
    return !(bytes instanceof Uint8Array)||bytes.every(value=>value===0);
  }
  function purge(){
    // In-flight completions check this epoch before touching the canvas or a new job.
    epoch++;
    const job=current;
    current=null;
    const inputZero=wipe(job?.rgb);
    const outputZero=wipe(job?.output);
    if(job){job.file=null;job.rgb=null;job.output=null;}
    const canvasEmpty=clear();
    return {
      working_input_zero:inputZero, working_output_zero:outputZero,
      synthetic_file_reference_released:!job||job.file===null,
      display_cleared:canvasEmpty===true, active_after:current!==null,
    };
  }
  async function run(key) {
    if(typeof key!=="string"||!Object.hasOwn(fixtures,key)) {purge();return {status:"UNKNOWN_FIXTURE"};}
    purge();
    const fixture=fixtures[key], ticket=epoch, job={file:null,rgb:null,output:null};
    current=job;
    try {
      // No user-provided File; makeFile constructs a temporary File from the bundled fixture.
      job.file=makeFile(fixture);
      const bytes=await read(job.file);
      if(epoch!==ticket){wipe(bytes);return {status:"STALE_DROPPED"};}
      if(!(bytes instanceof Uint8Array)||bytes.length!==fixture.width*fixture.height*3) {
        wipe(bytes);purge();return {status:"INVALID_SYNTHETIC_BUFFER"};
      }
      job.rgb=bytes;
      job.file=null;
      const result=await compute(fixture,job.rgb);
      if(epoch!==ticket){wipe(result?.pixels);wipe(result?.editable);return {status:"STALE_DROPPED"};}
      job.output=result?.pixels??null;
      wipe(result?.editable);
      // Public result contains only bounded diagnostics, not pixels or private state.
      if(result?.status!=="REVIEW_ONLY"||result.audit?.passed!==true||!(job.output instanceof Uint8Array)) {
        purge();
        return {status:"BLOCKED_NO_OUTPUT"};
      }
      draw(job.output,fixture.width,fixture.height);
      return {status:"PAINTED_SYNTHETIC",outside:result.audit.changed_outside,protected:result.audit.changed_protected};
    }catch(error){
      if(epoch!==ticket) return {status:"STALE_DROPPED"};
      purge();
      return {status:"PROCESSING_STOPPED"};
    }
  }
  return {run,purge,hasActive:()=>current!==null};
}
