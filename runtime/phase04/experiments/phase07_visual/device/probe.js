"use strict";
(() => {
  const data = JSON.parse(document.getElementById("manifest").textContent);
  const ui = Object.fromEntries(
    ["fixture", "variant", "run", "reject", "suite", "comparison", "source", "preview", "status", "receipt"]
      .map(id => [id, document.getElementById(id)])
  );
  const controls = [ui.fixture, ui.variant, ui.run, ui.reject, ui.suite];
  const intakeLabels = {
    UNDEREXPOSED: "نور ناکافی",
    INSUFFICIENT_DETAIL: "تاری تصویر",
    INSUFFICIENT_RESOLUTION: "ابعاد ناکافی",
    OVEREXPOSED: "نور بیش‌ازحد",
  };
  const [width, height] = data.size;

  function setStatus(message, kind = "") {
    ui.status.textContent = message;
    ui.status.dataset.kind = kind;
  }

  function clearPreview() {
    ui.comparison.hidden = true;
    ui.source.removeAttribute("src");
    ui.preview.removeAttribute("src");
  }

  function decode(uri) {
    return new Promise((resolve, reject) => {
      const image = new Image();
      image.onload = () => {
        try {
          if (image.naturalWidth !== width || image.naturalHeight !== height) {
            throw new Error("unexpected_image_size");
          }
          const canvas = document.createElement("canvas");
          canvas.width = width;
          canvas.height = height;
          const ctx = canvas.getContext("2d");
          if (!ctx) throw new Error("canvas_unavailable");
          ctx.drawImage(image, 0, 0);
          resolve(ctx.getImageData(0, 0, width, height).data);
        } catch (error) {
          reject(error);
        }
      };
      image.onerror = () => reject(new Error("image_decode_failed"));
      image.src = uri;
    });
  }

  function compare(source, candidate, editable, protectedPixels) {
    // Compare pixels as decoded on this browser; do not accept prefilled counts.
    let inside = 0, outside = 0, guarded = 0;
    for (let offset = 0; offset < source.length; offset += 4) {
      const different = source[offset] !== candidate[offset]
        || source[offset + 1] !== candidate[offset + 1]
        || source[offset + 2] !== candidate[offset + 2]
        || source[offset + 3] !== candidate[offset + 3];
      if (!different) continue;
      if (editable[offset] === 255) inside++;
      else outside++;
      if (protectedPixels[offset] === 255) guarded++;
    }
    return [inside, outside, guarded];
  }

  async function assess(key, test) {
    const start = performance.now();
    const [original, candidate, editable, protectedPixels] = await Promise.all(
      [data.sources[test.fixture], test.image, ...data.masks].map(decode)
    );
    const [inside, outside, protectedCount] = compare(original, candidate, editable, protectedPixels);
    const decision = inside > 0 && outside === 0 && protectedCount === 0 ? "REVIEW_ONLY" : "REJECTED";
    const actual = [inside, outside, protectedCount];
    const matches = decision === test.decision && actual.every((value, index) => value === test.expected[index]);
    return {key, decision, matches, duration_ms: Math.round((performance.now() - start) * 10) / 10,
      changed_inside: inside, changed_outside: outside, changed_protected: protectedCount};
  }

  async function withControls(task) {
    controls.forEach(control => { control.disabled = true; });
    clearPreview();
    setStatus("در حال بررسی روی این دستگاه…");
    try {
      await task();
    } catch {
      clearPreview();
      ui.receipt.value = "";
      setStatus("این نمایشگر نتوانست آزمون را کامل کند. نتیجه‌ای تأیید نشد.", "blocked");
    } finally {
      controls.forEach(control => { control.disabled = false; });
    }
  }

  ui.run.addEventListener("click", () => withControls(async () => {
    const fixture = ui.fixture.value;
    if (Object.prototype.hasOwnProperty.call(data.intake, fixture)) {
      const label = data.intake[fixture].issues.map(issue => intakeLabels[issue]).join("، ");
      setStatus("نیاز به عکس مجدد: " + label + "؛ پیش‌نمایش نمایش داده نشد.", "blocked");
      return;
    }
    const key = fixture + ":" + ui.variant.value;
    const test = data.cases[key];
    const observed = await assess(key, test);
    if (!observed.matches || observed.decision !== "REVIEW_ONLY") {
      setStatus("پیش‌نمایش به‌علت مغایرت با مرزهای مورد انتظار نمایش داده نشد.", "blocked");
      return;
    }
    ui.source.src = data.sources[fixture];
    ui.preview.src = test.image;
    ui.comparison.hidden = false;
    setStatus("نمونه قابل بررسی است. تغییر بیرون ناحیه و ناحیهٔ محافظت‌شده: صفر.", "good");
  }));

  ui.reject.addEventListener("click", () => withControls(async () => {
    const observed = await assess("PROTECTED_CONTROL", data.cases.PROTECTED_CONTROL);
    if (observed.matches) setStatus("خطای عمدی درست رد شد: یک پیکسل محافظت‌شده تغییر کرده بود.", "good");
    else setStatus("نتیجهٔ کنترل خطا با انتظار تطابق نداشت؛ هیچ پیش‌نمایشی نمایش داده نشد.", "blocked");
  }));

  ui.suite.addEventListener("click", () => withControls(async () => {
    ui.receipt.value = "";
    const results = [];
    for (const [key, test] of Object.entries(data.cases)) results.push(await assess(key, test));
    const passed = results.every(item => item.matches);
    const evidence = {version: data.version, baseline: data.baseline, result: passed ? "BROWSER_PROBE_PASS" : "BROWSER_PROBE_FAIL",
      metrics_scope: "PRECOMPUTED_SYNTHETIC_PIXEL_DECODE_ONLY",
      viewport: {width: window.innerWidth, height: window.innerHeight},
      pixel_checks: results, intake_replay: data.intake, customer_release: false};
    ui.receipt.value = JSON.stringify(evidence, null, 2);
    setStatus(passed
      ? "۵ بررسی پیکسلی درست بود: ۴ نتیجهٔ قابل بررسی و ۱ رد عمدی. رسید پایین صفحه آماده است."
      : "دست‌کم یک بررسی رد شد. رسید پایین صفحه آماده است.", passed ? "good" : "blocked");
  }));

  for (const chooser of [ui.fixture, ui.variant]) chooser.addEventListener("change", () => {
    clearPreview();
    setStatus("انتخاب عوض شد. «بررسی این حالت» را بزنید.");
  });

  document.getElementById("version").textContent = data.version;
  controls.forEach(control => { control.disabled = false; });
  setStatus("آماده است. «اجرای همهٔ آزمون‌ها» را بزنید.");
})();
