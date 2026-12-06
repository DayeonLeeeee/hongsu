import { test } from 'node:test';
import assert from 'node:assert/strict';
import { loadCore } from './load_core.mjs';

const core = loadCore();
const J = (x) => JSON.parse(JSON.stringify(x));
const base = { success: true, input_status: 'confirmed', math_result_correct: true,
  main_error_code: null, main_error_name: null, justification_level: null,
  review_needed: false, review_reason: null, response_complete: true,
  steps: [{ status: 'ok', text: 'a', code: null, explanation: 'e1' }],
  feedback: { feedback: '', detailed_feedback: '', next_focus: '' } };
const withCfg = (flags, fn) => {
  const old = {}; for (const k of Object.keys(flags)) { old[k] = core.CONFIG[k]; core.CONFIG[k] = flags[k]; }
  try { return fn(); } finally { for (const k of Object.keys(old)) core.CONFIG[k] = old[k]; }
};
const g = (o) => ({ ...base, ...o });
const retryG = g({
  math_result_correct: false, main_error_code: 'R5', main_error_name: '부호', justification_level: 'J1',
  review_needed: true, review_reason: 'r',
  steps: [{ status: 'ok', text: 'a', code: null, explanation: 'e1' },
          { status: 'wrong', text: 'b', code: 'R5', explanation: 'e2' },
          { status: 'depends', text: 'c', code: 'R5', explanation: 'e3', depends_on_line_id: 2 }] });

test('pass copy', () => {
  const v = withCfg({ ENABLE_SOLUTION: true }, () => core.studentView(g({}), 1, { SHOW_DIAGNOSTICS: false }));
  assert.equal(v.kind, 'pass');
  assert.equal(v.headline, '깔끔하게 통과!');
  assert.equal(v.message, '풀이가 처음부터 끝까지 맞았어요.');
  assert.equal(v.canShowSolution, true);
});
test('retry 1차', () => {
  const v = core.studentView(retryG, 1, { SHOW_DIAGNOSTICS: false });
  assert.equal(v.headline, '다시 시도해볼까요?');
  assert.equal(v.message, '2번째 줄을 다시 살펴보고 고쳐 써 보세요.');
  assert.equal(v.canRetry, true);
  assert.equal(v.canShowSolution, false);
  assert.deepEqual(J(v.lines.map(l => l.explanation)), ['', '', '']);
  assert.deepEqual(J(v.lines.map(l => l.note)), ['', '다시 볼 줄', '앞 줄 때문에 아직 보지 않았어요']);
  assert.deepEqual(J(v.lines.map(l => l.n)), [1, 2, 3]);
});
test('retry 1차 no wrong line', () => {
  const v = core.studentView(g({ steps: [{ status: 'unclear', text: 'a' }] }), 1, { SHOW_DIAGNOSTICS: false, UNJUDGED_VIEW: 'same' });
  assert.equal(v.message, '풀이를 처음부터 다시 살펴보고 고쳐 써 보세요.');
});
test('retry 2차', () => {
  const v = withCfg({ ENABLE_SOLUTION: true }, () => core.studentView(retryG, 2, { SHOW_DIAGNOSTICS: false }));
  assert.equal(v.headline, '');
  assert.equal(v.message, '');
  assert.equal(v.quiet, true);
  assert.equal(v.canRetry, false);
  assert.equal(v.canShowSolution, true);
  assert.deepEqual(J(v.lines.map(l => l.explanation)), ['e1', 'e2', 'e3']);
});
test('retry 2차 without solution does not mention 해설', () => {
  const v = core.studentView(retryG, 2, { SHOW_DIAGNOSTICS: false });
  assert.equal(v.canShowSolution, false);
  assert.ok(!JSON.stringify(v).includes('해설'));
});
test('SHOW_AFFECTED_NOTE=false hides the note, line stays dep', () => {
  const v = core.studentView(retryG, 1, { SHOW_DIAGNOSTICS: false, SHOW_AFFECTED_NOTE: false });
  assert.deepEqual(J(v.lines.map(l => l.note)), ['', '다시 볼 줄', '']);
  assert.equal(v.lines[2].status, 'depends');
});
test('attempt 2 adds no headline or message, even with server feedback; pass 1차 keeps its headline', () => {
  const fbG = { ...retryG, feedback: { feedback: '서버 말', detailed_feedback: 'd', next_focus: ['f'] } };
  const v = core.studentView(fbG, 2, {});
  assert.deepEqual([v.headline, v.message, v.quiet], ['', '', true]);
  const p2 = core.studentView(g({}), 2, {});
  assert.deepEqual([p2.headline, p2.message], ['', '']);
  assert.equal(core.studentView(g({}), 1, {}).headline, '깔끔하게 통과!');
  const rw = core.studentView(g({ input_status: 'unreadable', steps: [] }), 2, {});
  assert.equal(rw.headline, '다시 써 줘!');
  assert.equal(rw.quiet, false);
});
test('rewrite copy', () => {
  const a = core.studentView(g({ input_status: 'not_attempted', steps: [] }), 1, {});
  assert.equal(a.headline, '다시 써 줘!');
  assert.equal(a.message, '풀이가 비어 있어요. 다시 써서 제출해 주세요.');
  const b = core.studentView(g({ input_status: 'unreadable', steps: [] }), 1, {});
  assert.equal(b.message, '글씨를 읽지 못했어요. 조금 더 크게 다시 써 주세요.');
  assert.equal(b.canRetry, false);
  assert.equal(b.canShowSolution, false);
});
test('server feedback overrides message', () => {
  const v = core.studentView({ ...retryG, feedback: { feedback: '서버 말', detailed_feedback: '', next_focus: '' } }, 1, {});
  assert.equal(v.message, '서버 말');
});
test('SHOW_DIAGNOSTICS true exposes explanation on 1차 and diagnostics', () => {
  const v = core.studentView(retryG, 1, { SHOW_DIAGNOSTICS: true });
  assert.equal(v.lines[1].explanation, 'e2');
  assert.equal(v.diagnostics.code, 'R5');
  assert.equal(v.diagnostics.reviewNeeded, true);
});
test('SHOW_DIAGNOSTICS false hides everything', () => {
  for (const att of [1, 2]) {
    const v = core.studentView(retryG, att, { SHOW_DIAGNOSTICS: false });
    assert.equal(v.diagnostics, null);
    const s = JSON.stringify(v);
    assert.ok(!/\bR\d+\b/.test(s));
    assert.ok(!s.includes('J1'));
    assert.ok(!s.includes('선생님 확인'));
  }
});

