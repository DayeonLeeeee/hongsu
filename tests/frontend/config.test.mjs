import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const core = loadCore();

test('CONFIG defaults', () => {
  assert.equal(core.CONFIG.FIELD_MODE, true);
  assert.equal(core.CONFIG.SHOW_DIAGNOSTICS, false);
  assert.equal(core.CONFIG.MAX_ATTEMPTS, 2);
  assert.equal(core.CONFIG.AFTER_SECOND, 'next');
  assert.equal(core.CONFIG.ENABLE_SOLUTION, false);
  assert.equal(core.CONFIG.SHOW_AFFECTED_NOTE, true);
  assert.equal(core.CONFIG.BG_RETRIES, 3);
  assert.equal(core.CONFIG.HINT_LABEL, '무엇을 해야 할까요?');
  assert.equal(core.CONFIG.HINT_CARD_LABEL, '힌트 한 번 더');
  assert.equal(core.CONFIG.UNJUDGED_VIEW, 'explain');
  assert.equal(core.CONFIG.PENDING_TIMEOUT_MS, 20000);
  assert.equal(core.CONFIG.GRADING_TIMEOUT_MS, 30000);
  assert.equal(core.CONFIG.MAX_LINES, 20);
  assert.equal(core.CONFIG.UNDO_MS, 8000);
  assert.equal(core.CONFIG.EVENTS_ENDPOINT, '/lesson_events');
  assert.deepEqual([...core.CONFIG.LESSON_SEQUENCE],
    ['INV-R-01','INV-R-04','INV-R-03','INV-R-06','INV-R-07','INV-R-02','INV-R-05','INV-R-G1','INV-R-09','INV-R-10']);
});

test('parseFlags has no mock or demo flags', () => {
  assert.deepEqual({ ...core.parseFlags('?reset=1') }, { reset: true, dev: false, after2: null, sol: false, unjudged: null });
  assert.deepEqual({ ...core.parseFlags('') }, { reset: false, dev: false, after2: null, sol: false, unjudged: null });
  assert.deepEqual({ ...core.parseFlags('?mock=correct&demo=1') }, { reset: false, dev: false, after2: null, sol: false, unjudged: null });
  assert.equal(core.parseFlags('?dev=1').dev, true);
  assert.equal(core.parseFlags('?dev=0').dev, false);
  assert.equal(core.MOCK_PROBLEMS, undefined);
  assert.equal(core.mockResponse, undefined);
});

test('parseFlags after2/sol and dev-only overrides', () => {
  const f = core.parseFlags('?dev=1&after2=solution&sol=1');
  assert.equal(f.after2, 'solution');
  assert.equal(f.sol, true);
  assert.equal(core.parseFlags('?after2=bogus').after2, null);
  const cfg = { AFTER_SECOND: 'next', ENABLE_SOLUTION: false };
  assert.equal(core.applyDevOverrides(core.parseFlags('?after2=result&sol=1'), cfg), false);  // 현장 주소: 무시
  assert.deepEqual({ ...cfg }, { AFTER_SECOND: 'next', ENABLE_SOLUTION: false });
  assert.equal(core.applyDevOverrides(core.parseFlags('?dev=1&after2=result&sol=1'), cfg), true);
  assert.deepEqual({ ...cfg }, { AFTER_SECOND: 'result', ENABLE_SOLUTION: true });
  const c2 = { AFTER_SECOND: 'next', ENABLE_SOLUTION: false };
  core.applyDevOverrides(core.parseFlags('?dev=1&after2=solution'), c2);
  assert.equal(c2.AFTER_SECOND, 'solution');
  assert.equal(c2.ENABLE_SOLUTION, false);
});

test('unjudged override is dev-only', () => {
  assert.equal(core.parseFlags('?unjudged=explain').unjudged, 'explain');
  assert.equal(core.parseFlags('?unjudged=bogus').unjudged, null);
  const c = { UNJUDGED_VIEW: 'same' };
  assert.equal(core.applyDevOverrides(core.parseFlags('?unjudged=explain'), c), false);
  assert.equal(c.UNJUDGED_VIEW, 'same');
  core.applyDevOverrides(core.parseFlags('?dev=1&unjudged=explain'), c);
  assert.equal(c.UNJUDGED_VIEW, 'explain');
});
