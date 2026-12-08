/** Ephemeral synthetic signers, never real operator credentials. */
import {frameBinding,reviewMessage} from "./strand_review_proof.mjs";

export async function testSigners(){
  return Promise.all(["synthetic-A","synthetic-B"].map(async id=>({id,
    ...await crypto.subtle.generateKey({name:"ECDSA",namedCurve:"P-256"},true,["verify","sign"])})));
}
export async function signSyntheticReview(frame,signers,labels,expiresAt=2000){
  const binding=await frameBinding(frame);
  return Promise.all(signers.map(async ({id,privateKey},i)=>({
    reviewer:id,expiresAt,labels:labels[i],
    signature:new Uint8Array(await crypto.subtle.sign({name:"ECDSA",hash:"SHA-256"},privateKey,
      await reviewMessage(binding,id,expiresAt,labels[i]))),
  })));
}
export const reviewerKeys=signers=>signers.map(({id,publicKey})=>({id,publicKey}));
