/* Local intake. No model, remote asset, background request or web storage. */
(()=>{
const $=id=>document.getElementById(id),plot=$('plot'), p=plot.getContext('2d');
let cases=[],item=null,cohort=null,raw=null,paint=null,cache=null,objectUrl=null,last=null,generation=0;
const say=s=>{$('status').textContent=s;};
const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',b)),v=>v.toString(16).padStart(2,'0')).join('');
function resetDownload(){
 if(objectUrl)URL.revokeObjectURL(objectUrl);objectUrl=null;
 $('save').removeAttribute('href');$('save').hidden=true;$('out').value='';$('out').hidden=true;
}
function clear(){
 generation++;paint?.fill(0);raw?.data.fill(0);cache?.data.fill(0);
 paint=raw=cache=last=null;plot.width=plot.height=1;resetDownload();
 $('workspace').hidden=true;$('export').disabled=true;$('photo').value='';
}
function refresh(){
 if(!paint)return;
 const zoom=Number($('zoom').value);
 plot.style.width=plot.width*zoom+'px';plot.style.height=plot.height*zoom+'px';
 const c=[[0,0,0],[0,244,173],[255,98,140],[255,209,0],[160,160,205]];
 cache.data.set(raw.data);
 if($('visible').checked)for(let i=0;i<paint.length;i++)if(paint[i]){
  for(let j=0;j<3;j++)cache.data[4*i+j]=raw.data[4*i+j]*.56+c[paint[i]][j]*.44;
 }
 p.putImageData(cache,0,0);
}
$('cohort').onchange=async()=>{
 clear();cases=[];cohort=null;item=null;
 $('case').replaceChildren();$('case').disabled=$('photo').disabled=true;
 const f=$('cohort').files[0],g=generation;
 if(!f||f.size>120000)return;
 try{
  const b=await f.arrayBuffer(),x=JSON.parse(new TextDecoder().decode(b)),hash=await sha(b);
  if(g!==generation)return;
  if(x.schema!==FORMAT||!Array.isArray(x.cases)||!x.cases.length||x.cases.length>40)
   throw Error('case');
  const unique=new Set();
  for(const c of x.cases){checkedCase(c);if(unique.has(c.id))throw Error('duplicate');unique.add(c.id);}
  cohort=hash;cases=x.cases;item=cases[0];
  for(const v of cases){const o=document.createElement('option');o.value=v.id;o.textContent=v.id;$('case').append(o);}
  $('case').disabled=$('photo').disabled=false;
  say('عکس PNG دقیقِ مورد انتخاب‌شده را باز کنید.');
 }catch{if(g===generation)say('فایل راهنمای موارد معتبر نیست.');}
};
$('case').onchange=()=>{clear();item=cases.find(v=>v.id===$('case').value);};
$('photo').onchange=async()=>{
 const f=$('photo').files[0];clear();const g=generation,c=item;
 if(!c||!f||f.size>12_000_000)return;
 let bm,canvas;
 try{
  const bytes=await f.arrayBuffer();
  if(await sha(bytes)!==c.photoSha256)throw Error('different original');
  bm=await createImageBitmap(new Blob([bytes],{type:'image/png'}));
  if(g!==generation)return;
  if(bm.width!==c.width||bm.height!==c.height)throw Error('different shape');
  const r=c.roi;canvas=document.createElement('canvas');canvas.width=r.width;canvas.height=r.height;
  const ctx=canvas.getContext('2d');
  ctx.drawImage(bm,r.x,r.y,r.width,r.height,0,0,r.width,r.height);
  raw=ctx.getImageData(0,0,r.width,r.height);cache=new ImageData(r.width,r.height);
  paint=new Uint8Array(r.width*r.height);plot.width=r.width;plot.height=r.height;
  $('workspace').hidden=false;$('export').disabled=false;refresh();
  say('نشانه‌ها را در ناحیهٔ ثابت وارد کنید. مرز نامطمئن را با «مبهم» علامت بزنید.');
 }catch{if(g===generation)say('هش یا اندازهٔ عکس با مورد ثابت یکی نیست.');}
 finally{bm?.close();if(canvas)canvas.width=canvas.height=1;}
};
function point(e){
 const r=plot.getBoundingClientRect();
 return [Math.floor((e.clientX-r.left)*plot.width/r.width),Math.floor((e.clientY-r.top)*plot.height/r.height)];
}
function line(to){
 const [x,y]=to,[a,b]=last??to,d=Math.max(Math.abs(x-a),Math.abs(y-b),1),
       radius=Number($('size').value)-1,val=Number($('classes').querySelector(':checked').value);
 for(let i=0;i<=d;i++){
  const u=Math.round(a+(x-a)*i/d),v=Math.round(b+(y-b)*i/d);
  for(let dy=-radius;dy<=radius;dy++)for(let dx=-radius;dx<=radius;dx++)
   if(dx*dx+dy*dy<=radius*radius&&u+dx>=0&&u+dx<plot.width&&v+dy>=0&&v+dy<plot.height)
    paint[(v+dy)*plot.width+u+dx]=val;
 }
 last=to;resetDownload();refresh();
}
plot.onpointerdown=e=>{if(paint){last=null;plot.setPointerCapture(e.pointerId);line(point(e));}};
plot.onpointermove=e=>{if(last&&paint&&plot.hasPointerCapture(e.pointerId))line(point(e));};
plot.onpointerup=plot.onpointercancel=()=>{last=null;};
$('visible').onchange=$('zoom').onchange=refresh;
$('export').onclick=()=>{
 const challenge=$('challenge').value.trim();
 if(!paint||!item||!cohort||!/^([a-f0-9]{64})$/.test(challenge)){
  say('کد دعوت معتبر و عکس منطبق لازم است.');return;
 }
 resetDownload();
 const r=JSON.stringify({schema:FORMAT,caseKey:reviewKey(item),cohortSha256:cohort,challenge,
    workMode:'ORIGINAL_ONLY',blindToModel:true,runs:encodeRuns(paint)});
 objectUrl=URL.createObjectURL(new Blob([r],{type:'application/json'}));
 $('save').href=objectUrl;$('save').hidden=false;$('out').value=r;$('out').hidden=false;
 say('فقط نشانه‌ها برای ذخیره آماده‌اند. هیچ عکسی در فایل نیست.');
};
$('wipe').onclick=()=>{clear();$('challenge').value='';say('تصویر و نشانه‌ها پاک شدند.');};
window.addEventListener('pagehide',clear);
})();
