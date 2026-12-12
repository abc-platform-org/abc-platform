/** Offline coordinator/reviewer commands. Private keys are external to repo. */
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash,sign} from 'node:crypto';
import {verifyPair} from './verify.mjs';
const [action,...args]=process.argv.slice(2);
const read=p=>JSON.parse(readFileSync(p,'utf8'));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
if(action==='sign'){
 const [reviewer,annotation,key,output]=args;
 if(args.length!==4||!reviewer)throw Error('sign REVIEWER_ID ANNOTATION_JSON PRIVATE_KEY OUTPUT');
 const text=readFileSync(annotation,'utf8');
 const signature=sign(null,Buffer.from(text,'utf8'),readFileSync(key)).toString('base64');
 writeFileSync(output,JSON.stringify({reviewer,text,signature})+String.fromCharCode(10),{flag:'wx',mode:0o600});
}else if(action==='verify'){
 const [cohortFile,caseId,frame,registryFile,pinnedRegistrySHA,a,b]=args;
 if(args.length!==7)throw Error('verify COHORT CASE PHOTO REGISTRY PINNED_REGISTRY_SHA REVIEW_A REVIEW_B');
 const bytes=readFileSync(cohortFile),theCase=JSON.parse(bytes).cases.find(v=>v.id===caseId);
 const regBytes=readFileSync(registryFile);
 if(sha(regBytes)!==pinnedRegistrySHA)throw Error('COORDINATOR_REGISTRY_DIGEST_MISMATCH');
 const proof=verifyPair(theCase,sha(bytes),JSON.parse(regBytes),[read(a),read(b)],readFileSync(frame));
 console.log(JSON.stringify(proof,null,2));
}else throw Error('unknown review command');
