/** Local synthetic color trial. Operates on reviewed RGB input, never on URLs or files. */
const PALETTES = {COPPER: [[46,21,13],[232,161,97]], ASH: [[24,30,40],[201,203,211]]};
const LIMIT = 42;
const MARGIN = 18;
const inBox = ([x,y], [l,t,r,b]) => x >= l && x < r && y >= t && y < b;
const area = ([l,t,r,b]) => (r-l)*(b-t);
const point = p => Array.isArray(p) && p.length === 2 && p.every(Number.isInteger);
const box = (b,w,h) => Array.isArray(b) && b.length === 4 && b.every(Number.isInteger)
  && 0 <= b[0] && b[0] < b[2] && b[2] <= w && 0 <= b[1] && b[1] < b[3] && b[3] <= h;

class Stop extends Error {}
const stop = reason => { throw new Stop(reason); };
const empty = reason => ({status:"UNAVAILABLE", reason, pixels:null, editable:null,
  customer_release_authorized:false, identity_verified:false});

function lockAndValidate(g, w, h) {
  const frame = [0,0,w,h];
  if (!g || !box(g.search,w,h)) stop("INVALID_SEARCH");
  const [l,t,r,b] = g.search;
  if (l<1 || t<1 || r>=w || b>=h || Math.min(r-l,b-t)<16) stop("SEARCH_MUST_HAVE_CONTEXT");
  if (!Array.isArray(g.locks) || g.locks.length<1 || g.locks.length>5 || g.locks.some(k=>!box(k,w,h))) {
    stop("INVALID_PROTECTION");
  }
  const validPoints = items => Array.isArray(items) && items.length>=2 && items.length<=6
    && items.every(p=>point(p)&&inBox(p,frame)) && new Set(items.map(String)).size===items.length;
  if (!validPoints(g.hair_points)||!validPoints(g.other_points)) stop("INVALID_GUIDANCE");
  const other = new Set(g.other_points.map(String));
  if (g.hair_points.some(p=>!inBox(p,g.search)||g.locks.some(k=>inBox(p,k))||other.has(String(p)))) {
    stop("GUIDE_CONFLICT");
  }
  const locks = new Uint8Array(w*h);
  for (const [x1,y1,x2,y2] of g.locks) {
    for (let y=y1;y<y2;y++) locks.fill(1,y*w+x1,y*w+x2);
  }
  const total = locks.reduce((sum,value)=>sum+value,0);
  if (!total||2*total>w*h) stop("INVALID_PROTECTION");
  return locks;
}

function colorRegion(rgb,g,w,h,locks) {
  const [l,t,r,b] = g.search;
  const offset = ([x,y]) => 3*(y*w+x);
  const distance = (a,c) => Math.abs(rgb[a]-rgb[c])+Math.abs(rgb[a+1]-rgb[c+1])+Math.abs(rgb[a+2]-rgb[c+2]);
  const foreground = g.hair_points.map(offset);
  const background = g.other_points.map(offset);
  if (foreground.some(a=>background.some(b=>distance(a,b)<2*MARGIN))) stop("SAMPLES_INDISTINGUISHABLE");
  const eligible = new Uint8Array(w*h);
  const selected = new Uint8Array(w*h);
  const cache = new Map();
  for (let y=t;y<b;y++) for (let x=l;x<r;x++) {
    const index = y*w+x;
    if (locks[index]) continue;
    const i = 3*index;
    const rgbKey = (rgb[i]<<16)|(rgb[i+1]<<8)|rgb[i+2];
    if (!cache.has(rgbKey)) {
      const near = Math.min(...foreground.map(f=>distance(i,f)));
      const far = Math.min(...background.map(f=>distance(i,f)));
      cache.set(rgbKey,near<=LIMIT&&far-near>=MARGIN);
    }
    eligible[index] = Number(cache.get(rgbKey));
  }
  // Bounded flood-fill; each admitted pixel is enqueued once, and no lock enters.
  const queue = new Int32Array(w*h);
  let tail=0;
  for (const [x,y] of g.hair_points) {
    const i=y*w+x;
    if (!eligible[i]) stop("GUIDE_NOT_SEPARABLE");
    selected[i]=1; queue[tail++]=i;
  }
  for (let head=0;head<tail;head++) {
    const i=queue[head],x=i%w,y=Math.floor(i/w);
    if (x===l||x===r-1||y===t||y===b-1) stop("REGION_TOUCHES_GUIDE_BORDER");
    for (const n of [i-1,i+1,i-w,i+w]) {
      if (eligible[n]&&!selected[n]) { selected[n]=1; queue[tail++]=n; }
    }
  }
  if (tail<48||tail>Math.floor(area(g.search)*3/5)) stop("UNSAFE_REGION_SIZE");
  return selected;
}

