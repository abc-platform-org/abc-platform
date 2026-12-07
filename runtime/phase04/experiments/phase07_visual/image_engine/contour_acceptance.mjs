/** Synthetic QA only. Reference labels score output; they never expand its edit mask. */
export const CONTOUR_POLICY = Object.freeze({
  id: "abc.l07.ash-regional-synthetic.v1",
  minSamples: 32,
  minWarmth: 24,
  minReduction: 6,
  minRelativeReduction: 0.20,
  minCoverage: 0.85,
});
export const ZONES = Object.freeze(["crown", "left_edge", "right_edge", "roots", "tips"]);

const warmth = (rgb, p) => (rgb[p]+rgb[p+1])/2-rgb[p+2];
const buffer = (value, length) => value instanceof Uint8Array && value.length === length;
const hold = (reason, rows = []) => ({status:"WITHHELD",reason,rows});

export function assessAshContour(input) {
  const {source,output,reference,regions,proposal,foldedLock,enginePassed} = input ?? {};
  const n = reference?.length;
  if (!Number.isInteger(n) || n<1 || n>1024*1024 || !buffer(reference,n) ||
      !buffer(source,n*3) || !buffer(output,n*3) || !buffer(regions,n) ||
      !buffer(proposal,n) || !buffer(foldedLock,n) || enginePassed!==true)
    return hold("ENGINE_OR_REFERENCE_UNQUALIFIED");

  const rows = ZONES.map(region=>({region,eligible:0,locked:0,not_proposed:0,
    insufficient_tone:0,covered:0}));
  let protectedChanges=0;
  for (let i=0; i<n; i++) {
    const flags=reference[i],zone=regions[i],p=3*i;
    if (flags>3 || zone>rows.length || foldedLock[i]>1 ||
        (zone && (!(flags&2) || flags&1))) return hold("INVALID_REFERENCE_LABEL");
    const changed=source[p]!==output[p]||source[p+1]!==output[p+1]||source[p+2]!==output[p+2];
    if (changed && ((flags&1) || !(flags&2) || foldedLock[i])) protectedChanges++;
    if (!zone) continue;
    const base = warmth(source,p);
    if (base<CONTOUR_POLICY.minWarmth) continue;
    const row=rows[zone-1];
    row.eligible++;
    // Partition failures so an uncolored locked pixel is never diagnosed as weak toner.
    if (foldedLock[i]) row.locked++;
    else if (!proposal[i]) row.not_proposed++;
    else if (base-warmth(output,p)<Math.max(CONTOUR_POLICY.minReduction,
        base*CONTOUR_POLICY.minRelativeReduction)) row.insufficient_tone++;
    else row.covered++;
  }
  if (protectedChanges) return {...hold("PROTECTED_OR_OUTSIDE_CHANGED"),protected_changes:protectedChanges};
  for (const row of rows) {
    row.coverage = row.eligible ? Number((row.covered/row.eligible).toFixed(4)) : null;
    row.passed = row.eligible>=CONTOUR_POLICY.minSamples &&
      row.covered>=row.eligible*CONTOUR_POLICY.minCoverage;
  }
  if (rows.some(row=>row.eligible<CONTOUR_POLICY.minSamples))
    return hold("MISSING_REGIONAL_EVIDENCE",rows);
  if (rows.some(row=>!row.passed)) return hold("REGIONAL_EFFECT_INCOMPLETE",rows);
  return {status:"SYNTHETIC_REGIONAL_CHECK_PASS",reason:"NUMERIC_ONLY",rows};
}
