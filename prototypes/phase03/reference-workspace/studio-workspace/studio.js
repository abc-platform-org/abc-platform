'use strict';
(() => {
  const $=(s,el=document)=>el.querySelector(s);
  const app=$('#app');
  const defaults={page:'studio',lang:'fa',profile:'w',mode:'compare',look:1,split:50,zoom:false,private:false,category:'hair',filter:'all',saved:false,note:'',query:'',intensity:70,sharp:60,contrast:50,palette:1, horizon:'low'};
  const state={...defaults,favorites:new Set()};
  const tr=(fa,en)=>state.lang==='fa'?fa:en;
  const k=(fa,en)=>[fa,en];
  const words={
    studio:k('استودیوی هوش مصنوعی','AI Studio'),home:k('خانه','Home'),calendar:k('تقویم','Calendar'),
    clients:k('مشتریان','Clients'),pos:k('فروش و صندوق','Sales / POS'),team:k('تیم','Team'),services:k('خدمات','Services'),
    marketing:k('بازاریابی','Marketing'),stock:k('موجودی','Inventory'),reports:k('تحلیل و گزارش‌ها','Analytics'),
    automation:k('اتوماسیون','Automations'),reviews:k('نظرات','Reviews'),settings:k('تنظیمات','Settings'),
    transform:k('تغییر ظاهر','Transform'),try:k('تست روی چهره','Try On'),compare:k('مقایسه','Compare'),inspire:k('الهام‌بخش','Inspiration')
  };
  const labels=['home','calendar','studio','clients','pos','team','services','marketing','stock','reports','automation','reviews','settings'];
  const icons={home:'M3 11 12 3l9 8v9h-6v-6H9v6H3z',calendar:'M4 5h16v15H4zM4 9h16M8 3v4m8-4v4',studio:'M12 2l2.7 7.3L22 12l-7.3 2.7L12 22l-2.7-7.3L2 12l7.3-2.7z',clients:'M7 9a3 3 0 1 1 6 0 3 3 0 0 1-6 0zm-3 11v-2a6 6 0 0 1 12 0v2m1-12a3 3 0 0 1 0 6m2 2 2 4',pos:'M3 8h18v12H3zM3 12h18m-15 4h4',team:'M8 6a3 3 0 1 0 .1 0M3 20a6 6 0 0 1 12 0m3-11h4m-2-2v4',services:'m4 4 16 16M20 4 4 20M3 3a3 3 0 1 0 3 3M21 3a3 3 0 1 1-3 3',marketing:'M4 10v4h5l10 4V6L9 10zm3 4 2 6h3l-1-5',stock:'m3 8 9-5 9 5v9l-9 5-9-5zm0 0 9 5 9-5m-9 5v9',reports:'M4 20h16M7 16v-4m5 4V6m5 10V9',automation:'m13 2-9 12h7l-1 8 10-13h-7z',reviews:'M20.5 5a5 5 0 0 0-7 0L12 6.5 10.5 5a5 5 0 0 0-7 7L12 21l8.5-9a5 5 0 0 0 0-7z',settings:'M5 7h14M5 12h14M5 17h14M8 5v4m8 1v4m-5 1v4'};
  const ic=(x)=>'<svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.45" stroke-linecap="round" stroke-linejoin="round"><path d="'+icons[x]+'"/></svg>';
  const T=key=>tr(...words[key]);
  const model=p=>p==='w'?{
    name:k('مراجعه‌کنندهٔ نمونه ۰۱','Sample client 01'),service:k('رنگ مو','Hair color'),looks:[k('نمای اولیه','Original'),k('بالیاژ ملایم','Soft balayage'),k('مسی گرم','Warm copper')],
    tags:[k('مبنا','Baseline'),k('تناژ گرم','Warm tones'),k('تناژ مسی','Copper tones')]
  }:{name:k('مراجعه‌کنندهٔ نمونه ۰۲','Sample client 02'),service:k('کوتاهی','Haircut'),looks:[k('نمای اولیه','Original'),k('کوتاهی بافت‌دار','Textured crop'),k('حالت کلاسیک','Classic sweep')],tags:[k('مبنا','Baseline'),k('بافت‌دار','Textured'),k('کلاسیک','Classic')]};
  const pic=(p,n)=>'assets/'+p+n+'.webp';
  const current=()=>model(state.profile);
  const activeName=()=>tr(...current().looks[state.look]);
  const md=(key)=>state.mode===key?' aria-pressed="true"':' aria-pressed="false"';
  const img=(p,n,alt='',extra='')=>'<img src="'+pic(p,n)+'" alt="'+alt+'" '+extra+'>';
  const esc=(x)=>String(x).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const nav=()=>'<aside class="rail" aria-label="'+tr('پیمایش اصلی','Main navigation')+'"><div class="logo" dir="ltr">ABC<span>✦</span><small>BEAUTY × AI × BUSINESS</small></div><nav>'+labels.map(i=>'<button type="button" data-nav="'+i+'" class="'+(state.page===i?'nav-active':'')+'" '+(state.page===i?'aria-current="page"':'')+'>'+ic(i)+'<span>'+T(i)+'</span></button>').join('')+'</nav><div class="rail-story"><span class="star">✦</span><strong>'+tr('ایده تا انتخاب','From idea to choice')+'</strong><p>'+tr('استودیوی زیبایی برای گفت‌وگوی بهتر در سالن.','A studio for better salon consultations.')+'</p></div><div class="who">'+img('w',0)+'<div><b>'+tr('مدیریت نمونه','Sample manager')+'</b><small>'+tr('حساب نمایشی','Demo account')+'</small></div></div></aside>';
  const top=()=>'<header class="top"><form id="search" role="search"><label class="sr" for="q">'+tr('جست‌وجوی نمونه','Search demo')+'</label><span aria-hidden="true">⌕</span><input id="q" name="q" type="search" maxlength="48" placeholder="'+tr('جست‌وجوی مشتری، سبک، خدمت…','Search clients, styles, services…')+'" value="'+esc(state.query)+'"><button type="submit">'+tr('جست‌وجو','Search')+'</button></form><div class="top-actions"><button data-act="new" class="copper">'+tr('جدید +','+ New')+'</button><button data-act="lang" lang="'+(state.lang==='fa'?'en':'fa')+'">'+tr('EN','فارسی')+'</button><button class="branch" data-act="branch">'+tr('شعبهٔ نمونه','Sample branch')+'</button></div></header>';
  const refinementLink=()=>globalThis.ABC_COLOR_TRIAL?"":'<a class="refine-link" href="refinement/?rev=1'+(state.lang==='en'?'#en':'')+'">'+tr('تمرین اصلاح و مقایسه','Refine & compare rehearsal')+'</a>';
  const title=()=>'<section class="studio-title"><div><p class="mini">'+tr('محیط آزمایشی · بدون دادهٔ مشتری','Review only · no client data')+'</p><h1><span class="star">✦</span> '+T('studio')+'</h1><p>'+tr('از الهام تا انتخاب، برای هر سبک در سالن','From inspiration to informed choice, in the salon.')+'</p></div><div class="toolrow"><button data-act="export">'+tr('دریافت خلاصه','Download summary')+'</button><button data-act="role" aria-pressed="'+state.private+'">'+(state.private?tr('نمای مشترک','Shared view'):tr('نمای متخصص','Specialist view'))+'</button><button class="primary" data-act="save">'+tr('ذخیرهٔ انتخاب نمونه','Save sample choice')+'</button></div></section>';
  const bars=()=>'<div class="modebars card"><div class="tabs" role="group" aria-label="'+tr('گروه خدمت','Service group')+'">'+[['hair',k('مو','Hair')],['beard',k('ریش','Beard')],['skin',k('پوست','Skin')],['makeup',k('آرایش','Makeup')],['nails',k('ناخن','Nails')],['grooming',k('اصلاح','Grooming')],['style',k('استایل','Style')]].map(([id,txt])=>'<button data-cat="'+id+'" aria-pressed="'+(state.category===id)+'">'+tr(...txt)+'</button>').join('')+'</div><div class="tabs" role="group" aria-label="'+tr('حالت استودیو','Studio mode')+'">'+['transform','try','compare','inspire'].map(id=>'<button data-mode="'+id+'"'+md(id)+'>'+T(id)+'</button>').join('')+'</div></div>';
  const controls=()=>'<aside class="settings"><section class="card pad"><h2><b class="number">۱</b> '+tr('مشتری','Client')+'</h2><div class="client">'+img(state.profile,0)+'<div><strong>'+tr(...current().name)+'</strong><small>'+tr('پروفایل ساختگی · بدون دادهٔ شخصی','Fictional profile · no personal data')+'</small></div></div><label for="profile" class="sr">'+tr('پروفایل نمونه','Sample profile')+'</label><select id="profile" data-setting="profile"><option value="w" '+(state.profile==='w'?'selected':'')+'>'+tr('نمونهٔ رنگ مو','Hair color sample')+'</option><option value="m" '+(state.profile==='m'?'selected':'')+'>'+tr('نمونهٔ کوتاهی مردانه','Men’s haircut sample')+'</option></select></section><section class="card pad"><h2><b class="number">۲</b> '+tr('خدمت و سبک','Service & style')+'</h2><div class="field"><span>'+tr('خدمت','Service')+'</span><strong>'+tr(...current().service)+'</strong></div><label for="lookSelect">'+tr('ظاهر نمونه','Sample look')+'</label><select id="lookSelect" data-setting="look">'+current().looks.map((n,i)=>'<option value="'+i+'" '+(i===state.look?'selected':'')+'>'+tr(...n)+'</option>').join('')+'</select><div class="swatches" role="group" aria-label="'+tr('پالت نمونه','Sample palette')+'">'+[k('تیره','Dark'),k('گرم','Warm'),k('مسی','Copper'),k('خنثی','Neutral')].map((n,i)=>'<button class="swatch sw-'+i+'" data-swatch="'+i+'" aria-label="'+tr(...n)+'" aria-pressed="'+(state.palette===i)+'"></button>').join('')+'</div></section><section class="card pad"><h2><b class="number">۳</b> '+tr('تنظیمات پیش‌نمایش','Preview controls')+'</h2>'+[['intensity',k('شدت نمایش','Display intensity')],['sharp',k('اشباع رنگ','Saturation')],['contrast',k('کنتراست','Contrast')]].map(([id,n])=>'<label class="slider-lbl" for="'+id+'"><span>'+tr(...n)+'</span><output id="'+id+'Num" dir="ltr">'+state[id]+'%</output></label><input type="range" min="0" max="100" id="'+id+'" data-adjust="'+id+'" value="'+state[id]+'">').join('')+'<p class="mini">'+tr('کنترل‌های تصویری محلی‌اند؛ درمان یا تولید مدل نیست.','Local display controls only; no treatment or generation.')+'</p><button class="primary fill" data-act="sample">'+tr('نمایش نمونه‌های آماده','Show prepared samples')+' ✦</button></section></aside>';
  const portraitLayers=()=>'<div class="photo-layer before-layer">'+img(state.profile,0,tr('ظاهر اولیهٔ مدل ساختگی','Original fictional model preview'),'class="before"')+'</div><div class="photo-layer after-layer">'+img(state.profile,state.look,tr('ظاهر نمونهٔ انتخاب‌شده','Selected fictional look'),'class="after"')+'</div>';
  // The optional phase-07 hair-color adapter owns its preview and lifecycle.
  const trialSlot=()=>state.profile==='w'&&globalThis.ABC_COLOR_TRIAL
    ?'<div id="abc-color-slot"></div>':'';
  const board=()=>'<section class="canvas-col" aria-label="'+tr('بوم مقایسهٔ ظاهر','Look comparison canvas')+'">'+trialSlot()+'<div class="card canvas"><div id="portrait" class="portrait '+(state.zoom?'zoomed':'')+' '+(state.mode==='compare'?'split':'single')+(state.profile==='m'?' male':'')+'">'+portraitLayers()+'<span class="photo-tag left">'+tr('قبل','Before')+'</span><span class="photo-tag right">'+tr('نمونهٔ سبک','Sample look')+'</span><span id="divider" aria-hidden="true"><b>↔</b></span><label for="split" class="sr">'+tr('میزان نمایش قبل و بعد','Before and after split')+'</label><input id="split" class="photo-slider" type="range" min="0" max="100" value="'+state.split+'" '+(state.mode==='compare'?'':'hidden')+'></div><div class="canvas-tools"><button data-act="zoom" aria-pressed="'+state.zoom+'">⌕ '+tr(state.zoom?'اندازهٔ اصلی':'بزرگ‌نمایی',state.zoom?'Fit':'Zoom')+'</button><button data-mode="compare"'+md('compare')+'>◫ '+tr('قبل و بعد','Before / After')+'</button><button data-act="wide">'+tr('نمای بزرگ','Expanded view')+'</button>'+refinementLink()+'</div></div><div class="lower"><section class="card pad"><h2>'+tr('الهام از سبک‌ها','Style inspiration')+'</h2><div class="smallpics">'+[1,2].map(i=>'<button data-look="'+i+'" aria-label="'+tr(...current().looks[i])+'">'+img(state.profile,i)+'</button>').join('')+'</div></section><section class="card pad"><h2>'+tr('پالت رنگ','Color palette')+'</h2><div class="swatches">'+[0,1,2,3].map(i=>'<span class="swatch sw-'+i+'"></span>').join('')+'</div><p class="mini">'+tr('نمایش مرجع، نه فرمول رنگ','Visual reference, not a formula')+'</p></section></div></section>';
  const gallery=()=>'<aside class="gallery"><section class="card pad"><div class="panel-title"><h2>'+tr('گالری سبک‌ها','Look gallery')+'</h2><small>'+tr('تصاویر نمونه','Sample images')+'</small></div><div class="tabs compact"><button data-filter="all" aria-pressed="'+(state.filter==='all')+'">'+tr('همه','All')+'</button><button data-filter="fav" aria-pressed="'+(state.filter==='fav')+'">'+tr('علاقه‌مندی‌ها','Favorites')+'</button></div><div class="looks">'+[1,2,0].filter(i=>state.filter==='all'||state.favorites.has(state.profile+i)).map(i=>'<article class="look '+(state.look===i?'selected':'')+'"><button class="look-image" data-look="'+i+'" aria-pressed="'+(state.look===i)+'">'+img(state.profile,i,tr(...current().looks[i]))+'<span>'+tr(...current().looks[i])+'</span></button><button class="heart" aria-label="'+tr('علاقه‌مندی: ','Favorite: ')+tr(...current().looks[i])+'" aria-pressed="'+state.favorites.has(state.profile+i)+'" data-fav="'+i+'">'+(state.favorites.has(state.profile+i)?'♥':'♡')+'</button></article>').join('')+(state.filter==='fav'&&![0,1,2].some(i=>state.favorites.has(state.profile+i))?'<p>'+tr('هنوز سبکی نشان نشده.','No saved favorites yet.')+'</p>':'')+'</div></section><section class="card pad"><h2>'+tr('جزئیات سبک','Look details')+'</h2><b>'+activeName()+'</b><p class="mini">'+tr(...current().tags[state.look])+' · '+tr('نمایش ساختگی','Fictional preview')+'</p><p>'+tr('تصویر برای مقایسهٔ بصری است؛ نتیجهٔ واقعی را تضمین نمی‌کند.','Visual comparison only; not a real result guarantee.')+'</p><button class="primary fill" data-act="save">'+tr('انتخاب همین ظاهر','Select this look')+'</button></section></aside>';
  const studio=()=>title()+bars()+(state.private?'<section class="special card pad"><h2>'+tr('نمای اختصاصی متخصص · آزمایشی','Specialist-only projection · demo')+'</h2><p>'+tr('انتخاب ظاهر مجوز اجرا نیست. شواهد، امکان‌سنجی و بازبینی متخصص هنوز تأیید نشده‌اند.','Selecting a look does not authorize performance. Evidence and specialist review are unverified.')+'</p><button data-act="role">'+tr('بازگشت به نمای مشترک','Return to shared view')+'</button></section>':state.category!=='hair'?'<section class="card pad"><h2>'+tr('این گروه خدمت هنوز فعال نیست','This service group is not enabled')+'</h2><p>'+tr('در این نسخه فقط نمونه‌های تصویری مو آماده‌اند.','Only sample hair visuals are available in this version.')+'</p><button data-cat="hair" class="primary">'+tr('بازگشت به مو','Back to hair')+'</button></section>':'<div class="workbench">'+controls()+board()+gallery()+'</div>');
  const pulse=globalThis.ABC_FIXTURE_PULSE;
  const backedPulse=Boolean(pulse?.schema==='abc.phase10.home-pulse-snapshot.v1'
    && pulse.synthetic===true && pulse.online===false && pulse.fixtureUnit==='XTS'
    && pulse.periodRevenue===null && /^[0-9a-f]{64}$/.test(pulse.sourceSha256)
    && [pulse.appointments,pulse.fixtureNetMinor,pulse.notices,pulse.lowStock].every(Number.isSafeInteger));
  const metric=(value)=>backedPulse?new Intl.NumberFormat(state.lang==='fa'?'fa-IR':'en').format(value):'—';
  const pulseCards=()=>[
    ['fixture-net',k('خالص دفتر آزمایشی، واحد خرد XTS','Fixture journal net, XTS minor units'),metric(pulse?.fixtureNetMinor)],
    ['appointments',k('نوبت‌های بازهٔ آزمایشی','Appointments in fixture window'),metric(pulse?.appointments)],
    ['notices',k('اعلان‌های داخلی نمونه','Fixture internal notices'),metric(pulse?.notices)],
    ['low-stock',k('هشدارهای موجودی نمونه','Fixture low-stock notices'),metric(pulse?.lowStock)],
    ['period-revenue',k('درآمد تسویه‌شدهٔ بازه','Settled revenue for period'),'—'],
  ];
  const pulseWindow=()=>backedPulse?'<p class="mini">'+tr('بازهٔ نوبت (تهران): ','Appointment window (Tehran): ')
    +'<bdi dir="ltr">'+esc(pulse.windowStart)+' → '+esc(pulse.windowEnd)+'</bdi></p>':'';
  const home=()=>'<section class="hero"><div><span class="mini">'+tr('داشبورد نمونه · اطلاعات ساختگی','Sample dashboard · fictional data')+'</span><h1>'+tr('صبح بخیر، سارا','Good morning, Sara')+'</h1><p>'+tr('استودیو و برنامهٔ امروز سالن، در یک نگاه.','Your studio and salon day, in one place.')+'</p></div><section class="assistant card pad"><h2><span class="star">✦</span> '+tr('دستیار ABC','ABC assistant')+'</h2><p>'+tr('میان‌برهای پیشنهادی برای این نمای نمونه','Shortcuts for this sample workspace')+'</p><button data-nav="studio">'+tr('بازکردن استودیو','Open studio')+'</button></section></section><section class="card pad metrics" aria-label="'+tr('شاخص‌های ساختگی','Fictional indicators')+'"><div class="panel-title"><h2>'+tr('وضعیت نمونهٔ کسب‌وکار','Sample business pulse')+'</h2><small>'+tr('آمار واقعی نیست','Not live data')+'</small></div><div class="metric-grid">'+pulseCards().map(([id,label,value],i)=>'<article data-pulse="'+id+'"><span class="metric-icon">'+['↗','▦','◉','◇','◈'][i]+'</span><div><b dir="ltr">'+value+'</b><small>'+tr(...label)+'</small></div></article>').join('')+'</div>'+pulseWindow()+'<p class="mini">'+(backedPulse?tr('منبع: رسیدهای ساختگی این نسخه؛ تسویهٔ واقعی موجود نیست.','Source: fictional receipts for this build; real settlement is unavailable.'):tr('شاهد آزمایشی پیدا نشد؛ مقدار جایگزین نمایش داده نمی‌شود.','Fixture evidence unavailable; no fallback figures are shown.'))+'</p></section><div class="home-grid"><section class="card pad"><h2>'+tr('برنامهٔ نمونهٔ امروز سالن','Sample schedule for today')+'</h2>'+[k('مشاورهٔ رنگ','Color consultation'),k('کوتاهی','Haircut'),k('آزمون سبک','Style review')].map((n,i)=>'<div class="appointment"><time dir="ltr">'+['09:00','10:30','12:00'][i]+'</time>'+img(i===1?'m':'w',i===2?2:0)+'<span>'+tr(...n)+'</span><small>'+tr('نمونه','Sample')+'</small></div>').join('')+'<button data-nav="calendar">'+tr('مشاهدهٔ تقویم','View calendar')+'</button></section><section class="card pad"><h2><span class="star">✦</span> '+T('studio')+'</h2><button class="home-portrait" data-nav="studio" aria-label="'+tr('ورود به استودیو','Open studio')+'">'+img('w',0)+img('w',1)+'</button><button class="primary fill" data-nav="studio">'+tr('ورود به استودیو','Open studio')+'</button></section><section class="card pad"><h2>'+tr('فرصت‌های امروز','Today’s opportunities')+'</h2>'+[k('ظرفیت خالی نمونه','Sample availability'),k('بازگشت مشتری نمونه','Sample rebooking'),k('مرور درخواست‌های نمونه','Sample demand review')].map((n,i)=>'<div class="opportunity"><span>'+['◈','✦','↗'][i]+'</span><b>'+tr(...n)+'</b><button data-act="preview">'+tr('مشاهده','View')+'</button></div>').join('')+'</section></div><section class="card pad salon-status"><div class="panel-title"><h2>'+tr('نمونهٔ چیدمان وضعیت سالن','Illustrative salon-status layout')+'</h2><small>'+tr('نمایش ساختگی، نه دادهٔ زنده','Illustrative, not live')+'</small></div><div class="salon-status-grid">'+[[3,k('مشتری حاضر','In the salon'),'clients'],[2,k('در انتظار','Waiting'),'calendar'],[1,k('در انتظار پرداخت','Awaiting payment'),'pos'],[4,k('اعضای تیم','Team members'),'team']].map(([n,txt,icon])=>'<article>'+ic(icon)+'<b dir="ltr">'+n+'</b><span>'+tr(...txt)+'</span></article>').join('')+'</div></section><section class="card pad quick"><h2>'+tr('دسترسی سریع','Quick actions')+'</h2><div class="toolrow">'+['calendar','clients','pos','studio'].map(i=>'<button data-nav="'+i+'">'+ic(i)+T(i)+'</button>').join('')+'</div></section>';
  const other=()=>'<section class="card pad unavailable"><h1>'+T(state.page)+'</h1><p>'+tr('این بخش در معماری سالن تعریف شده، اما در نسخهٔ بازبینی به دادهٔ واقعی یا عملیات اجرایی متصل نیست.','This area is mapped in the salon architecture but not wired to live data or operations in this review build.')+'</p><button data-nav="home" class="primary">'+tr('بازگشت به خانه','Back to home')+'</button></section>';
  function render(){
    document.documentElement.lang=state.lang;document.documentElement.dir=state.lang==='fa'?'rtl':'ltr';
    const af=document.activeElement, keys=af&&Object.entries(af.dataset).find(([k])=>['nav','act','cat','mode','look','fav','filter','swatch','setting'].includes(k));
    globalThis.ABC_COLOR_TRIAL?.unmount();
    app.innerHTML='<div class="shell">'+nav()+'<main>'+top()+'<div class="notice" id="notice" role="status" aria-live="polite"></div>'+(state.page==='studio'?studio():state.page==='home'?home():other())+'<footer><b dir="ltr">ABC</b><span>'+tr('نسخهٔ بازبینی طراحی · بدون عملیات واقعی','Design review · no real operations')+'</span></footer></main></div><dialog id="wide" aria-labelledby="wide-title"><h2 id="wide-title">'+tr('نمای بزرگ نمونه','Expanded sample')+'</h2>'+(state.profile==='m'?'<div class="portrait male expanded" role="img" aria-label="'+activeName()+'">'+portraitLayers()+'</div>':img(state.profile,state.look,activeName()))+'<button data-act="close">'+tr('بستن','Close')+'</button></dialog><dialog id="confirm" aria-labelledby="confirm-title"><h2 id="confirm-title">'+tr('نمای اختصاصی آزمایشی','Sample specialist view')+'</h2><p>'+tr('فقط وقتی صفحه از دید مشتری خارج شده ادامه بده. این پوشش نمایشی، احراز هویت نیست.','Continue only after moving the screen away from the client. This is not authentication.')+'</p><button data-act="enter-private" class="primary">'+tr('ادامه به نمای متخصص','Continue to specialist view')+'</button> <button data-act="close-confirm">'+tr('انصراف','Cancel')+'</button></dialog>';
    notice(state.note); update();
    globalThis.ABC_COLOR_TRIAL?.mount($('#abc-color-slot'),state.lang);
    globalThis.ABC_CALENDAR_PRODUCT?.mount({page:state.page,lang:state.lang,main:app.querySelector('main')});
    globalThis.ABC_PHASE10_LOCAL?.mount({page:state.page,lang:state.lang,main:app.querySelector('main'),navigate});
    if(keys){const target=[...app.querySelectorAll('button,select')].find(e=>e.tagName===af.tagName&&e.dataset[keys[0]]===keys[1]);if(target)target.focus({preventScroll:true});}
  }
  const notice=(s)=>{const el=$('#notice');el.textContent=s;el.hidden=!s;};
  function update(){
    const p=$('#portrait');if(!p)return;
    p.style.setProperty('--split', state.split+'%');
    p.dataset.edge=state.split<8?'left':state.split>92?'right':'middle';
    p.classList.toggle('before-narrow',state.split<22);
    p.classList.toggle('after-narrow',state.split>78);
    const range=$('#split');
    if(range)range.setAttribute('aria-valuetext',tr('قبل: ','Before: ')+state.split+tr('٪ · ','% · ')+tr('نمونهٔ سبک: ','Sample look: ')+(100-state.split)+tr('٪','%'));
    p.style.setProperty('--brightness', String(.72+state.intensity*.004));
    p.style.setProperty('--contrast', String(.75+state.contrast*.005));
    p.style.setProperty('--saturation', String(.6+state.sharp*.007));
    for(const id of ['intensity','sharp','contrast']) if($('#'+id+'Num'))$('#'+id+'Num').textContent=state[id]+'%';
  }
  const drop=()=>{state.private=false;state.note='';state.zoom=false;};
  function message(s){state.note=s;notice(s);}
  function navigate(page){drop();state.page=page;render();window.scrollTo(0,0);}
  function save(){state.saved=true;message(tr('ظاهر نمونه برای مرور همین جلسه انتخاب شد؛ رزرو یا اجرای خدمت ثبت نشد.','Sample look selected for this session; nothing was booked or authorized.'));}
  function download(){
    if(!state.saved){message(tr('اول یک ظاهر نمونه انتخاب کن.','Select a sample look first.'));return;}
    const obj={scope:'SYNTHETIC_UI_REVIEW_ONLY',profile:state.profile,look:state.look,approved:false,booking:false,real_client_data:false};
    const a=document.createElement('a');const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)+'\n'],{type:'application/json'}));
    a.href=url;a.download='abc-studio-sample-selection.json';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  app.addEventListener('click',e=>{
    const b=e.target.closest('button');if(!b)return;const d=b.dataset;
    if(d.nav){navigate(d.nav);return;}
    if(d.cat){state.category=d.cat;state.note='';render();return;}
    if(d.mode){state.mode=d.mode;state.note=d.mode==='try'?tr('تست روی چهره در این نسخه فقط مجموعهٔ نمونه است؛ عکس واقعی دریافت نمی‌شود.','Try On uses sample visuals only; no real photo is accepted.'):d.mode==='inspire'?tr('برای الهام، یکی از سبک‌های آماده را انتخاب کن.','Choose a curated sample for inspiration.'):'';render();return;}
    if(d.look){state.look=Number(d.look);state.saved=false;state.note='';render();return;}
    if(d.fav){const key=state.profile+d.fav;state.favorites.has(key)?state.favorites.delete(key):state.favorites.add(key);render();return;}
    if(d.filter){state.filter=d.filter;render();return;}
    if(d.swatch){state.palette=Number(d.swatch);render();return;}
    switch(d.act){
      case 'lang': state.lang=state.lang==='fa'?'en':'fa';state.note='';render();break;
      case 'role': if(state.private){state.private=false;render();}else $('#confirm').showModal();break;
      case 'enter-private': $('#confirm').close();state.private=true;state.note='';render();app.querySelector('.special h2')?.setAttribute('tabindex','-1');app.querySelector('.special h2')?.focus();break;
      case 'close-confirm': $('#confirm').close();break;
      case 'zoom': state.zoom=!state.zoom;render();break;
      case 'wide': $('#wide').showModal();break;
      case 'close': $('#wide').close();break;
      case 'save': save();break;
      case 'export': download();break;
      case 'sample': state.filter='all';state.mode='inspire';state.note=tr('گالری سبک‌های آماده نمایش داده شد؛ تولید تازه‌ای انجام نشد.','Prepared looks shown; no new generation occurred.');render();$('.gallery')?.scrollIntoView({block:'nearest'});break;
      case 'branch': message(tr('فقط شعبهٔ ساختگی در این نسخه وجود دارد.','Only the fictional sample branch is available.'));break;
      case 'new': case 'preview': message(tr('این عملیات در نسخهٔ بازبینی به سرویس واقعی متصل نیست.','This action is not connected to a real service in this review build.'));break;
    }
  });
  app.addEventListener('input',e=>{const x=e.target;if(x.id==='split'){state.split=Number(x.value);update();}else if(x.dataset.adjust){state[x.dataset.adjust]=Number(x.value);update();}});
  app.addEventListener('change',e=>{if(e.target.dataset.setting==='profile'){state.profile=e.target.value==='m'?'m':'w';state.look=1;state.saved=false;state.filter='all';state.split=50;render();}else if(e.target.dataset.setting==='look'){state.look=Number(e.target.value);state.saved=false;render();}});
  app.addEventListener('submit',e=>{e.preventDefault();if(e.target.id!=='search')return;state.query=String(new FormData(e.target).get('q')??'').trim();const q=state.query.toLowerCase();const match=labels.find(key=>q&&(T(key).toLowerCase().includes(q)||key.includes(q)));if(match)navigate(match);else message(tr('بخش مطابقی در نمونه پیدا نشد.','No matching section in the demo.'));});
  const links=new Map([['',{}],['#home',{page:'home'}],['#calendar',{page:'calendar'}],['#men',{profile:'m'}],['#en',{lang:'en',profile:'m'}]]);
  function applyLink(){
    const route=links.get(location.hash);
    if(!route)return;
    Object.assign(state,defaults,route);
    render();window.scrollTo(0,0);
  }
  window.addEventListener('hashchange',applyLink);
  if(links.has(location.hash))applyLink();else render();
})();