function verifyContour(mask,g,w) {
  const v=g.independent_contour;
  if (!Array.isArray(v)||v.length<4||v.length>12) stop("INDEPENDENT_CONTOUR_REQUIRED");
  if (!v.every(p=>point(p)&&inBox(p,g.search))||new Set(v.map(String)).size!==v.length) stop("INVALID_INDEPENDENT_CONTOUR");
  const cross = ([ax,ay],[bx,by],[px,py]) => (bx-ax)*(py-ay)-(by-ay)*(px-ax);
  const edges=v.map((a,k)=>[a,v[(k+1)%v.length]]);
  const signs=new Set();
  for (const [a,b] of edges) for (const p of v) {
    if (p===a||p===b) continue;
    const turn=cross(a,b,p);
    if (!turn) stop("INVALID_INDEPENDENT_CONTOUR");
    signs.add(Math.sign(turn));
  }
  if (signs.size!==1) stop("INVALID_INDEPENDENT_CONTOUR");
  const orientation=signs.values().next().value;
  const allowed=p=>edges.every(([a,b])=>orientation*cross(a,b,p)>=0);
  const [l,t,r,b]=g.search;
  let size=0;
  for(let y=t;y<b;y++) for(let x=l;x<r;x++) size+=Number(allowed([x,y]));
  const max=area(g.search);
  if(size<Math.floor(max/12)||size>Math.floor(max*3/4)) stop("INVALID_INDEPENDENT_CONTOUR");
  if(g.hair_points.some(p=>!allowed(p))) stop("CONTOUR_GUIDANCE_CONFLICT");
  // No clipping: uncertainty invalidates the whole preview before pixels are edited.
  for(let i=0;i<mask.length;i++) if(mask[i]&&!allowed([i%w,Math.floor(i/w)])) stop("BOUNDARY_AMBIGUOUS");
}

function erode(mask,w,h) {
  const out=new Uint8Array(mask.length);
  for(let y=1;y<h-1;y++) for(let x=1;x<w-1;x++) {
    const p=y*w+x;
    if(mask[p]&&mask[p-1]&&mask[p+1]&&mask[p-w]&&mask[p-w-1]&&mask[p-w+1]
       &&mask[p+w]&&mask[p+w-1]&&mask[p+w+1]) out[p]=1;
  }
  return out;
}

function composite(rgb,mask,w,h,variant) {
  const inner=erode(mask,w,h),core=erode(inner,w,h);
  if(!core.includes(1)) stop("INSUFFICIENT_REGION_CORE");
  const [dark,bright]=PALETTES[variant];
  const out=new Uint8Array(rgb);
  for(let i=0;i<mask.length;i++) {
    if(!mask[i]) continue;
    const a=core[i]?255:inner[i]?170:85,p=3*i;
    const l=(19595*rgb[p]+38470*rgb[p+1]+7471*rgb[p+2]+32768)>>16;
    for(let c=0;c<3;c++) {
      const tint=dark[c]+Math.floor(l*(bright[c]-dark[c])/255);
      out[p+c]=Math.floor((a*tint+(255-a)*rgb[p+c]+127)/255);
    }
  }
  return out;
}

/** Run a separate byte check, including alpha-free locked pixels, before displaying. */
export function auditOutput(source,output,editable,locked) {
  if(source.length!==output.length||source.length!==editable.length*3||editable.length!==locked.length) {
    return {changed_inside:0,changed_outside:0,changed_protected:0,passed:false};
  }
  let inside=0,outside=0,protectedCount=0;
  for(let i=0;i<editable.length;i++) {
    const p=i*3;
    if(source[p]===output[p]&&source[p+1]===output[p+1]&&source[p+2]===output[p+2]) continue;
    if(editable[i]) inside++; else outside++;
    if(locked[i]) protectedCount++;
  }
  return {changed_inside:inside,changed_outside:outside,changed_protected:protectedCount,
    passed:inside>0&&outside===0&&protectedCount===0};
}

export function runTrial({rgb,width:w,height:h,guidance,variant,capability="COLOR_CHANGE"}) {
  if(capability!=="COLOR_CHANGE") return empty("UNSUPPORTED_CAPABILITY");
  if(!Object.hasOwn(PALETTES,variant)) return empty("UNSUPPORTED_VARIANT");
  if(!Number.isInteger(w)||!Number.isInteger(h)||Math.min(w,h)<64||Math.max(w,h)>320
      ||!(rgb instanceof Uint8Array)||rgb.byteLength!==w*h*3) return empty("UNSUPPORTED_INPUT_SHAPE");
  try {
    const locked=lockAndValidate(guidance,w,h);
    const editable=colorRegion(rgb,guidance,w,h,locked);
    verifyContour(editable,guidance,w);
    const pixels=composite(rgb,editable,w,h,variant);
    const audit=auditOutput(rgb,pixels,editable,locked);
    if(!audit.passed) return {...empty("PIXEL_GUARD_FAILED"),status:"REJECTED",audit};
    return {status:"REVIEW_ONLY",reason:"SYNTHETIC_GUIDED_TRIAL",pixels,editable,audit,
      customer_release_authorized:false,identity_verified:false};
  } catch(error) {
    if(!(error instanceof Stop)) throw error;
    return empty(error.message);
  }
}