const leaky = (o) => g({ math_result_correct: false, main_error_code: 'R5',
  steps: [{ status: 'wrong', text: 'R5 x', code: 'R5', explanation: '4번 줄에서 R5 오류(J1)입니다' }], ...o });
test('scrub explanation when diagnostics off', () => {
  const v = core.studentView(leaky({}), 2, { SHOW_DIAGNOSTICS: false });
  assert.ok(!/\b[RJ]\d+\b/.test(v.lines[0].explanation));
  assert.ok(v.lines[0].explanation.includes('4번 줄에서') && v.lines[0].explanation.includes('오류'));
});
test('scrub server feedback message', () => {
  const v = core.studentView(leaky({ feedback: { feedback: 'R6: 부호를 확인하세요' } }), 1, { SHOW_DIAGNOSTICS: false });
  assert.ok(!v.message.includes('R6'));
  assert.ok(v.message.includes('부호를 확인하세요'));
});
test('diagnostics on keeps explanation', () => {
  const v = core.studentView(leaky({}), 2, { SHOW_DIAGNOSTICS: true });
  assert.ok(v.lines[0].explanation.includes('R5'));
});
test('line text untouched', () => {
  const v = core.studentView(leaky({}), 2, { SHOW_DIAGNOSTICS: false });
  assert.equal(v.lines[0].text, 'R5 x');
});
test('depends without id', () => {
  const v = core.studentView(g({ math_result_correct: false, steps: [{ status: 'depends', text: 'c' }] }), 1, { SHOW_AFFECTED_NOTE: true });
  assert.equal(v.lines[0].note, '앞 줄 때문에 아직 보지 않았어요');
});
test('line numbers follow server step index when present', () => {
  const v = core.studentView({ input_status: 'confirmed', math_result_correct: false, response_complete: true,
    steps: [{ index: 2, status: 'ok', text: 'a' }, { index: 4, status: 'wrong', text: 'b' },
            { index: 5, status: 'depends', text: 'c', depends_on_line_id: 4 }] }, 1, { SHOW_AFFECTED_NOTE: true });
  assert.deepEqual(v.lines.map(l => l.n), [2, 4, 5]);
  assert.match(v.message, /^4번째 줄/);
  assert.equal(v.lines[2].note, '앞 줄 때문에 아직 보지 않았어요');
});
test('line numbers fall back to position without index', () => {
  const v = core.studentView({ input_status: 'confirmed', math_result_correct: false, response_complete: true,
    steps: [{ status: 'ok', text: 'a' }, { status: 'wrong', text: 'b' }] }, 1, {});
  assert.deepEqual(v.lines.map(l => l.n), [1, 2]);
  assert.match(v.message, /^2번째 줄/);
});

