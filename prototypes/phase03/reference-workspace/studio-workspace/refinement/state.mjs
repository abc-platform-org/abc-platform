const regions = new Set(['left', 'right']);
const fresh = () => Object.freeze({id: 0, left: false, right: false, previous: null});
export function createFlow() {
  let active = fresh(), pending = null, locked = false, next = 1, epoch = 0;
  return Object.freeze({
    state: () => ({active, pending: pending?.region ?? null, locked}),
    start(region) {
      if (!regions.has(region) || locked || pending || active[region]) return null;
      pending = Object.freeze({region, epoch, base: active.id});
      return pending;
    },
    complete(token) {
      if (!token || token !== pending || token.epoch !== epoch || token.base !== active.id || locked) return false;
      active = Object.freeze({...active, id: next++, [token.region]: true, previous: active});
      pending = null;
      return true;
    },
    cancel() {
      if (locked || (!pending && !active.previous)) return false;
      if (pending) pending = null;
      else active = active.previous;
      epoch++;
      return true;
    },
    lock() {
      if (locked || !active.previous) return false;
      pending = null; epoch++; locked = true;
      return true;
    },
    reset() {
      pending = null; epoch++; locked = false; active = fresh(); next = 1;
    }
  });
}
