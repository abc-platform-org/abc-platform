import test from 'node:test';
import assert from 'node:assert/strict';
import {createRecovery,KEY} from '../studio-workspace/recovery/state.mjs';

function storage(){
  const data=new Map();
  return {getItem:k=>data.get(k)??null,setItem:(k,v)=>data.set(k,v),removeItem:k=>data.delete(k)};
}
function first(f){assert.equal(f.complete(f.start('left')),true);}
test('last accepted edit survives reconnect and reload; pending stays discarded',()=>{
  const store=storage(), f=createRecovery(store);
  first(f);
  const delayed=f.start('right');
  f.setOnline(false);
  assert.deepEqual(f.state(),{mode:'offline',active:1,regions:['left'],pending:null,locked:false});
  assert.equal(f.start('right'),null);
  assert.equal(f.complete(delayed),false);
  f.setOnline(true);
  assert.equal(f.complete(delayed),false);
  assert.deepEqual(createRecovery(store).state(),{mode:'online',active:1,regions:['left'],pending:null,locked:false});
});
test('pending work is not recoverable even if the document disappears before offline event',()=>{
  const store=storage(), f=createRecovery(store);
  first(f);f.start('right');
  assert.deepEqual(JSON.parse(store.getItem(KEY)).accepted,[{region:'left',id:1}]);
  assert.deepEqual(createRecovery(store,false).state().regions,['left']);
});
test('rollback and retry preserve the first edit and keep distinct version ids',()=>{
  const store=storage(),f=createRecovery(store);
  first(f);f.complete(f.start('right'));
  assert.equal(f.state().active,2);
  f.cancel();
  const next=createRecovery(store);
  assert.equal(next.state().active,1);
  next.complete(next.start('right'));
  assert.equal(next.state().active,3);
  assert.deepEqual(next.state().regions,['left','right']);
});
test('withdrawal persists offline and stops late work from another open tab',()=>{
  const store=storage(),a=createRecovery(store);
  first(a);
  const b=createRecovery(store), pending=b.start('right');
  a.setOnline(false);
  assert.equal(a.withdraw(),true);
  assert.equal(b.complete(pending),false);
  assert.deepEqual(b.state(),{mode:'withdrawn',active:null,regions:[],pending:null,locked:false});
  assert.equal(createRecovery(store).state().active,null);
  assert.equal(JSON.parse(store.getItem(KEY)).accepted.length,0);
});
test('a corrupt or oversized checkpoint does not display any preview',()=>{
  for(const value of ['not json','x'.repeat(401),'{"v":1,"accepted":[{"id":1,"region":"face"}],"last":1,"revoked":false}']){
    const store=storage();store.setItem(KEY,value);
    const f=createRecovery(store);
    assert.equal(f.state().mode,'blocked');
    assert.equal(f.state().active,null);
  }
});
test('a storage write failure hides the preview rather than claiming acceptance',()=>{
  const store=storage(), f=createRecovery(store);
  first(f);store.setItem=()=>{throw Error('quota');};
  assert.equal(f.complete(f.start('right')),false);
  assert.equal(f.state().mode,'blocked');
  assert.equal(f.state().active,null);
});
test('a newer checkpoint invalidates a pending result from another open tab',()=>{
  const store=storage(),f=createRecovery(store),other=createRecovery(store);
  const delayed=f.start('left');
  assert.equal(other.complete(other.start('right')),true);
  assert.equal(f.complete(delayed),false);
  assert.deepEqual(f.state().regions,['right']);
});

test('locking V1 refuses pending V2 and survives reconnect and reload',()=>{
  const store=storage(), f=createRecovery(store);
  first(f);
  const delayed=f.start('right');
  assert.equal(f.lock(),true);
  assert.equal(f.complete(delayed),false);
  f.setOnline(false);f.setOnline(true);
  const reopened=createRecovery(store);
  assert.deepEqual(reopened.state(),{mode:'online',active:1,regions:['left'],pending:null,locked:true});
  assert.equal(reopened.start('right'),null);
  assert.equal(reopened.cancel(),false);
});
test('an open tab with pending work cannot replace a lock written by another tab',()=>{
  const store=storage(), a=createRecovery(store);first(a);
  const b=createRecovery(store), pending=b.start('right');
  assert.equal(a.lock(),true);
  assert.equal(b.complete(pending),false);
  assert.equal(b.state().locked,true);
});
test('withdrawal removes the locked preview and persists after reload',()=>{
  const store=storage(),f=createRecovery(store);first(f);f.lock();f.setOnline(false);
  assert.equal(f.withdraw(),true);
  assert.deepEqual(createRecovery(store).state(),{mode:'withdrawn',active:null,regions:[],pending:null,locked:false});
  assert.equal(JSON.parse(store.getItem(KEY)).locked,null);
});
test('a lock referring to a different version fails closed',()=>{
  const store=storage(),f=createRecovery(store);first(f);f.lock();
  const bad=JSON.parse(store.getItem(KEY));bad.locked=2;
  store.setItem(KEY,JSON.stringify(bad));
  assert.equal(createRecovery(store).state().mode,'blocked');
});
test('unaccepted baseline and offline action cannot be locked',()=>{
  const f=createRecovery(storage());assert.equal(f.lock(),false);
  first(f);f.setOnline(false);assert.equal(f.lock(),false);
  f.setOnline(true);assert.equal(f.state().locked,false);
});
