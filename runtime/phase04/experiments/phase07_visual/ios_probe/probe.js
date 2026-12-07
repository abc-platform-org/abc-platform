(() => {
  const canvas = document.querySelector("canvas");
  const config = JSON.parse(document.querySelector("#data").textContent);
  let authorized = false;
  let source = null;
  let started = false;

  function clear() {
    canvas.width = 1; canvas.height = 1; canvas.hidden = true;
    return true;
  }

  async function decode(bytes, shape) {
    let image, rgba;
    const scratch = document.createElement("canvas");
    const rgb = new Uint8Array(shape.width * shape.height * 3);
    try {
      image = await createImageBitmap(new Blob([bytes], {type: shape.mime}));
      if (image.width !== shape.width || image.height !== shape.height) throw Error("dimension mismatch");
      scratch.width = shape.width; scratch.height = shape.height;
      const ctx = scratch.getContext("2d");
      ctx.drawImage(image, 0, 0);
      rgba = ctx.getImageData(0, 0, shape.width, shape.height).data;
      for (let i = 0; i < shape.width * shape.height; i++) {
        if (rgba[i * 4 + 3] !== 255) throw Error("opaque fixture required");
        rgb.set(rgba.subarray(i * 4, i * 4 + 3), i * 3);
      }
      return {rgb, width: shape.width, height: shape.height};
    } catch (error) { rgb.fill(0); throw error; }
    finally { rgba?.fill(0); scratch.width = scratch.height = 1; image?.close(); }
  }

  function paint(rgb, width, height) {
    canvas.width = width; canvas.height = height;
    const ctx = canvas.getContext("2d"), frame = ctx.createImageData(width, height);
    for (let i = 0; i < width * height; i++) {
      frame.data.set(rgb.subarray(i * 3, i * 3 + 3), i * 4);
      frame.data[i * 4 + 3] = 255;
    }
    try { ctx.putImageData(frame, 0, 0); canvas.hidden = false; }
    finally { frame.data.fill(0); }
  }

  // The document accepts no user files or web input. Native computes the digest
  // from bytes of a fixed bundled sample before invoking this isolated entry point.
  const intake = makePrivateIntake({
    assetIndex: config.assets, context: () => ({offline: authorized, visible: !document.hidden}),
    allowHost: () => document.URL === "about:blank", digest: () => source,
    normalize: decode, compute: runTrial, paint, clear
  });
  window.abcClear = () => { authorized = false; source = null; intake.purge(); };
  document.addEventListener("visibilitychange", () => { if (document.hidden) window.abcClear(); });
  window.addEventListener("pagehide", window.abcClear);
  window.abcRun = async (encoded, mime, digest, variant) => {
    if (started || document.hidden || document.URL !== "about:blank" ||
        !/^[0-9a-f]{64}$/.test(digest) || !["image/png", "image/jpeg"].includes(mime) ||
        !["COPPER", "ASH"].includes(variant) || encoded.length > 512 * 1024) {
      return "NATIVE_CONTEXT_REJECTED";
    }
    started = true; authorized = true; source = digest;
    const bytes = Uint8Array.from(atob(encoded), c => c.charCodeAt(0));
    try {
      const result = await intake.open(new File([bytes], "ABC-synthetic", {type: mime}), {variant});
      return result.status;
    } finally {
      authorized = false; source = null; bytes.fill(0);
    }
  };
})();
