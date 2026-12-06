import test from 'node:test';
import assert from 'node:assert/strict';
import {createFlow} from '../studio-workspace/refinement/state.mjs';

test('same baseline, first and second edits preserve previous accepted state', () => {
  const f = createFlow(), baseline = f.state().active;
  assert.equal(f.complete(f.start('left')), true);
  const first = f.state().active;
  assert.deepEqual([first.left, first.right, first.previous], [true, false, baseline]);
  assert.equal(f.complete(f.start('right')), true);
  assert.deepEqual([f.state().active.left, f.state().active.right, f.state().active.previous], [true, true, first]);
});
test('cancel pending discards only pending, cancel accepted restores previous snapshot', () => {
  const f = createFlow();
  f.complete(f.start('left'));
  const first = f.state().active;
  const delayed = f.start('right');
  f.cancel();
  assert.equal(f.complete(delayed), false);
  assert.equal(f.state().active, first);
  f.complete(f.start('right'));
  f.cancel();
  assert.equal(f.state().active, first);
});
test('lock while a second change is pending refuses the late result and later edits', () => {
  const f = createFlow();
  assert.equal(f.lock(), false);
  f.complete(f.start('left'));
  const pending = f.start('right'), selected = f.state().active;
  assert.equal(f.lock(), true);
  assert.equal(f.complete(pending), false);
  assert.equal(f.state().active, selected);
  assert.equal(f.start('right'), null);
  assert.equal(f.cancel(), false);
});
test('reset isolates old completions even when the same version number reappears', () => {
  const f = createFlow(), old = f.start('left');
  f.reset();
  const next = f.start('left');
  assert.equal(f.complete(old), false);
  assert.equal(f.complete(next), true);
  assert.equal(f.state().active.id, 1);
});
test('wrong region, duplicate, or another pending request are refused', () => {
  const f = createFlow();
  assert.equal(f.start('face'), null);
  const token = f.start('left');
  assert.equal(f.start('right'), null);
  assert.equal(f.complete({...token}), false);
  f.complete(token);
  assert.equal(f.start('left'), null);
});
