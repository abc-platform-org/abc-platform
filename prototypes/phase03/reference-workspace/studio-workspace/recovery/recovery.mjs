import {createRecovery, KEY} from './state.mjs?v=2';

const q=id=>document.getElementById(id);
const storage={
  getItem:key=>window.localStorage.getItem(key),
  setItem:(key,value)=>window.localStorage.setItem(key,value),
  removeItem:key=>window.localStorage.removeItem(key)
};
const flow=createRecovery(storage,navigator.onLine);
let base, broken=false, simulate=false;
const img=new Image();
const areas={left:[.327,.158,.057,.079],right:[.675,.145,.055,.073]};
const frames=q("images");
function draw(regions){
  const data=new ImageData(new Uint8ClampedArray(base.data),base.width,base.height);
  for(const side of regions){
    const [cx,cy,rx,ry]=areas[side];
    const x0=cx*base.width,y0=cy*base.height,a=rx*base.width,b=ry*base.height;
    for(let y=Math.floor(y0-b);y<Math.ceil(y0+b);y++){
      for(let x=Math.floor(x0-a);x<Math.ceil(x0+a);x++){
        const r=((x-x0)/a)**2+((y-y0)/b)**2;
        if(r>=1)continue;
        const i=4*(y*base.width+x), w=Math.min(1,Math.sqrt(1-r)*1.6);
        data.data[i]+=Math.round(71*w); data.data[i+1]+=Math.round(17*w);
      }
    }
  }
  q('after').getContext('2d').putImageData(data,0,0);
}
function render(){
  const s=flow.state(), visible=s.active!==null&&!!base;
  frames.style.display=visible?'':'none';
  q('images').hidden=!visible;
  if(visible){q('version').textContent='V'+s.active;draw(s.regions);}
  else {
    q('version').textContent='';
    q('after').getContext('2d').clearRect(0,0,q('after').width,q('after').height);
  }
  for(const [side,label] of [['left','چپ'],['right','راست']]){
    const applied=s.regions.includes(side);
    q(side).disabled=!visible||s.mode!=='online'||s.locked||!!s.pending||applied;
    q(side+'-status').textContent=label+': '+(applied?'اصلاح شد':'دست‌نخورده');
  }
  q('network').textContent=simulate?'شبیه‌سازی وصل دوباره':'شبیه‌سازی قطع';
  q('network').disabled=s.active===null;
  q('undo').disabled=!visible||s.mode!=='online'||s.locked||(!s.pending&&!s.regions.length);
  q('lock').disabled=!visible||s.mode!=='online'||s.locked||!s.regions.length;
  q('withdraw').disabled=s.mode==='withdrawn';
  q('status').textContent=s.mode==='withdrawn'?'رضایت لغو شد. هیچ نسخه‌ای بازیابی نمی‌شود.':
    s.mode==='blocked'?'ذخیره یا بازیابی مرورگر ممکن نیست؛ پیش‌نمایش نمایش داده نمی‌شود.':
    broken?'تصویر نمونه در دسترس نیست. پس از وصل ارتباط صفحه را بازخوانی کن.':
    s.mode==='offline'?'ارتباط قطع است. تغییر در انتظار کنار گذاشته شد؛ آخرین نسخهٔ کامل محفوظ است.':
    !base?'در حال دریافت تصویر ساختگی…':s.locked?'نسخهٔ فعال قفل است و تغییر تازه یا دیررس آن را عوض نمی‌کند.':s.pending?'تغییر در حال آماده‌شدن است.':
    s.active?'آخرین نسخهٔ کامل نمایش داده می‌شود.':'تصویر اصلی آماده است.';
}
function network(){flow.setOnline(navigator.onLine&&!simulate);render();}
for(const side of ['left','right']) q(side).onclick=()=>{
  const token=flow.start(side);
  render();
  if(token)setTimeout(()=>{flow.complete(token);render();},2400);
};
q('network').onclick=()=>{simulate=!simulate;network();};
q('undo').onclick=()=>{flow.cancel();render();};
q('lock').onclick=()=>{flow.lock();render();};
q('withdraw').onclick=()=>{flow.withdraw();render();};
window.addEventListener('offline',network);
window.addEventListener('online',network);
window.addEventListener('storage',e=>{if(e.key===KEY||e.key===null){flow.sync();render();}});
img.onload=()=>{
  if(flow.state().active===null)return;
  for(const id of ['before','after']){q(id).width=img.naturalWidth;q(id).height=img.naturalHeight;}
  const c=q('before').getContext('2d');c.drawImage(img,0,0);
  base=c.getImageData(0,0,img.naturalWidth,img.naturalHeight);render();
};
img.onerror=()=>{broken=true;render();};
render();
if(flow.state().active!==null)img.src='../assets/m0.webp';
