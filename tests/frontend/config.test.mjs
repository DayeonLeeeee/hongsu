import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const core = loadCore();

test('CONFIG defaults', () => {
  assert.equal(core.CONFIG.FIELD_MODE, true);
  assert.equal(core.CONFIG.SHOW_DIAGNOSTICS, false);
  assert.equal(core.CONFIG.MAX_ATTEMPTS, 2);
  assert.equal(core.CONFIG.SHOW_SECOND_RESULT, false);
  assert.equal(core.CONFIG.ENABLE_SOLUTION, false);
  assert.equal(core.CONFIG.SHOW_AFFECTED_NOTE, false);
  assert.equal(core.CONFIG.MAX_LINES, 20);
  assert.equal(core.CONFIG.UNDO_MS, 8000);
  assert.equal(core.CONFIG.EVENTS_ENDPOINT, '/lesson_events');
  assert.deepEqual([...core.CONFIG.LESSON_SEQUENCE],
    Array.from({ length: 10 }, (_, i) => 'INV-R-' + String(i + 1).padStart(2, '0')));
});

test('parseFlags', () => {
  assert.deepEqual({ ...core.parseFlags('?mock=wrong-correct') }, { mock: 'wrong-correct', reset: false, dev: false });
  assert.deepEqual({ ...core.parseFlags('?reset=1') }, { mock: null, reset: true, dev: false });
  assert.deepEqual({ ...core.parseFlags('') }, { mock: null, reset: false, dev: false });
  assert.equal(core.parseFlags('?dev=1').dev, true);
  assert.equal(core.parseFlags('?mock=correct').dev, false);
  assert.equal(core.parseFlags('?mock=correct').mock, 'correct');
  assert.equal(core.parseFlags('?dev=0').dev, false);
  assert.equal(core.parseFlags('?mock=unknown').mock, null);
});

test('SCENARIOS has the seven known names', () => {
  assert.deepEqual([...core.SCENARIOS].sort(),
    ['correct', 'correct-but-wrong-line', 'fail-once', 'incomplete', 'review', 'wrong-correct', 'wrong-wrong']);
});
