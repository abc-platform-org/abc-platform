/** ABC-L07-01 — owner-consented, one-shot private raster intake.
 * The module does not invoke permissions, capture a camera, fetch, persist,
 * render or qualify an image. The local browser shell owns acquisition and
 * must revoke the session on consent withdrawal, page hiding, or user cancel.
 */
export const MAX_CAPTURE_EDGE = 1280;
export const MAX_CAPTURE_PIXELS = 1024 * 1024;
export const MIN_CAPTURE_EDGE = 64;

const ACCEPTED_ANALYSIS_REASONS = new Set([
  'QUALITY_VALIDATION_PENDING',
  'RETAKE_REQUIRED',
  'NO_RELIABLE_FACE',
  'FACE_TOO_DISTANT_FOR_STRANDS',
  'NO_RELIABLE_HAIR_CORE',
  'MULTIPLE_RELIABLE_FACES',
]);
const ANALYSIS_FIELDS = new Set([
  'decision','reason','elapsedMs','leftProtected','corePixels','uncertainPixels',
]);
const CONSENT_FIELDS = ['adult','privateLocal','noTraining'];
const nowDefault = () => Date.now();

function withheld(reason) {
  return Object.freeze({
    decision: 'WITHHELD',
    reason,
    analysisExecuted: false,
    captureAccepted: false,
    recolorExecuted: false,
    releaseAccepted: false,
  });
}

function dataFields(value) {
  if (value === null || typeof value !== 'object') return null;
  // Do not invoke getters on input or analyzer objects.
  return Object.getOwnPropertyDescriptors(value);
}

function field(ds, key) {
  const descriptor = ds?.[key];
  return descriptor && Object.hasOwn(descriptor,'value') ? descriptor.value : undefined;
}

function isClock(value) {
  return Number.isSafeInteger(value) && value >= 0;
}

function validConsent(c) {
  try {
    const entries = dataFields(c);
    return entries !== null && Reflect.ownKeys(entries).length === CONSENT_FIELDS.length &&
      CONSENT_FIELDS.every(key => field(entries,key) === true);
  } catch { return false; }
}

function erase(view) {
  // Byte ownership for submitted rasters transfers to this session, whether
  // the raster is accepted or rejected. No source File or physical copy is altered.
  if (view instanceof Uint8ClampedArray) {
    try { Uint8ClampedArray.prototype.fill.call(view,0); } catch { /* detached or unusable */ }
  }
}

function eraseUnexpectedOutput(output) {
  // A bad local analyzer cannot expose data through the result object.
  // Also clear typed color/pixel buffers it hands back in direct/common forms.
  try {
    const ds = dataFields(output);
    for (const key of ['rgba','pixels','imageData','image','preview','bitmap']) {
      const value = field(ds,key);
      if (value !== null && typeof value === 'object') {
        erase(value);
        if (typeof ImageData !== 'undefined' && value instanceof ImageData) erase(value.data);
        erase(field(dataFields(value),'data'));
        erase(field(dataFields(value),'rgba'));
      }
    }
  } catch { /* discard malformed or proxy objects without publishing their contents */ }
}

function normalizedAnalysis(result, pixels) {
  try {
    const entries = dataFields(result);
    if (!entries) return null;
    const keys = Reflect.ownKeys(entries);
    if (keys.length !== ANALYSIS_FIELDS.size || !keys.every(key => ANALYSIS_FIELDS.has(key))) return null;
    const reason = field(entries,'reason');
    const elapsedMs = field(entries,'elapsedMs');
    const corePixels = field(entries,'corePixels');
    const uncertainPixels = field(entries,'uncertainPixels');
    if (
      field(entries,'decision') !== 'WITHHELD' ||
      field(entries,'leftProtected') !== true ||
      !ACCEPTED_ANALYSIS_REASONS.has(reason) ||
      !Number.isSafeInteger(elapsedMs) || elapsedMs < 0 || elapsedMs > 120000 ||
      !Number.isSafeInteger(corePixels) || corePixels < 0 || corePixels > pixels ||
      !Number.isSafeInteger(uncertainPixels) || uncertainPixels < 0 || uncertainPixels > pixels
    ) return null;
    // Project onto a closed shape. Never forward the analyzer object itself.
    return Object.freeze({
      decision: 'WITHHELD', reason, elapsedMs, leftProtected: true, corePixels,
      uncertainPixels, analysisExecuted: true, captureAccepted: true,
      recolorExecuted: false, releaseAccepted: false,
    });
  } catch { return null; }
}

/**
 * Camera frame provenance rests on the trusted acquisition shell and its
 * current token. A fresh-file fallback is a weaker local operator attestation:
 * lastModified is not a cryptographic source, camera timestamp or EXIF check.
 */
