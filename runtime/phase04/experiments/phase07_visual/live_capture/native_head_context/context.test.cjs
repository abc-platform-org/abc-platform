const assert=require('node:assert/strict'),test=require('node:test');
const {views,projected}=require('./context.cjs');
test('Crops stay inside the original coordinate grid including frame edges',()=>{
 for(const f of [{x:10,y:31,width:240,height:350},{x:443,y:665,width:87,height:93}]){
  const {head,forehead}=views(f,540,768);
  for(const b of [head,forehead]){
   assert(b.x>=0&&b.y>=0&&b.x+b.width<=540&&b.y+b.height<=768);
   assert(b.x<=f.x+f.width/2&&b.x+b.width>f.x+f.width/2);
   assert(b.y<=f.y&&b.y+b.height>f.y);
  }
  assert(forehead.width<head.width);
 }
});
test('Fusion does not write outside overlap or mutate source',()=>{
 const base=new Float32Array(6).fill(.25);
 const h={box:{x:1,y:0,width:2,height:2},values:[1,1,1,1]};
 const d={box:{x:0,y:1,width:2,height:1},values:[1,0]};
 assert.deepEqual(Array.from(projected('headAndDetail',h,d,base,3,2)),[.25,.25,.25,.25,0,.25]);
 assert.deepEqual(Array.from(projected('headOnly',h,d,base,3,2)),[.25,.25,.25,.25,1,.25]);
 assert.equal(base[4],.25);
});
