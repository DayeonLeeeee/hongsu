import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';
const C = loadCore();
const raw = id => C.MOCK_PROBLEMS.find(p => p.id === id).correct_answer;

const EXPECTED = {
  'INV-R-01': '8',
  'INV-R-02': '2',
  'INV-R-03': '①',
  'INV-R-04': '(1) f의 역수 1/f로 읽음 (2) 2',
  'INV-R-05': '가) x≥0 → √(x−1), 정의역 [1,∞), 치역 [0,∞)  나) x≤0 → −√(x−1), 정의역 [1,∞), 치역 (−∞,0]',
  'INV-R-06': '−15',
  'INV-R-07': '7',
  'INV-R-08': 'f⁻¹(x)=−√(1−x), 정의역 (−∞,1], 치역 (−∞,0]',
  'INV-R-09': '(4, 4) / 이유: x가 커질수록 f(x)도 커지므로',
  'INV-R-10': '항상 옳지는 않다. 반례 f(x)=1−x, 교점 (0,1)',
};

for (const [id, want] of Object.entries(EXPECTED)) {
  test('studentAnswer ' + id, () => {
    const out = C.studentAnswer(raw(id));
    assert.equal(out, want);
    assert.doesNotMatch(out, /\bJ\d\b/);
  });
}
test('studentAnswer keeps 04/08/09 identical to source', () => {
  for (const id of ['INV-R-04', 'INV-R-08', 'INV-R-09']) assert.equal(C.studentAnswer(raw(id)), raw(id));
});
test('studentAnswer handles empty and nested note', () => {
  assert.equal(C.studentAnswer(null), '');
  assert.equal(C.studentAnswer(''), '');
  assert.equal(C.studentAnswer('3 (f(x)=x 도 허용 (단, x>0))'), '3');
  assert.equal(C.studentAnswer('5 (J1)'), '5');
});
