(() => {
  const pack = JSON.parse(document.getElementById("abc-color-data").textContent);
  let teardown = () => {};
  const text = {
    fa: {
      heading:"آزمون رنگ مو", badge:"پردازش روی همین آیفون", help:"بازبینی خصوصی روی چهره‌های ساختگی؛ برای نمایش به مشتری تأیید نشده است.",
      file:"فایل ساختگی", portrait:"چهرهٔ مرجع", light:"موی روشن", curl:"موی فرِ ریز", fringe:"خط رویش نامنظم", png:"کنترل پیکسلی · PNG", jpg:"کنترل پیکسلی · JPEG", palette:"پالت", copper:"مسی گرم", ash:"خاکستری سرد",
      run:"اجرای آزمون رنگ", clear:"پاک‌کردن پیش‌نمایش", negative:"آزمون رد فایل دستکاری‌شده",
      before:"قبل", after:"بعد", fullBefore:"قبل کامل", fullAfter:"بعد کامل", softAsh:"دودی ملایم", visualBlocked:"پیش‌نمایش نمایش داده نشد؛ مرز رنگ نیاز به اصلاح دارد.", both:"مقایسه", compare:"حالت مقایسه", split:"میزان نمایش قبل و بعد", anchor:"از حالت پرواز استفاده کن و وای‌فای را هم خاموش کن؛ همین صفحه را باز نگه دار.",
      ready:"آمادهٔ آزمون آفلاین.", running:"در حال پردازش روی دستگاه…",
      ok:"آمادهٔ مقایسه: نواحی قفل‌شده و خارج از محدوده تغییر نکردند.",
      refused:"فایل دستکاری‌شده رد شد. پیش‌نمایشی وجود ندارد.", stopped:"آزمون متوقف شد و پیش‌نمایش پاک شد.",
      cleared:"پیش‌نمایش پاک شد؛ برای مقایسه دوباره آزمون را اجرا کن."
    },
    en: {
      heading:"Hair color trial", badge:"On-device processing", help:"Private review with bundled fictional portraits; not approved for client display.",
      file:"Synthetic file", portrait:"Reference portrait", light:"Light hair", curl:"Tight curls", fringe:"Irregular hairline", png:"Pixel control · PNG", jpg:"Pixel control · JPEG", palette:"Palette", copper:"Warm copper", ash:"Cool ash",
      run:"Run color trial", clear:"Clear preview", negative:"Test rejection of a modified file",
      before:"Before", after:"After", fullBefore:"Full before", fullAfter:"Full after", softAsh:"Soft ash", visualBlocked:"Preview withheld. The color transition needs review.", both:"Compare", compare:"Comparison mode", split:"Before / after split", anchor:"Turn on Airplane Mode and turn off Wi-Fi. Keep this page open.",
      ready:"Ready for the offline trial.", running:"Processing on this device…",
      ok:"Ready to compare. Locked and out-of-region pixels did not change.",
      refused:"Modified file rejected. No preview remains.", stopped:"Trial stopped and the preview was cleared.",
      cleared:"The preview was cleared. Rerun the trial to compare again."
    }
  };

  function mount(slot, language) {
    if (!slot) return;
    const t = language === "en" ? text.en : text.fa;
    slot.innerHTML = `<section class="card pad abc-trial" aria-labelledby="abc-trial-title">
      <div class="abc-trial-head"><h2 id="abc-trial-title">${t.heading}</h2><span>${t.badge}</span></div>
      <p>${t.help}</p><small class="mini"><bdi>${pack.version}</bdi></small>
      <div class="abc-trial-controls">
        <label>${t.file}<select id="abc-trial-sample"><option value="portrait">${t.portrait}</option><option value="light">${t.light}</option><option value="curl">${t.curl}</option><option value="fringe">${t.fringe}</option><option value="png">${t.png}</option><option value="jpg">${t.jpg}</option></select></label>
        <label>${t.palette}<select id="abc-trial-palette"><option value="COPPER">${t.copper}</option><option value="ASH">${t.ash}</option></select></label>
      </div>
      <div class="abc-trial-actions"><button class="primary" id="abc-trial-run" disabled>${t.run}</button>
        <button id="abc-trial-clear" disabled>${t.clear}</button></div>
      <p role="status" id="abc-trial-status"></p>
      <div id="abc-trial-result" hidden>
        <small class="mini"><bdi>${pack.version}</bdi></small>
        <div id="abc-trial-board" class="abc-trial-board" data-view="split" dir="ltr" style="--abc-side:50%">
          <canvas id="abc-trial-before" aria-label="${t.before}" width="1" height="1"></canvas>
          <canvas id="abc-trial-after" aria-label="${t.after}" width="1" height="1"></canvas>
          <span class="abc-trial-before">${t.before}</span><span class="abc-trial-after">${t.after}</span>
        </div>
        <div class="abc-trial-view" role="group" aria-label="${t.compare}">
          <button type="button" aria-pressed="false" id="abc-trial-full-before">${t.fullBefore}</button>
          <button type="button" aria-pressed="true" id="abc-trial-both">${t.both}</button>
          <button type="button" aria-pressed="false" id="abc-trial-full-after">${t.fullAfter}</button>
        </div>
        <label>${t.split}<input id="abc-trial-split" type="range" min="0" max="100" value="50" dir="ltr"></label>
      </div>
      <button id="abc-trial-negative" class="abc-trial-negative" disabled>${t.negative}</button>
    </section>`;
    const $ = id => slot.querySelector("#abc-trial-" + id);
    const status = $("status"), before = $("before"), after = $("after");
    const sample = $("sample"), palette = $("palette"), run = $("run"), negative = $("negative");
    const result = $("result"), slider = $("split"), clearBtn = $("clear");
    const controller = new AbortController();
    const listen = (target, name, fn) => target.addEventListener(name, fn, {signal:controller.signal});
    let epoch = 0, busy = false, input = null;
    const secure = () => window.isSecureContext && !!globalThis.crypto?.subtle && typeof createImageBitmap === "function";
    const context = () => ({offline:navigator.onLine === false && secure(), visible:!document.hidden && slot.isConnected});
    const allowed = () => context().offline && context().visible;
    const say = key => { status.dataset.result = key; status.textContent = t[key]; };
    const controls = () => { run.disabled = negative.disabled = !allowed() || busy; };
    const board = $("board");
    const ashOption = palette.querySelector?.('option[value="ASH"]');
    function updatePaletteLabel() {
      if(ashOption) ashOption.textContent = ["light","fringe"].includes(sample.value) ? t.softAsh : t.ash;
    }
    const views = [["before","full-before"],["split","both"],["after","full-after"]];
    function showView(name) {
      // Both full views are the actual canvases from the same run and never a gallery image.
      board.dataset.view = name;
      for(const [view,id] of views) $(id).setAttribute("aria-pressed", String(view === name));
      slider.parentElement.hidden = name !== "split";
      board.style.setProperty("--abc-side", name === "before" ? "100%" : name === "after" ? "0%" : slider.value + "%");
    }
    function resetView() {
      before.width = before.height = after.width = after.height = 1;
      result.hidden = true; clearBtn.disabled = true;
      slider.value = "50"; showView("split");
      input?.fill(0); input = null;
      return true;
    }
    function draw(canvas, rgb, width, height) {
      canvas.width = width; canvas.height = height;
      const ctx = canvas.getContext("2d"), frame = ctx.createImageData(width,height);
      try {
        for (let i = 0; i < width * height; i++) {
          frame.data.set(rgb.subarray(i*3,i*3+3), i*4);
          frame.data[i*4+3] = 255;
        }
        ctx.putImageData(frame,0,0);
      } finally { frame.data.fill(0); }
    }
    async function normalize(bytes, shape) {
      // The adapter checks exact content hash and header before this decoder.
      let image, rgba;
      const scratch = document.createElement("canvas");
      const rgb = new Uint8Array(shape.width*shape.height*3);
      try {
        image = await createImageBitmap(new Blob([bytes],{type:shape.mime}));
        if (image.width !== shape.width || image.height !== shape.height) throw Error("invalid size");
        scratch.width = shape.width; scratch.height = shape.height;
        const ctx = scratch.getContext("2d");
        ctx.drawImage(image,0,0);
        rgba = ctx.getImageData(0,0,shape.width,shape.height).data;
        for (let i=0;i<shape.width*shape.height;i++) {
          if(rgba[i*4+3]!==255) throw Error("nonopaque fixture");
          rgb.set(rgba.subarray(i*4,i*4+3),i*3);
        }
        // Only the intake owns this RGB buffer. Paint it only after its gates pass.
        return {rgb,width:shape.width,height:shape.height};
      } catch (error) { rgb.fill(0); throw error; }
      finally { rgba?.fill(0); scratch.width = scratch.height = 1; image?.close(); }
    }
    const intake = makePrivateIntake({
      assetIndex:pack.assets, context, allowHost:() => location.pathname === "/studio",
      digest:async bytes => [...new Uint8Array(await crypto.subtle.digest("SHA-256",bytes))]
        .map(v=>v.toString(16).padStart(2,"0")).join(""),
      normalize, compute(args) {
        input = args.rgb;
        return args.guidance?.portrait ? runReviewedPortrait(args,auditOutput) : runTrial(args);
      },
      paint(rgb,width,height) {
        draw(before,input,width,height); draw(after,rgb,width,height);
        result.hidden = false; clearBtn.disabled = false;
      }, clear:resetView
    });
    function reset(why) {
      epoch++; busy = false; intake.purge(); controls(); say(why);
    }
    async function execute(negativeTrial) {
      if (!allowed() || busy) return;
      const ticket = ++epoch;
      busy = true; controls(); say("running");
      let bytes;
      try {
        const item = pack.fixtures[negativeTrial ? "png" : sample.value];
        bytes = Uint8Array.from(atob(item.bytes), c=>c.charCodeAt(0));
        if (negativeTrial) bytes[bytes.length-1] ^= 1;
        const report = await intake.open(new File([bytes],item.name,{type:item.mime}),{variant:palette.value});
        if (ticket !== epoch) return;
        if (!allowed()) { reset("stopped"); return; }
        if (report.status === "LOCAL_SYNTHETIC_PREVIEW") say("ok");
        else if (report.status === "NOT_APPROVED_SYNTHETIC_FIXTURE") say("refused");
        else if (report.status === "VISUAL_REVIEW_BLOCKED") reset("visualBlocked");
        else reset("stopped");
      } catch { if (ticket === epoch) reset("stopped"); }
      finally {
        bytes?.fill(0);
        if(ticket === epoch) { busy = false; controls(); }
      }
    }
    listen(run,"click",()=>execute(false));
    listen(negative,"click",()=>execute(true));
    listen(clearBtn,"click",()=>reset("cleared"));
    listen(slider,"input",()=>showView("split"));
    for (const [view,id] of views) listen($(id),"click",()=>showView(view));
    listen(sample,"change",()=>{updatePaletteLabel();reset(allowed()?"ready":"anchor");});
    listen(palette,"change",()=>reset(allowed()?"ready":"anchor"));
    updatePaletteLabel();
    listen(window,"online",()=>reset("anchor"));
    listen(window,"offline",()=>reset(allowed()?"ready":"anchor"));
    listen(window,"pagehide",()=>reset("stopped"));
    listen(window,"pageshow",()=>reset(allowed()?"ready":"anchor"));
    listen(document,"visibilitychange",()=>reset(document.hidden?"stopped":allowed()?"ready":"anchor"));
    teardown = () => { controller.abort(); reset("stopped"); };
    reset(allowed()?"ready":"anchor");
  }
  globalThis.ABC_COLOR_TRIAL = {mount,unmount:()=>{teardown();teardown=()=>{};}};
})();