const qmap = { _comment: 'x', R5: { q1: '질문1', q2: '질문2' }, R7: { q1: '질문만1', q2: '' } };
test('question lookup: q1 under the message, q2 for the hint, never the code', () => {
  const v = core.studentView(retryG, 1, { SHOW_DIAGNOSTICS: false }, qmap);
  assert.equal(v.question, '질문1');
  assert.equal(v.hint, '질문2');
  assert.equal(v.message, '2번째 줄을 다시 살펴보고 고쳐 써 보세요.');
  assert.ok(!/\bR\d+\b/.test(JSON.stringify(v)));
  const only1 = g({ math_result_correct: false, steps: [{ status: 'wrong', text: 'b', code: 'R7' }] });
  const v1 = core.studentView(only1, 1, {}, qmap);
  assert.deepEqual([v1.question, v1.hint], ['질문만1', '']);
  assert.deepEqual({ ...core.questionFor(retryG, qmap) }, { q1: '질문1', q2: '질문2' });
  assert.equal(core.firstWrongCode(retryG), 'R5');
});
test('no question/hint: no code, no entry, diagnostics on, attempt 2, pass', () => {
  const noCode = g({ math_result_correct: false, steps: [{ status: 'wrong', text: 'b', code: null }] });
  for (const [gr, att, cfgx, qm] of [[noCode, 1, {}, qmap], [retryG, 1, {}, {}], [retryG, 1, {}, undefined],
      [retryG, 1, { SHOW_DIAGNOSTICS: true }, qmap], [retryG, 2, {}, qmap], [g({}), 1, {}, qmap]]) {
    const v = core.studentView(gr, att, cfgx, qm);
    assert.deepEqual([v.question, v.hint], ['', '']);
  }
  assert.equal(core.questionFor(retryG, { R5: { q1: ' ', q2: 'x' } }), null);
});
test('code outside the problem\'s allowed_codes: no question, no hint (12/6 professor)', () => {
  const out = { ...retryG, allowed_codes: ['R8'] };
  assert.equal(core.questionFor(out, qmap), null);
  const v = core.studentView(out, 1, {}, qmap);
  assert.deepEqual([v.question, v.hint], ['', '']);
  assert.equal(v.message, '2번째 줄을 다시 살펴보고 고쳐 써 보세요.');   // 줄 표시는 그대로
  assert.deepEqual({ ...core.questionFor({ ...retryG, allowed_codes: ['R1', 'R5'] }, qmap) }, { q1: '질문1', q2: '질문2' });
  assert.deepEqual({ ...core.questionFor({ ...retryG, allowed_codes: [] }, qmap) }, { q1: '질문1', q2: '질문2' });   // 목록이 없으면 예전대로
});
test('question codes follow the 12/5 lesson-plan table first (12/7): R6 on 4·5·9번 gets the line mark only', () => {
  const qm = { R6: { q1: 'R6질문', q2: '' }, R7: { q1: 'R7질문', q2: '' }, R2: { q1: 'R2질문', q2: '' } };
  const w = (pid, code, allowed) => g({ problem_id: pid, allowed_codes: allowed, math_result_correct: false,
    steps: [{ status: 'ok', text: 'a' }, { status: 'wrong', text: 'b', code }] });
  for (const pid of ['INV-R-06', 'INV-R-07', 'INV-R-09']) {
    assert.equal(core.questionFor(w(pid, 'R6', ['R3', 'R6', 'R7', 'R2', 'R9']), qm), null, pid);   // 서버 목록에 있어도 표가 우선
  }
  assert.equal(core.questionFor(w('INV-R-02', 'R6', ['R6']), qm).q1, 'R6질문');
  assert.equal(core.questionFor(w('INV-R-05', 'R6', ['R6', 'R7', 'R11']), qm).q1, 'R6질문');
  assert.equal(core.questionFor(w('INV-R-09', 'R7', ['R6', 'R7', 'R9']), qm).q1, 'R7질문');
  assert.equal(core.questionFor(w('INV-R-07', 'R2', ['R2', 'R6']), qm).q1, 'R2질문');
  assert.equal(core.questionFor(w('INV-X', 'R6', ['R6']), qm).q1, 'R6질문');   // 표에 없는 문항은 서버 목록
  const v = core.studentView(w('INV-R-09', 'R6', ['R6', 'R7', 'R9']), 1, {}, qm);
  assert.deepEqual([v.question, v.hint], ['', '']);
  assert.equal(v.message, '2번째 줄을 다시 살펴보고 고쳐 써 보세요.');
});
test('end screen marks and extra line for INV-R-05 / INV-R-10', () => {
  assert.deepEqual([core.verdictMark('pass'), core.verdictMark('retry')], ['○', '×']);
  const m = { 'INV-R-05': ['a'], 'INV-R-10': ['b'], 'INV-R-02': ['c'] };
  assert.equal(core.solutionLines('INV-R-05', m).alt, true);
  assert.equal(core.solutionLines('INV-R-10', m).alt, true);
  assert.equal(core.solutionLines('INV-R-02', m).alt, false);
  assert.equal(core.solutionLines('INV-R-05', {}).alt, false);
});
test('end screen: 기권·미완 final answers get a separate – mark, not ×', () => {
  assert.equal(core.verdictMark('unjudged'), '–');
  assert.equal(core.verdictText('unjudged'), '채점하지 못했어요');
  assert.equal(core.resultKind(g({ response_complete: false, math_result_correct: null, steps: [{ status: 'ok', text: 'a' }] })), 'unjudged');
  assert.equal(core.resultKind(g({ review_needed: true, math_result_correct: null, steps: [{ status: 'unclear', text: 'a' }] })), 'unjudged');
  assert.equal(core.resultKind(retryG), 'retry');   // 틀린 줄이 있으면 ×
  assert.equal(core.resultKind(g({})), 'pass');
});
test('12/5: 같은 풀이에서 기권 판정이 갈려도 화면은 줄로 정한다 (H-04·H-16)', () => {
  const ok = [{ status: 'ok', text: 'a' }];
  for (const r of [false, true]) {
    const gr = g({ review_needed: r, review_sources: r ? ['model'] : [], steps: ok });
    assert.equal(core.classifyResult(gr), 'pass');
    assert.equal(core.unjudgedKind(gr), null);
  }
  const wrong = { ...retryG, review_needed: true };
  assert.equal(core.classifyResult(wrong), 'retry');
  assert.equal(core.unjudgedKind(wrong), null);
  assert.equal(core.unjudgedKind(g({ steps: [{ status: 'ok' }], response_complete: false })), 'incomplete');
  assert.equal(core.unjudgedKind(g({ steps: [] })), 'abstain');
});
test('11/26: 틀린 줄 없이 최종 답이 틀리면 통과 화면이 아니라 일반 재시도, 끝 화면은 ×', () => {
  const gr = g({ math_result_correct: false });
  const v = core.studentView(gr, 1, { UNJUDGED_VIEW: 'explain' });
  assert.equal(v.kind, 'retry');
  assert.equal(v.headline, '다시 시도해볼까요?');
  assert.equal(v.unjudged, null);
  assert.equal(core.resultKind(gr), 'retry');
});
test('gradeCodes, lineMapping, verdictText', () => {
  const gr = { steps: retryG.steps, lines: [{ no: 1, matched_criterion: 1, code: null }, { no: 2, matched_criterion: 2, code: 'R5' }] };
  assert.deepEqual(J(core.gradeCodes(gr)), ['R5']);
  assert.deepEqual(J(core.lineMapping(gr)), [{ student_line: 1, matched_criterion: 1, code: null }, { student_line: 2, matched_criterion: 2, code: 'R5' }]);
  assert.equal(core.verdictText('pass'), '맞았어요');
  assert.equal(core.verdictText('retry'), '다시 볼 곳이 있었어요');
});