export function createLiveCaptureSession({
  analyze,
  now = nowDefault,
  captureTtlMs = 20_000,
  analysisTtlMs = 15_000,
} = {}) {
  if (typeof analyze !== 'function' || typeof now !== 'function' ||
      !Number.isSafeInteger(captureTtlMs) || captureTtlMs < 1 || captureTtlMs > 120_000 ||
      !Number.isSafeInteger(analysisTtlMs) || analysisTtlMs < 1 || analysisTtlMs > 120_000) {
    throw new TypeError('INVALID_SESSION_CONFIGURATION');
  }

  let active = null;
  let phase = 'IDLE';

  function measuredTime() {
    try {
      const tm = now();
      return isClock(tm) ? tm : null;
    } catch { return null; }
  }

  function terminate(next, reason) {
    const previous = active;
    active = null;
    phase = next;
    if (previous?.job) {
      previous.termination = reason;
      erase(previous.job.pixels);
      // Race path returns even if the analyzer ignores AbortSignal indefinitely.
      previous.job.stop(withheld(reason));
      previous.job.controller.abort();
    }
  }

  function cancel() {
    terminate('CANCELLED','STALE_OR_CANCELLED');
  }

  function arm(consent) {
    // A new attempt or an invalid consent signal invalidates any older permit.
    cancel();
    if (!validConsent(consent)) throw new TypeError('EXPLICIT_CONSENT_REQUIRED');
    const at = measuredTime();
    if (at === null || !isClock(at + captureTtlMs)) throw new TypeError('INVALID_CAPTURE_CLOCK');
    const token = Object.freeze(Object.create(null));
    active = { token, armedAt: at, expiresAt: at + captureTtlMs, job: null };
    phase = 'ARMED';
    return token;
  }

  function state() {
    if (phase === 'ARMED') {
      const tm = measuredTime();
      if (tm === null || tm < active.armedAt || tm > active.expiresAt) {
        terminate('EXPIRED','CAPTURE_WINDOW_EXPIRED');
      }
    }
    return Object.freeze({phase});
  }

  async function submit(token, captured) {
    let entries;
    try { entries = dataFields(captured); } catch { entries = null; }
    const incoming = field(entries,'rgba');
    if (phase !== 'ARMED' || !active || token !== active.token) {
      erase(incoming);
      return withheld('STALE_OR_CANCELLED');
    }
    const permit = active;
    function refuse(reason,next='FINISHED') {
      erase(incoming);
      if (active === permit) terminate(next,reason);
      return withheld(reason);
    }
    const observed = measuredTime();
    if (observed === null || observed < permit.armedAt || observed > permit.expiresAt) {
      return refuse('CAPTURE_WINDOW_EXPIRED','EXPIRED');
    }
    const source = field(entries,'source');
    const stamp = field(entries,'capturedAt');
    const width = field(entries,'width'), height = field(entries,'height');
    if (!isClock(stamp) || stamp < permit.armedAt || stamp > observed) {
      return refuse('FRESH_CAPTURE_REQUIRED');
    }
    if (source === 'fresh-file') {
      const modified = field(entries,'lastModified');
      if (field(entries,'operatorConfirmedFresh') !== true ||
          !isClock(modified) || modified < permit.armedAt || modified > stamp) {
        return refuse('FRESH_CAPTURE_REQUIRED');
      }
    } else if (source !== 'live-camera') {
      return refuse('FRESH_CAPTURE_REQUIRED');
    }
    if (
      !(incoming instanceof Uint8ClampedArray) || !(incoming.buffer instanceof ArrayBuffer) ||
      !Number.isSafeInteger(width) || !Number.isSafeInteger(height) ||
      Math.min(width,height) < MIN_CAPTURE_EDGE || Math.max(width,height) > MAX_CAPTURE_EDGE ||
      width*height > MAX_CAPTURE_PIXELS || incoming.length !== width*height*4
    ) return refuse('INVALID_CAPTURE_RASTER');

    let pixels;
    try { pixels = new Uint8ClampedArray(incoming); }
    catch { return refuse('INVALID_CAPTURE_RASTER'); }
    erase(incoming);
    const controller = new AbortController();
    let stop;
    const interrupted = new Promise(resolve => { stop = resolve; });
    const job = {pixels, controller, stop};
    permit.job = job;
    phase = 'ANALYZING';

    // A timer cannot preempt synchronous work or a queued microtask. Enforce
    // the same monotonic deadline at every receipt boundary as well.
    const deadline = performance.now() + analysisTtlMs;
    const expired = () => performance.now() >= deadline;
    function expire() {
      if (active === permit) terminate('FINISHED','ANALYSIS_DEADLINE_EXCEEDED');
      return withheld('ANALYSIS_DEADLINE_EXCEEDED');
    }
    const timeout = setTimeout(expire,analysisTtlMs);
    try {
      const work = Promise.resolve().then(async () => {
        if (active !== permit || controller.signal.aborted) return withheld('STALE_OR_CANCELLED');
        if (expired()) return expire();
        let raw;
        try {
          // Supply no filename, capture time, device identifier, consent token,
          // URL, palette or way to approve release. Renderer is not part of this gate.
          raw = await analyze(
            {rgba: pixels, width, height},
            {signal: controller.signal}
          );
        } catch {
          return withheld(controller.signal.aborted ? 'STALE_OR_CANCELLED' : 'ANALYSIS_FAILED');
        }
        if (active !== permit || controller.signal.aborted) {
          eraseUnexpectedOutput(raw);
          return withheld('STALE_OR_CANCELLED');
        }
        if (expired()) {
          eraseUnexpectedOutput(raw);
          return expire();
        }
        const safe = normalizedAnalysis(raw,width*height);
        if (!safe) eraseUnexpectedOutput(raw);
        return safe || withheld('INVALID_ANALYSIS_OUTPUT');
      });
      const result = await Promise.race([work,interrupted]);
      // If a newer permit starts between a success and resumption, do not
      // return even the old analytical result into the new consent session.
      if (active === permit) return expired() ? expire() : result;
      return withheld(active ? 'STALE_OR_CANCELLED' : permit.termination || 'STALE_OR_CANCELLED');
    } finally {
      clearTimeout(timeout);
      erase(pixels);
      if (active === permit) {
        active = null;
        phase = 'FINISHED';
      }
    }
  }

  return Object.freeze({arm,submit,cancel,state});
}
