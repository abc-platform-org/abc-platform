/** Device-local media adapter. This build admits only exact synthetic fixture digests. */
export const MAX_BYTES=12*1024*1024;
export const HEADER_LIMIT=128*1024;
const MAX_EDGE=4096;
const MAX_PIXELS=12*1024*1024;
const START_PNG=Uint8Array.of(137,80,78,71,13,10,26,10);

export function trustedLocalOrigin(url){
  try{
    const parsed=new URL(url);
    return parsed.protocol==="http:"&&["127.0.0.1","localhost","[::1]"].includes(parsed.hostname)
      &&!parsed.username&&!parsed.password;
  }catch{return false;}
}

export function readHeader(bytes){
  const read=(offset,count)=>Array.from(bytes.subarray(offset,offset+count)).reduce((out,value)=>out*256+value,0);
  let format,width,height;
  if(bytes.length>=33&&START_PNG.every((byte,index)=>bytes[index]===byte)){
    if(read(8,4)!==13||read(12,4)!==0x49484452) return null;
    format="image/png"; width=read(16,4);height=read(20,4);
  }else if(bytes.length>=4&&bytes[0]===0xff&&bytes[1]===0xd8){
    format="image/jpeg";
    for(let at=2;at+3<bytes.length;){
      if(bytes[at++]!==0xff) return null;
      while(at<bytes.length&&bytes[at]===0xff)at++;
      if(at+2>=bytes.length) return null;
      const marker=bytes[at++],size=read(at,2);
      if(marker===0xda||marker===0xd9||size<2||at+size>bytes.length) return null;
      if(marker===0xc0||marker===0xc2){
        if(size<8||bytes[at+2]!==8) return null;
        height=read(at+3,2);width=read(at+5,2);break;
      }
      at+=size;
    }
  }
  return width>=64&&height>=64&&width<=MAX_EDGE&&height<=MAX_EDGE&&width*height<=MAX_PIXELS
    ?{mime:format,width,height}:null;
}

export function makePrivateIntake({assetIndex, context, digest, normalize, compute, paint, clear, allowHost=trustedLocalOrigin}){
  let epoch=0, session=null;
  function zero(bytes){if(bytes instanceof Uint8Array)bytes.fill(0);}
  function authorized(){
    const state=context();
    return allowHost(state.url)&&state.offline===true&&state.visible===true;
  }
  function purge(){
    epoch++;
    const previous=session;
    session=null;
    if(previous){
      previous.file=null;
      for(const value of previous.owned)zero(value);
      previous.owned.clear();
    }
    return {clear:clear()===true,working_buffers_released:!session};
  }

  async function open(file,{variant="COPPER"}={}){
    purge();
    if(!authorized()) return {status:"PRIVATE_OFFLINE_REQUIRED"};
    if(!(file instanceof File)||file.size<33||file.size>MAX_BYTES) return {status:"INPUT_LIMIT_OR_TYPE"};
    const ticket=epoch;
    const job={file,owned:new Set()};
    session=job;
    // Adoption of a late buffer is forbidden. It is overwritten rather than passed on.
    function guard(bytes){
      if(epoch!==ticket||!authorized()){
        zero(bytes);
        if(epoch===ticket)purge();
        return false;
      }
      if(bytes)job.owned.add(bytes);
      return true;
    }
    const refused=reason=>{if(epoch===ticket)purge();return {status:reason};};
    try{
      const header=new Uint8Array(await file.slice(0,HEADER_LIMIT).arrayBuffer());
      if(!guard(header)) return {status:"STALE_OR_INTERRUPTED"};
      const shape=readHeader(header);
      zero(header); job.owned.delete(header);
      if(!shape||file.type!==shape.mime) return refused("UNSUPPORTED_IMAGE_HEADERS");

      const privateBytes=new Uint8Array(await file.arrayBuffer());
      if(!guard(privateBytes)) return {status:"STALE_OR_INTERRUPTED"};
      job.file=null;
      const hash=await digest(privateBytes);
      if(!guard())return {status:"STALE_OR_INTERRUPTED"};
      // This adapter has no production consent switch; only bundled simulated files are recognized.
      if(!Object.hasOwn(assetIndex,hash)) return refused("NOT_APPROVED_SYNTHETIC_FIXTURE");
      const descriptor=assetIndex[hash];
      if(descriptor.mime!==shape.mime||descriptor.width!==shape.width||descriptor.height!==shape.height) {
        return refused("FIXTURE_BINDING_MISMATCH");
      }
      const prepared=await normalize(privateBytes,shape);
      zero(privateBytes); job.owned.delete(privateBytes);
      if(!guard(prepared?.rgb))return {status:"STALE_OR_INTERRUPTED"};
      if(!prepared||prepared.width!==shape.width||prepared.height!==shape.height
         ||!(prepared.rgb instanceof Uint8Array)||prepared.rgb.length!==shape.width*shape.height*3){
        return refused("NORMALIZATION_FAILED");
      }
      const result=compute({...prepared,guidance:descriptor.guidance,variant});
      if(result?.editable)zero(result.editable);
      if(!guard(result?.pixels))return {status:"STALE_OR_INTERRUPTED"};
      if(result?.reason==="VISIBLE_COLOR_SEAM_RISK") return refused("VISUAL_REVIEW_BLOCKED");
      if(result?.status!=="REVIEW_ONLY"||!result.audit?.passed||!(result.pixels instanceof Uint8Array)){
        return refused("COLOR_TRIAL_STOPPED");
      }
      if(result.audit.changed_outside!==0||result.audit.changed_protected!==0)return refused("LOCKED_PIXEL_CHANGED");
      paint(result.pixels,prepared.width,prepared.height);
      return {status:"LOCAL_SYNTHETIC_PREVIEW",locked_and_outside_unchanged:true,real_media_authorized:false};
    }catch{
      return refused("PRIVATE_INPUT_STOPPED");
    }
  }
  return {open,purge,hasActive:()=>session!==null};
}
