import {createFlow} from './state.mjs';

const fa = {
  eyebrow:'استودیو · پیش‌نمایش ساختگی',title:'اصلاح و مقایسه',intro:'یک سمت مو را تغییر بده، نتیجه را با تصویر اصلی مقایسه کن و نسخه‌ای را که می‌خواهی قفل کن.',
  before:'تصویر اصلی',after:'نسخهٔ فعال',pair:'مقایسهٔ پیش‌نمایش با تصویر اصلی',beforeImg:'تصویر اصلی مدل ساختگی',afterImg:'نسخهٔ فعال مدل ساختگی',
  edit:'تنظیم رنگ مو',left:'اصلاح سمت چپ تصویر',right:'اصلاح سمت راست تصویر',cancel:'لغو تغییر',lock:'قفل نسخهٔ فعال',reset:'شروع تمرین تازه',
  foot:'پیش‌نمایش صرفاً تمرین است. عکس یا دادهٔ مشتری دریافت نمی‌شود و قفل نسخه مجوز اجرا نیست.',
  waiting:'در حال دریافت تصویر نمونه…',ready:'تصویر اصلی آماده است. یک سمت را انتخاب کن.',pending:'تغییر در حال آماده‌شدن است؛ می‌توانی لغوش کنی.',
  applied:'تغییر اعمال شد. سمت دیگر دست‌نخورده ماند.',cancelled:'آخرین نسخهٔ پذیرفته‌شده نمایش داده می‌شود.',locked:'نسخه قفل شد؛ خروجی دیررس آن را تغییر نمی‌دهد.',
  failed:'تصویر نمونه باز نشد. صفحه را دوباره بارگذاری کن.',on:'اصلاح شد',off:'دست‌نخورده',leftSide:'چپ تصویر',rightSide:'راست تصویر',back:'استودیوی ABC'
};
const en = {
  eyebrow:'Studio · fictional preview',title:'Refine & compare',intro:'Adjust one side of the hair, compare with the original, and lock the version you want.',
  before:'Original',after:'Active version',pair:'Preview compared to original',beforeImg:'Original fictional model',afterImg:'Active fictional model version',
  edit:'Adjust hair tone',left:'Refine image left',right:'Refine image right',cancel:'Cancel change',lock:'Lock active version',reset:'Start a new rehearsal',
  foot:'Rehearsal only. No customer data or photo is accepted, and locking a version does not authorize a service.',
  waiting:'Loading the sample image…',ready:'The original is ready. Choose one side.',pending:'Preparing the edit. You can cancel it.',
  applied:'Edit applied. The other side is unchanged.',cancelled:'The last accepted version is shown.',locked:'Version locked. Late output cannot change it.',
  failed:'The sample did not load. Reload the page.',on:'refined',off:'unchanged',leftSide:'Image left',rightSide:'Image right',back:'ABC Studio'
};
const q = id => document.getElementById(id);
const buttons = ['left','right','cancel','lock','reset'];
const flow = createFlow();
let language = location.hash === '#en' ? 'en' : 'fa';
let status = 'waiting', base;
const areas = {left:[.327,.158,.057,.079],right:[.675,.145,.055,.073]};
const ctx = q('after').getContext('2d');
const img = new Image();

function draw() {
  if (!base) return;
  const {active} = flow.state();
  const data = new ImageData(new Uint8ClampedArray(base.data), base.width, base.height);
  for (const side of ['left','right']) {
    if (!active[side]) continue;
    const [cx,cy,rx,ry] = areas[side];
    const dx = cx * base.width, dy = cy * base.height;
    const a = rx * base.width, b = ry * base.height;
    for (let y = Math.max(0,Math.floor(dy-b)); y < Math.min(base.height,Math.ceil(dy+b)); y++) {
      for (let x = Math.max(0,Math.floor(dx-a)); x < Math.min(base.width,Math.ceil(dx+a)); x++) {
        const r = ((x-dx)/a)**2 + ((y-dy)/b)**2;
        if (r >= 1) continue;
        const i = 4*(y*base.width+x), strength = Math.min(1,(Math.sqrt(1-r))*1.6);
        data.data[i] = Math.min(255, data.data[i] + Math.round(71*strength));
        data.data[i+1] = Math.min(255, data.data[i+1] + Math.round(17*strength));
      }
    }
  }
  ctx.putImageData(data,0,0);
}
function render() {
  const t = language === 'fa' ? fa : en;
  const {active,pending,locked} = flow.state();
  document.documentElement.lang = language;
  document.documentElement.dir = language === 'fa' ? 'rtl' : 'ltr';
  document.title = 'ABC | ' + t.title;
  document.querySelectorAll('[data-t]').forEach(e => e.textContent = t[e.dataset.t]);
  document.querySelectorAll('[data-label]').forEach(e => e.setAttribute('aria-label', t[e.dataset.label]));
  const back=document.querySelector('nav a');
  back.textContent=t.back;
  back.href='../?rev=refine1#'+(language==='fa'?'men':'en');
  q('lang').textContent = language === 'fa' ? 'EN' : 'فارسی';
  q('lang').lang = language === 'fa' ? 'en' : 'fa';
  q('version').textContent = 'V' + active.id;
  for (const side of ['left','right']) {
    q(side+'-state').textContent = t[side+'Side'] + ' · ' + t[active[side] ? 'on' : 'off'];
    q(side+'-state').dataset.active = active[side];
    q(side).disabled = !base || locked || !!pending || active[side];
  }
  q('cancel').disabled = !base || locked || (!pending && !active.previous);
  q('lock').disabled = !base || locked || !active.previous;
  q('reset').disabled = !base;
  q('status').textContent = t[status];
  draw();
}
function action(id) {
  if (id === 'left' || id === 'right') {
    const token = flow.start(id);
    if (!token) return;
    status = 'pending'; render();
    setTimeout(() => { if (flow.complete(token)) { status = 'applied'; render(); } }, 1000);
  } else if (id === 'cancel' && flow.cancel()) {status = 'cancelled'; render();}
  else if (id === 'lock' && flow.lock()) {status = 'locked'; render();}
  else if (id === 'reset') {flow.reset(); status = 'ready'; render();}
}
for (const id of buttons) q(id).addEventListener('click', () => action(id));
q('lang').addEventListener('click', () => {language = language === 'fa' ? 'en' : 'fa'; render();});
img.onload = () => {
  try {
    for (const id of ['before','after']) {q(id).width = img.naturalWidth; q(id).height = img.naturalHeight;}
    const before = q('before').getContext('2d', {willReadFrequently:true});
    before.drawImage(img,0,0);
    base = before.getImageData(0,0,img.naturalWidth,img.naturalHeight);
    status = 'ready';
  } catch {status = 'failed'; base = undefined;}
  render();
};
img.onerror = () => {status = 'failed'; render();};
render();
img.src = '../assets/m0.webp';
