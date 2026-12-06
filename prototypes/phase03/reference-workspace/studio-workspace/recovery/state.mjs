// Isolated synthetic recovery; never stores photos or in-flight work.
export const KEY = 'abc:phase08:fictional-recovery:v1';
const EMPTY = Object.freeze({v:1, accepted:[], last:0, revoked:false});
const WITHDRAWN = Object.freeze({v:1, accepted:[], last:0, revoked:true});
const regions = new Set(['left','right']);
function decode(raw) {
  if (raw === null) return EMPTY;
  if (typeof raw !== 'string' || raw.length > 400) throw Error('CHECKPOINT_INVALID');
  const x=JSON.parse(raw);
  if (!x || Object.keys(x).sort().join() !== 'accepted,last,revoked,v' ||
      x.v !== 1 || typeof x.revoked !== 'boolean' || !Array.isArray(x.accepted) ||
      x.accepted.length > 2 || !Number.isSafeInteger(x.last) || x.last < 0 ||
      (x.revoked && (x.accepted.length || x.last !== 0))) throw Error('CHECKPOINT_INVALID');
  let prev=0; const seen=new Set();
  for (const item of x.accepted) {
    if (!item || Object.keys(item).sort().join() !== 'id,region' ||
        !regions.has(item.region) || seen.has(item.region) ||
        !Number.isSafeInteger(item.id) || item.id <= prev || item.id > x.last) throw Error('CHECKPOINT_INVALID');
    prev=item.id; seen.add(item.region);
  }
  return x;
}
export function createRecovery(store, online=true) {
  let pending=null, raw, checkpoint=EMPTY, blocked=false;
  function pull() {
    if (blocked) return;
    try {
      const current=store.getItem(KEY);
      if (current === raw) return;
      if (checkpoint.revoked) return; // Revocation remains terminal for this open tab.
      checkpoint=decode(current); raw=current; pending=null;
    } catch { blocked=true; pending=null; }
  }
  function save(next) {
    try {
      const encoded=JSON.stringify(next);
      store.setItem(KEY, encoded); raw=encoded; checkpoint=next;
      return true;
    } catch { blocked=true; pending=null; return false; }
  }
  pull();
  return Object.freeze({
    state() {
      return {mode:blocked?'blocked':checkpoint.revoked?'withdrawn':online?'online':'offline',
        active:blocked||checkpoint.revoked?null:(checkpoint.accepted.at(-1)?.id??0),
        regions:blocked||checkpoint.revoked?[]:checkpoint.accepted.map(x=>x.region),
        pending:pending?.region??null};
    },
    sync:pull,
    setOnline(value) { online=value===true; if(!online)pending=null; pull(); },
    start(region) {
      pull();
      if (blocked || !online || checkpoint.revoked || pending || !regions.has(region) ||
          checkpoint.accepted.some(x=>x.region===region)) return null;
      pending=Object.freeze({region});
      return pending;
    },
    complete(token) {
      pull();
      if (!token || pending!==token || blocked || !online || checkpoint.revoked) return false;
      pending=null;
      if (checkpoint.last===Number.MAX_SAFE_INTEGER) return false;
      const last=checkpoint.last+1;
      return save({...checkpoint,last,accepted:[...checkpoint.accepted,{region:token.region,id:last}]});
    },
    cancel() {
      pull();
      if (blocked || checkpoint.revoked || !online) return false;
      if (pending) {pending=null;return true;}
      if (!checkpoint.accepted.length) return false;
      return save({...checkpoint,accepted:checkpoint.accepted.slice(0,-1)});
    },
    withdraw() {
      pull();
      pending=null;
      if (checkpoint.revoked) return true;
      if (!blocked && save(WITHDRAWN)) return true;
      // Do not expose the old preview in this tab if storage failed.
      checkpoint=WITHDRAWN;
      try { store.removeItem(KEY); } catch { /* storage cannot confirm cleanup */ }
      return false;
    }
  });
}
