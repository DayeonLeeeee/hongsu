import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';
import { loadCore } from './load_core.mjs';

const SURVEY_URL = 'https://forms.gle/JWMPgVnokwbjypzd9';
const HTML = readFileSync(join(dirname(fileURLToPath(import.meta.url)), '..', '..', 'student.html'), 'utf8');
const core = loadCore();

function block(id) {
  const m = HTML.match(new RegExp('<div id="' + id + '"[^>]*>([\\s\\S]*?)\\n</div>'));
  assert.ok(m, id + ' 화면이 student.html에 있어야 함');
  return m[1];
}

test('CONFIG has the post-survey URL', () => {
  assert.equal(core.CONFIG.SURVEY_URL, SURVEY_URL);
});

test('s-survey is a screen with the title and the survey link', () => {
  assert.match(HTML, /<div id="s-survey" class="screen/);
  const b = block('s-survey');
  assert.match(b, /수고하셨습니다/);
  assert.match(b, /하단의 '설문 참여하기' 버튼을 눌러 설문조사를 완료해주세요/);
  assert.doesNotMatch(b, /페이지를 모두 닫아/);
  const a = b.match(/<a [^>]*id="survey-link"[^>]*>/);
  assert.ok(a, 'survey-link 앵커');
  assert.match(a[0], /target="_blank"/);
  assert.match(a[0], /rel="noopener noreferrer"/);
});

test('survey link href comes from CONFIG, not a second hard-coded copy', () => {
  assert.match(HTML, /getElementById\('survey-link'\)\.href\s*=\s*CFG\.SURVEY_URL/);
  assert.equal(HTML.split(SURVEY_URL).length - 1, 1, 'URL은 CONFIG에 한 번만');
});

test('end screen leads on to the survey screen', () => {
  const b = block('s-end');
  assert.match(b, /id="btn-to-survey"/);
  assert.match(b, /go\('survey'\)/);
});

test('survey screen lets students go back to their results', () => {
  assert.match(block('s-survey'), /go\('end'\)/);
});

test('end screen no longer tells students to hand the tablet over', () => {
  assert.doesNotMatch(HTML, /태블릿을 선생님께 전달해 주세요/);
});

test('teacher reset taps only on the start and survey titles', () => {
  assert.match(HTML, /getElementById\('start-title'\)\.addEventListener\('click', onLogoTap\)/);
  assert.match(HTML, /getElementById\('survey-title'\)\.addEventListener\('click', onLogoTap\)/);
  assert.doesNotMatch(HTML, /id="end-title"/);
  assert.doesNotMatch(HTML, /onBoardTap/);
});

test('teacher reset asks only to confirm the reset, not to download', () => {
  assert.doesNotMatch(HTML, /DOWNLOAD_CONFIRM/);
  assert.match(HTML, /function teacherResetFlow\(\) \{\n  if \(!confirm\(RESET_CONFIRM\)\) return false;/);
});
