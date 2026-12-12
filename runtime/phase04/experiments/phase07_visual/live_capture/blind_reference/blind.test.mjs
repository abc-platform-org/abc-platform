import {generateKeyPairSync,createHash,sign} from 'node:crypto';
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {encodeRuns,readRuns,reviewKey,agreement,FORMAT,checkedCase} from './reference.mjs';
import {verifyPair} from './verify.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const raw=Buffer.from('unit-example-not-a-person');
const demo={id:'B99',reviewUse:'LICENSED_PUBLIC_EVALUATION_ONLY',photoSha256:sha(raw),width:32,height:32,
 roi:{x:0,y:0,width:20,height:20}};
const cohort='f'.repeat(64);
const R=new Uint8Array(400).fill(2);R.fill(1,0,70);
const record=(key,pixels=R)=>({schema:FORMAT,cohortSha256:cohort,challenge:key,
 caseKey:reviewKey(demo),blindToModel:true,workMode:'ORIGINAL_ONLY',runs:encodeRuns(pixels)});
function make(i,role='SYNTHETIC_TEST',p=generateKeyPairSync('ed25519')){
 const entry={reviewer:'test'+i,role,challenge:String(i).repeat(64),
  publicKey:p.publicKey.export({format:'pem',type:'spki'})};
 const text=JSON.stringify(record(entry.challenge));
 const packet={reviewer:entry.reviewer,text,signature:sign(null,Buffer.from(text),p.privateKey).toString('base64')};
 return {entry,packet,p};
}
test('unreviewed and disagreed marks remain protected/unknown rather than being filled by a model',()=>{
 const r=new Uint8Array(R);r.fill(2,40,60);r.fill(0,100,160);
 const z=agreement(demo,record('1'.repeat(64)),record('2'.repeat(64),r));
 assert.equal(z.count.disputedHairSkin,20);assert.equal(z.count.missing,60);
 assert.equal(z.consensus[48],3);assert.equal(z.consensus[103],0);
 assert.deepEqual(z.reasons,['INCOMPLETE_INDEPENDENT_MARKS','HAIR_SKIN_CONFLICT_NEEDS_ADJUDICATION']);
});
test('blocks duplicate reviewer keys, altered bytes, changed manifest and substituted photo',()=>{
 const a=make(1),b=make(2),entries=[a.entry,b.entry],p=[a.packet,b.packet];
 assert.throws(()=>verifyPair(demo,cohort,entries,p,Buffer.from('different')),/PHOTO_DIGEST_MISMATCH/);
 assert.throws(()=>verifyPair(demo,cohort,entries,[a.packet,{...b.packet,text:b.packet.text+' '}],raw),/INVALID_REVIEW_SIGNATURE/);
 assert.throws(()=>verifyPair(demo,'a'.repeat(64),entries,p,raw),/WRONG_FROZEN_COHORT_OR_INVITATION/);
 const c=make(3,'SYNTHETIC_TEST',a.p);
 assert.throws(()=>verifyPair(demo,cohort,[a.entry,c.entry],[a.packet,c.packet],raw),/REUSED_REVIEWER_KEY/);
});
test('even matching synthetic test files never become independent reference',()=>{
 const a=make(1),b=make(2);
 const r=verifyPair(demo,cohort,[a.entry,b.entry],[a.packet,b.packet],raw);
 assert.equal(r.counts.hair,70);assert.equal(r.counts.skin,330);
 assert.equal(r.status,'PENDING_OR_REJECTED');assert.equal(r.releaseAccepted,false);
 assert.deepEqual(r.reasons,['SYNTHETIC_OR_UNATTESTED_REVIEWER']);
});
test('rejects noncanonical runs, wrong case or locked region outside raster',()=>{
 assert.throws(()=>readRuns([[1,30],[1,34]],64),/INVALID_MASK_RLE/);
 assert.throws(()=>agreement(demo,record('1'.repeat(64)),record('1'.repeat(64))),/REUSED_INVITATION/);
 assert.throws(()=>checkedCase({...demo,roi:{...demo.roi,x:25}}),/INVALID_FIXED_ROI/);
});
test('pilot manifest keeps controls separate and six sources unapproved for release',()=>{
 const m=JSON.parse(readFileSync(new URL('./public-pilot.cohort.v7.json',import.meta.url)));
 assert.equal(m.schema,FORMAT);assert.equal(m.cases.length,6);assert.equal(new Set(m.cases.map(x=>x.originalSha256)).size,6);
 for(const c of m.cases)checkedCase(c);
 assert.equal(m.controls[0].expected,'WITHHOLD_DISTANT');
 assert.ok(m.cases.length<m.minimumCustomerPortraits);
});
