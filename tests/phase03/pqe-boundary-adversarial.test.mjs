import {test} from 'node:test';
import assert from 'node:assert/strict';
import {fresh,reduce,projection} from '../../prototypes/phase03/model.mjs';

const step=(s,type,rest={})=>reduce(s,{type,...rest});
function options(s=fresh()){
  s=step(s,'set',{key:'consent',value:true});
  s=step(s,'next'); s=step(s,'next');
  s=step(s,'answer',{key:'goal',value:'subtle'});
  s=step(s,'answer',{key:'maintenance',value:'low'});
  for(let i=0;i<4;i++)s=step(s,'next');
  assert.equal(s.state,'OPTIONS_READY');
  return s;
}
function preview(){
  const s=step(options(),'generate');
  return step(s,'result',{job:s.pending,qa:'PASS',length:30});
}

test('result from discarded session cannot be accepted after reset and new job',()=>{
  const prior=step(options(),'generate');
  const s=step(options(step(prior,'reset')),'generate');
  const stale=step(s,'result',{job:prior.pending,qa:'PASS',length:85});
  assert.notEqual(s.pending,prior.pending);
  assert.equal(stale.looks.length,0);
  assert.equal(stale.pending,s.pending);
  const current=step(stale,'result',{job:s.pending,qa:'PASS',length:30});
  assert.equal(current.looks[0].length,30);
});

test('truthy strings or objects cannot assert consent, private role or qualification',()=>{
  for(const value of ['false',1,{},[]]){
    const created=step(fresh(),'set',{key:'consent',value});
    assert.equal(created.consent,false);
    assert.equal(step(created,'next').state,'CREATED');
    assert.equal(step(fresh(),'set',{key:'textOnly',value}).textOnly,false);
    assert.equal(step(fresh(),'role',{role:'specialist',privateScreen:value}).role,'shared');
    for(const [field,state] of [['sop','FEASIBILITY_REVIEW'],['feasible','FEASIBILITY_REVIEW'],['qualified','PLAN_DRAFTED']]){
      const specialist={...preview(),state,role:'specialist',privateScreen:true};
      assert.equal(step(specialist,'set',{key:field,value})[field],false);
    }
  }
});

test('read-only shared projection cannot mutate the accepted look state',()=>{
  const s=preview();
  const original=structuredClone(s.looks);
  const p=projection(s);
  p.looks[0].lookSpec.palette='forged';
  p.looks[0].qa='FAIL';
  p.looks.push({id:'forged'});
  assert.deepEqual(s.looks,original);
});
