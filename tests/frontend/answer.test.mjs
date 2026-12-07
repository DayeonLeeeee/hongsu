import test from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';
const C = loadCore();
// 01_PROBLEMS '정답' 열 원문 (채점 메모, J가 섞여 있음 → studentAnswer가 학생용으로 다듬는다)
const SOURCE = {
  'INV-R-01': '8',
  'INV-R-02': '2 (x, y를 교환하지 않고 원래 변수로 옳게 푼 경우도 정답)',
  'INV-R-03': "① (⑥을 지적하고 '한 x에 두 y 대응'을 올바르게 설명한 경우도 정답, 둘 다 지적하면 J2)",
  'INV-R-04': '(1) f의 역수 1/f로 읽음 (2) 2',
  'INV-R-05': '가) x≥0 → √(x−1), 정의역 [1,∞), 치역 [0,∞)  나) x≤0 → −√(x−1), 정의역 [1,∞), 치역 (−∞,0] (제한은 x≥0, x≤0 외에도 역함수가 존재하는 임의의 제한, 예: x≥2, 허용)',
  'INV-R-06': '−15',
  'INV-R-07': '7',
  'INV-R-08': 'f⁻¹(x)=−√(1−x), 정의역 (−∞,1], 치역 (−∞,0]',
  'INV-R-09': '(4, 4) / 이유: x가 커질수록 f(x)도 커지므로',
  'INV-R-10': '항상 옳지는 않다. 반례 f(x)=1−x, 교점 (0,1) (유효 반례는 f(x)=1−x 외에도 교점이 y=x 밖에 생기는 임의의 함수, 예: f(x)=3−x, f(x)=−x, 허용)',
};
const raw = id => SOURCE[id];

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