const unj = (o) => g({ math_result_correct: null, steps: [{ status: 'ok', text: 'a' }], ...o });
const unc = (o) => g({ math_result_correct: null, steps: [{ status: 'unclear', text: 'a' }], ...o });
test('unjudged: 안A same keeps the ordinary retry screen', () => {
  for (const gr of [unj({ response_complete: false }), unc({ review_needed: true }), unj({ stopped_midway: true })]) {
    const v = core.studentView(gr, 1, { UNJUDGED_VIEW: 'same' });
    assert.deepEqual([v.headline, v.message, v.primaryLabel], ['다시 시도해볼까요?', '풀이를 처음부터 다시 살펴보고 고쳐 써 보세요.', '']);
  }
});
test('unjudged: 안B explain separates 미완 and 기권, no codes', () => {
  const c = { UNJUDGED_VIEW: 'explain' };
  for (const gr of [unj({ response_complete: false }), unj({ stopped_midway: true, review_needed: true })]) {
    const v = core.studentView(gr, 1, c);
    assert.equal(v.headline, '이어서 써 볼까요?');
    assert.equal(v.message, '풀이가 중간에서 멈춘 것 같아요. 이어서 끝까지 써 보세요.');
    assert.equal(v.primaryLabel, '이어서 쓰기');
    assert.equal(v.unjudged, 'incomplete');
  }
  const a = core.studentView(unc({ review_needed: true, feedback: { feedback: '서버 말' } }), 1, c);
  assert.equal(a.headline, '한 번만 더 써 주세요');
  assert.equal(a.message, '풀이를 정확히 읽지 못했어요. 한 줄에 한 단계씩 다시 써 보세요.');
  assert.equal(a.primaryLabel, '다시 쓰기');
  assert.equal(a.unjudged, 'abstain');
});
test('unjudged: a flagged wrong line keeps the normal retry screen in both modes', () => {
  for (const mode of ['same', 'explain']) {
    const v = core.studentView({ ...retryG, review_needed: true, response_complete: false }, 1, { UNJUDGED_VIEW: mode });
    assert.equal(v.unjudged, null);
    assert.equal(v.message, '2번째 줄을 다시 살펴보고 고쳐 써 보세요.');
    assert.equal(v.primaryLabel, '');
  }
  assert.equal(core.studentView(unc({ review_needed: true }), 2, { UNJUDGED_VIEW: 'explain' }).unjudged, null);
});
test('solutionModal: number, problem with figures, solution lines, extra line, no student text', () => {
  const m = { 'INV-R-05': ['a', 'b'], 'INV-R-G1': ['x'] };
  const p5 = { id: 'INV-R-05', statement: '문제 다섯', figures: [] };
  const r = core.solutionModal(p5, 6, m);
  assert.deepEqual([r.title, r.statement, r.alt], ['문항 7', '문제 다섯', true]);
  assert.deepEqual([...r.lines], ['a', 'b']);
  const g1p = { id: 'INV-R-G1', statement: '그래프 넷', figures: [{ label: 'ㄱ', path: 'M0 0' }, { label: 'ㄴ', path: 'M0 0' }, { label: 'ㄷ', path: 'M0 0' }, { label: 'ㄹ', path: 'M0 0' }] };
  const g1 = core.solutionModal(g1p, 7, m);
  assert.equal(g1.figures.length, 4);
  assert.equal(g1.alt, false);
  assert.deepEqual(Object.keys(r).sort(), ['alt', 'figures', 'lines', 'statement', 'title']);
});
