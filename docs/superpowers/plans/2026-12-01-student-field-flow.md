# 학생 화면 현장 흐름 + 칠판 판서 리디자인 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `student.html`을 현장연구 흐름(시작 ID → 순서대로 문항 → 필기 → 인식 확인 → 채점 → 1회 재풀이 → 저장하고 다음 → 끝)으로 다시 만들고, 화면 전체를 "칠판 판서" 시각 체계로 바꾼다.

**Architecture:** `student.html` 한 파일 안에서 스크립트를 둘로 나눈다. `<script id="hongsu-core">`는 DOM에 손대지 않는 순수 로직이다(설정, 결과 분류, 학생에게 보일 내용, 진행 저장, 이벤트, 가짜 응답). 이 블록은 Node 내장 테스트 러너로 검증한다. `<script id="hongsu-app">`는 화면 렌더링과 조작을 맡고, 로직은 모두 `HongsuCore`를 호출해서 쓴다. 서버 코드는 바꾸지 않는다. 글꼴 파일만 Flask 기본 정적 폴더 `hongsu/static/fonts/`에 추가한다.

**Tech Stack:** 바닐라 JS(빌드 없음), Flask 서버(변경 없음), `node --test`(v26, 의존성 없음), pytest(기존), 시스템 python3 `fontTools`+`brotli`(글꼴 부분 파일 생성용, 일회성).

**Spec:** `docs/superpowers/specs/2026-12-01-student-field-flow-design.md`, 방향 계약 `.impeccable/surfaces/student-html.md`, 고른 스케치 `.impeccable/mocks/decision/assigned.html`, `PRODUCT.md`

## Global Constraints

- 작업 위치: `1126/hongsu-main`, 브랜치 `frontend-field`(`stabilize` 기준). 서버 코드(`hongsu/**/*.py`, `hongsu_server.py`, `rv2_*.py`, `prompts/`)는 수정하지 않는다.
- 단일 파일 `student.html`, 바닐라 JS, 빌드·프레임워크·npm 의존성 없음. 외부 CDN 없음(Google Fonts 포함).
- `admin.html`은 건드리지 않는다.
- 기본값: `CONFIG.FIELD_MODE = true`, `CONFIG.SHOW_DIAGNOSTICS = false`, `CONFIG.MAX_ATTEMPTS = 2`, `CONFIG.EVENTS_ENDPOINT = '/lesson_events'`, `CONFIG.LESSON_SEQUENCE = ['INV-R-01', …, 'INV-R-10']`.
- localStorage 키: `hongsu.progress`, `hongsu.events`.
- 색 토큰: 판 `#1E3B34`, 판 선 `#2C4C44`, 판 아랫단 `#18302A`, 분필 흰색 `#ECEDE4`, 흐린 분필 `#A9B5AC`, 노란 분필 `#F2D35B`(지금 할 일에만), 분홍 분필 `#EE7B6A`(틀린 줄에만), 연습장 `#FFFFFF`, 먹색 `#1B2622`, 보조 먹색 `#5E6B66`, 줄 `#E7E9E3`, 틀린 줄 배경 `#FDF1EE`.
- 글꼴: 본문 전부 Pretendard(400/500/700/800). 뚝딱감자체(`Tuktakpotato`)는 `.potato` 클래스 요소에만 쓴다(시작 제목, 문항 첫 등장 때 판 위 큰 번호, 결과 머리말, 끝 제목). 수식과 문장에는 쓰지 않는다.
- 금지: 이모지, 보라 계열, 그라데이션, 분필 질감, 손글씨풍 장식, 나무틀, 점수·배지·순위, "~볼까요?" 말투.
- 말투: Pretendard 안내문은 담백한 존댓말. 감자체 한 줄은 짧은 반말 외침.
- 학생 화면(기본 설정)에는 R코드, 오류 이름, J, "선생님 확인 필요", 기권 사실이 보이지 않는다.
- 기기 기준: 갤럭시 탭 세로, 뷰포트 800×1280 CSS px.

## Review Focus

1. 제출이나 채점 버튼을 응답이 오기 전에 두 번 누르면, `/grade` 기록이 같은 차수로 두 줄 생기면 안 된다. 요청 중에는 버튼이 비활성화되어야 한다. → Task 8 Step 4
2. 채점 중(결과 미수신)에 새로고침하면, 같은 문항 같은 차수의 문제 화면으로 돌아간다. 필기는 없으므로 다시 쓰고, 시도 횟수는 그대로다. → Task 4 `resumeTarget` 테스트
3. `LESSON_SEQUENCE`의 ID가 서버 문항 목록에 없으면, 그 문항을 건너뛰지 말고 시작 화면에 교사용 경고를 띄운다. 멈추지는 않는다. → Task 4 `resolveSequence` 테스트
4. 연구 ID 앞뒤 공백, 빈 값, 공백만 입력: 앞뒤는 잘라 쓰고, 빈 값은 시작할 수 없다. → Task 4 `normalizeStudentId` 테스트
5. localStorage를 쓸 수 없을 때(시크릿 모드, 용량 초과): 저장만 조용히 실패하고 흐름은 계속된다. → Task 4 예외 저장소 테스트

---

### Task 1: 브랜치, 문서 커밋, 코어 블록과 테스트 하네스

**Files:**
- Modify: `student.html` (`<script>` 앞에 `<script id="hongsu-core">` 블록 추가)
- Create: `tests/frontend/load_core.mjs`, `tests/frontend/config.test.mjs`
- Commit as-is: `PRODUCT.md`, `docs/superpowers/specs/…`, `docs/superpowers/plans/…`, `.impeccable/surfaces/student-html.md`, `.impeccable/mocks/decision/*.html`

**Interfaces:**
- Produces: `loadCore(): HongsuCore` (`tests/frontend/load_core.mjs`). `student.html`을 읽어 `script#hongsu-core` 본문을 `node:vm` 새 컨텍스트에서 실행하고 `context.HongsuCore`를 돌려준다.
- Produces: `HongsuCore.CONFIG`(Global Constraints의 기본값), `HongsuCore.parseFlags(search: string) -> {mock: string|null, reset: boolean}`.

- [ ] **Step 1: 브랜치 생성** `git switch -c frontend-field stabilize`. 기존 테스트가 통과하는지 확인한다: `.venv/bin/python -m pytest -q`. 기대 결과: `10 passed`.
- [ ] **Step 2: 실패하는 테스트 작성** `tests/frontend/config.test.mjs`:
  - `CONFIG.FIELD_MODE === true`, `CONFIG.SHOW_DIAGNOSTICS === false`, `CONFIG.MAX_ATTEMPTS === 2`, `CONFIG.EVENTS_ENDPOINT === '/lesson_events'`
  - `CONFIG.LESSON_SEQUENCE`가 `['INV-R-01','INV-R-02',…,'INV-R-10']`와 같음(deepEqual)
  - `parseFlags('?mock=wrong-correct')` → `{mock:'wrong-correct', reset:false}`, `parseFlags('?reset=1')` → `{mock:null, reset:true}`, `parseFlags('')` → `{mock:null, reset:false}`, `parseFlags('?mock=unknown')` → `mock:null`(알려진 시나리오 7개만 허용: `correct`, `correct-but-wrong-line`, `wrong-correct`, `wrong-wrong`, `review`, `incomplete`, `fail-once`)
- [ ] **Step 3: 실패 확인** `node --test tests/frontend/` → `HongsuCore` undefined로 FAIL.
- [ ] **Step 4: 구현** `student.html`의 `<head>` 끝에 `<script id="hongsu-core">`를 넣는다. `var HongsuCore = (function(){ … return {CONFIG, parseFlags, SCENARIOS}; })();` 형식이다. DOM과 `window` 참조는 금지하고, 전역은 `HongsuCore` 하나만 둔다.
- [ ] **Step 5: 통과 확인** `node --test tests/frontend/` → PASS.
- [ ] **Step 6: 커밋** `git add student.html tests/frontend PRODUCT.md docs .impeccable/surfaces .impeccable/mocks/decision/*.html && git commit -m "Add testable core block and field-flow docs"`

### Task 2: 결과 분류와 재풀이·해설 규칙

**Files:**
- Modify: `student.html` (`hongsu-core`)
- Test: `tests/frontend/classify.test.mjs`

**Interfaces:**
- Consumes: `/grade` 응답. 필드: `success`, `input_status`, `math_result_correct`, `main_error_code`, `review_needed`, `response_complete`, `steps:[{status:'ok'|'wrong'|'depends', text, code, explanation, depends_on_line_id}]`.
- Produces: `classifyResult(grade) -> 'pass'|'retry'|'rewrite'`, `afterResult(kind, attempt) -> 'next'|'retry'|'rewrite'`, `canShowSolution(kind, attempt) -> boolean`.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `pass`: `math_result_correct:true, input_status:'confirmed'`, `wrong` 줄 없음, `main_error_code:null`, `review_needed:false`, `response_complete:true`
  - `retry`: 답은 맞았지만 `wrong` 줄 하나(근거 오류) / 답은 맞았지만 `main_error_code:'R5'` / `math_result_correct:false` / `math_result_correct:null` + `review_needed:true` / `math_result_correct:true` + `response_complete:false`
  - `rewrite`: `input_status:'not_attempted'`, `input_status:'unreadable'`
  - `afterResult('pass',1)==='next'`, `afterResult('retry',1)==='retry'`, `afterResult('retry',2)==='next'`, `afterResult('rewrite',1)==='rewrite'`, `afterResult('rewrite',2)==='rewrite'`
  - `canShowSolution('pass',1)===true`, `canShowSolution('retry',1)===false`, `canShowSolution('retry',2)===true`, `canShowSolution('pass',2)===true`, `canShowSolution('rewrite',1)===false`
- [ ] **Step 2: 실패 확인** `node --test tests/frontend/classify.test.mjs` → FAIL.
- [ ] **Step 3: 구현** 위 세 함수를 `hongsu-core`에 추가하고 반환 객체에 넣는다. 차수 상한은 `CONFIG.MAX_ATTEMPTS`를 쓴다.
- [ ] **Step 4: 통과 확인** `node --test tests/frontend/` → PASS.
- [ ] **Step 5: 커밋** `git commit -am "Classify grading results for one-retry flow"`

### Task 3: 학생에게 보일 내용(studentView)

**Files:**
- Modify: `student.html` (`hongsu-core`)
- Test: `tests/frontend/view.test.mjs`

**Interfaces:**
- Consumes: `classifyResult`, `canShowSolution`, `CONFIG`
- Produces: `studentView(grade, attempt, cfg) -> {kind, headline, message, lines:[{n, text, status, note, explanation}], canRetry, canShowSolution, diagnostics: null | {code, name, justification, reviewNeeded, reviewReason}}`

문구는 그대로 쓴다(감자체 `headline`은 반말, `message`는 존댓말).

| 상황 | headline | message |
|---|---|---|
| pass | `깔끔하게 통과!` | `풀이가 처음부터 끝까지 맞았어요.` |
| retry, 1차 | `아직 끝나지 않았다, 한 번 더!` | 첫 `wrong` 줄이 있으면 `{n}번째 줄을 다시 살펴보고 고쳐 써 보세요.`, 없으면 `풀이를 처음부터 다시 살펴보고 고쳐 써 보세요.` |
| retry, 2차 | `여기까지! 해설로 확인하자` | `강조된 줄과 해설을 비교해 보세요.` |
| rewrite | `다시 써 줘!` | not_attempted면 `풀이가 비어 있어요. 다시 써서 제출해 주세요.`, unreadable이면 `글씨를 읽지 못했어요. 조금 더 크게 다시 써 주세요.` |

- [ ] **Step 1: 실패하는 테스트 작성**
  - 서버 `feedback.feedback`이 비어 있지 않으면 `message`는 그 값이다(retry 1차 포함).
  - `lines`: `wrong` 줄은 `note:'다시 볼 줄'`, `depends` 줄은 `note:'{depends_on_line_id}번 줄의 영향'`, `ok` 줄은 `note:''`.
  - `explanation`: 1차 retry에서는 모든 줄이 `''`. 2차이거나 `cfg.SHOW_DIAGNOSTICS===true`이면 서버 값이 그대로 들어간다.
  - `cfg.SHOW_DIAGNOSTICS===false`이면 `diagnostics===null`이고, `JSON.stringify(view)`에 `/\bR\d+\b/`, `'J1'`, `'선생님 확인'`이 없다(`step.code`·`main_error_code`가 `'R5'`, `justification_level`이 `'J1'`, `review_needed:true`인 입력으로).
  - `SHOW_DIAGNOSTICS===true`이면 `diagnostics.code==='R5'`.
  - 위 표의 문구와 정확히 일치한다.
- [ ] **Step 2: 실패 확인** → FAIL.
- [ ] **Step 3: 구현** `studentView`를 `hongsu-core`에 추가한다.
- [ ] **Step 4: 통과 확인** → PASS.
- [ ] **Step 5: 커밋** `git commit -am "Add student-facing result view with hidden diagnostics"`

### Task 4: 진행 저장, 복귀, 시퀀스, ID, 이벤트

**Files:**
- Modify: `student.html` (`hongsu-core`)
- Test: `tests/frontend/progress.test.mjs`, `tests/frontend/events.test.mjs`

**Interfaces:**
- Produces:
  - `normalizeStudentId(raw) -> string|null`
  - `resolveSequence(seq: string[], problems: {id}[]) -> {items: problem[], missing: string[]}`(`seq` 순서 유지)
  - `loadProgress(storage) -> Progress|null`, `saveProgress(storage, p) -> boolean`, `clearProgress(storage) -> void`
  - `Progress = {student_id, seq_index, attempt, phase: 'problem'|'grading'|'result'|'done', last_grade: object|null}`
  - `resumeTarget(p) -> {screen: 'start'|'problem'|'result'|'end', seq_index, attempt}`
  - `makeEvent(type, ctx, nowIso) -> {student_id, problem_id, attempt, event, answer_id, ts, client}`. `type`은 `lesson_start|problem_start|grade_shown|solution_viewed|problem_done|lesson_done|reset`. `client`는 `'student.html@field-1'`.
  - `appendLocalEvent(storage, ev) -> boolean`, `readLocalEvents(storage) -> ev[]`
  - `async postEvent(fetchFn, endpoint, ev) -> 'sent'|'skipped'`
  - storage는 `{getItem, setItem, removeItem}`를 주입받는다.

- [ ] **Step 1: 실패하는 테스트 작성**
  - `normalizeStudentId('  3-12 ')==='3-12'`, `normalizeStudentId('   ')===null`, `normalizeStudentId('')===null`
  - `resolveSequence(['INV-R-02','X-9','INV-R-01'], [{id:'INV-R-01'},{id:'INV-R-02'}])` → `items` id 순서 `['INV-R-02','INV-R-01']`, `missing ['X-9']`
  - 메모리 저장소에서 저장한 뒤 다시 읽으면 같은 값이 나온다. `clearProgress` 후에는 `null`이다.
  - 모든 메서드가 throw하는 저장소에서: `saveProgress`는 `false`를 돌려주고 throw하지 않는다. `loadProgress`는 `null`, `appendLocalEvent`는 `false`를 돌려준다.
  - 손상된 JSON(`'{'`)이 들어 있으면 `loadProgress`는 `null`이다.
  - `resumeTarget`: `null` → start. `phase:'grading'` → `problem`(같은 seq_index·attempt). `phase:'result'` + `last_grade` → `result`. `phase:'result'` + `last_grade:null` → `problem`. `phase:'done'` → `end`.
  - `postEvent`: 404 응답 → `'skipped'`, fetch reject → `'skipped'`, 200 → `'sent'`. 어느 경우에도 reject하지 않는다.
  - `makeEvent('grade_shown', {student_id:'3-12', problem_id:'INV-R-02', attempt:1, answer_id:'A-1'}, '2026-12-01T00:00:00Z')`가 위 형태와 정확히 같다.
- [ ] **Step 2: 실패 확인** → FAIL.
- [ ] **Step 3: 구현** 위 함수들을 `hongsu-core`에 추가한다. 저장소 접근은 모두 try/catch로 감싼다.
- [ ] **Step 4: 통과 확인** → PASS.
- [ ] **Step 5: 커밋** `git commit -am "Add progress persistence, sequence, id and event helpers"`

### Task 5: 가짜 채점(mock) 응답

**Files:**
- Modify: `student.html` (`hongsu-core`)
- Test: `tests/frontend/mock.test.mjs`

**Interfaces:**
- Consumes: `classifyResult`, `SCENARIOS`
- Produces:
  - `mockResponse(scenario, path, body, counters) -> {status:number, json:object}`. `counters`는 호출자가 들고 있는 `{grade:0}` 객체이고 함수가 증가시킨다.
  - `MOCK_PROBLEMS`: 10개 `{id, title, statement, correct_answer, unit:'역함수', type:'서술형'}`. 지문과 정답은 `materials/dataset_rv2.xlsx` 01_PROBLEMS에서 그대로 복사한다.
  - 대상 경로: `/admin/problems`(GET), `/ocr`, `/refine`, `/grade`, `/master_solution`, `/results`, `/lesson_events`.

- [ ] **Step 1: 실패하는 테스트 작성** 각 시나리오에서 `/grade`를 1차·2차 순서로 부르고, 응답을 `classifyResult`에 넣은 결과를 확인한다.
  - `correct`: 1차 `pass`
  - `correct-but-wrong-line`: 1차 `retry`(답은 맞고 `wrong` 줄 있음), 2차 `pass`
  - `wrong-correct`: `retry` → `pass`
  - `wrong-wrong`: `retry` → `retry`
  - `review`: `retry`(`review_needed:true`, `math_result_correct:null`) → `pass`
  - `incomplete`: `retry`(`response_complete:false`) → `pass`
  - `fail-once`: 첫 호출 `{status:502, json:{success:false, error:'mock: 채점 서버 응답 없음'}}`, 두 번째 호출 `retry`, 세 번째 호출 `pass`
  - `/master_solution` → 404 `{success:false, error:'모범답안이 등록되지 않았습니다'}`(실서버와 같음)
  - `/lesson_events` → 404. 모든 `/grade` 응답이 실서버 필드(`answer_id`, `steps`, `feedback:{feedback:'',detailed_feedback:'',next_focus:[]}` 등)를 갖는다.
  - `/ocr` → `{success:true, steps:[{index,text}]}`이며 줄 6개(INV-R-02 예시 풀이: 설계 스케치의 6줄)
- [ ] **Step 2: 실패 확인** → FAIL.
- [ ] **Step 3: 구현** `mockResponse`와 `MOCK_PROBLEMS`를 추가한다. 응답 샘플은 INV-R-02 풀이 6줄을 기본으로 쓰고, 시나리오별로 `steps`의 status만 바꾼다(4번 줄 wrong, 5·6번 줄 depends 등).
- [ ] **Step 4: 통과 확인** → PASS.
- [ ] **Step 5: 커밋** `git commit -am "Add mock grading scenarios for offline QA"`

### Task 6: 글꼴 파일

**Files:**
- Create: `hongsu/static/fonts/Pretendard-{Regular,Medium,Bold,ExtraBold}.subset.woff2`(다운로드 폴더 `Pretendard-1.3.9/web/static/woff2-subset/`에서 복사), `hongsu/static/fonts/Tuktakpotato.subset.woff2`, `hongsu/static/fonts/README.md`
- Test: `tests/test_static_fonts.py`

**Interfaces:**
- Produces: URL `/static/fonts/<파일명>`. Task 7의 `@font-face`가 이 경로를 쓴다.

- [ ] **Step 1: 실패하는 테스트 작성** `tests/test_static_fonts.py`: 기존 `tests/test_server.py`가 앱을 만드는 방식 그대로 Flask 테스트 클라이언트를 만든다. 다섯 파일 각각 `GET /static/fonts/<file>`이 200이고 본문이 `b'wOF2'`로 시작해야 한다.
- [ ] **Step 2: 실패 확인** `.venv/bin/python -m pytest -q tests/test_static_fonts.py` → 404로 FAIL.
- [ ] **Step 3: 파일 추가** Pretendard 네 파일을 복사한다. 뚝딱감자체는 감자체가 쓰는 문구(Task 3 표의 headline, 시작·끝 제목, 숫자, `/`, 공백, 문장부호)와 KS X 1001 완성형 2,350자를 남겨 부분 파일을 만든다. 명령은 `python3 -m fontTools.subset ~/Downloads/뚝딱감자체.ttf --text-file=<글자목록> --flavor=woff2 --output-file=hongsu/static/fonts/Tuktakpotato.subset.woff2`이다. `README.md`에는 다음을 적는다.
  - 출처: Pretendard 1.3.9, SIL OFL 1.1 / 뚝딱감자체 © 2026 guidang, 사용 허가는 준원 확인
  - 부분 파일을 만든 명령과 글자 범위
  - 서버 코드 변경 없이 Flask 기본 `/static/` 경로로 서빙된다는 점
- [ ] **Step 4: 통과 확인** `.venv/bin/python -m pytest -q` → 기존 10개와 새 테스트 모두 PASS.
- [ ] **Step 5: 커밋** `git add hongsu/static/fonts tests/test_static_fonts.py && git commit -m "Serve Pretendard and Tuktakpotato fonts from Flask static"`

### Task 7: 칠판 판서 시각 체계와 화면 골격 (시작·문항·필기·인식 확인)

**Files:**
- Modify: `student.html` (`<style>` 전체 교체, `<body>` 화면 마크업 교체, `manifest.json`은 손대지 않음)

**Interfaces:**
- Consumes: `CONFIG`, `parseFlags`, Task 6의 글꼴 URL
- Produces: 화면 id `s-start`, `s-problem`, `s-canvas`(전체 화면 오버레이), `s-ocr`, `s-grading`, `s-result`, `s-solution`, `s-end`. 개발용 `s-home`, `s-list`는 `FIELD_MODE=false`일 때만 보인다. 렌더 함수 `renderBoard(problem, seqIndex, total, attempt, {firstAppearance})`는 판 영역(진행 눈금 10칸, 문항 표기, 큰 번호, 지문)을 그린다.

이 작업 전에 `/Users/choejun-won/.claude/skills/impeccable/reference/craft-floor.md`를 읽는다. 기준 구성은 `.impeccable/mocks/decision/assigned.html`이다. 판 영역, 연습장 목록, 하단 노란 주 버튼의 배치·간격·크기를 이 스케치에서 가져온다.

- [ ] **Step 1: 스타일 교체** Global Constraints의 색 토큰을 `:root` 변수로 정의한다. `@font-face`로 `Pretendard`(400/500/700/800)와 `Tuktakpotato`를 선언하고 `font-display: swap`을 준다. 기존 보라 토큰과 `.chip` 계열은 모두 제거한다.
- [ ] **Step 2: 화면 마크업**
  - `s-start`: 판 위 감자체 제목 `역함수, 판서 시작`, 연구 ID 입력(`inputmode="text"`, 라벨 `연구 ID`), 노란 `시작하기` 버튼(빈 값이면 비활성).
  - `s-problem`: 판(문항) + 연습장의 풀이 미리보기. 하단 주 버튼은 필기 전 `풀이 쓰기`, 필기 후 `제출하기`. 사진 업로드는 FIELD_MODE에서 숨긴다.
  - `s-canvas`: 상단 도구줄에 텍스트 버튼 `완료`, `펜`, `지우개`, `되돌리기`, `전체 지우기`(이모지 없음). 접히는 문항 띠는 판 색으로 칠한다. 기존 펜 로직(`onPointerDown` 등)은 그대로 둔다.
  - `s-ocr`: 인식된 줄 목록(번호, 연습장 줄), 수정 입력, `이대로 채점하기`.
- [ ] **Step 3: 감자체 첫 등장 규칙** 큰 문항 번호는 그 문항이 처음 뜰 때만 감자체(`.potato`)로 그린다. 같은 문항의 다시 그리기(인식 화면에서 돌아올 때, 2차 시도)에서는 Pretendard 800으로 그린다. `renderBoard`의 `firstAppearance` 인자로 구분한다.
- [ ] **Step 4: 화면 확인** 개발 서버를 `.venv/bin/flask --app hongsu_server run -p 5055`로 띄우고 `http://127.0.0.1:5055/student?mock=correct`를 800×1280에서 연다(Playwright MCP `browser_resize 800 1280`). 확인할 것:
  - 시작 → 문항 1 → 필기 → 인식 확인까지 화면이 깨지지 않는다.
  - 이모지와 보라색이 없다.
  - 노란색은 진행 눈금 현재 칸, 큰 번호, 주 버튼에만 있다.
- [ ] **Step 5: 커밋** `git commit -am "Rebuild student screens in chalkboard visual system"`

### Task 8: 흐름 컨트롤러 (채점, 결과, 재풀이, 해설, 다음, 끝, 복구, 초기화, 이벤트)

**Files:**
- Modify: `student.html` (`<script id="hongsu-app">`, 기존 `go`, `startGrading`, `renderGradeResult`, `retryProblem`, `showSolution`, `loadHome` 대체)

**Interfaces:**
- Consumes: Task 2~5의 모든 코어 함수, Task 7의 화면 id와 `renderBoard`
- Produces: 앱 상태 `app = {flags, studentId, items, seqIndex, attempt, phase, lastGrade, busy, gradeCounters}`, `apiFetch(path, opts)`(`flags.mock`이면 `mockResponse`, 아니면 `fetch`)

- [ ] **Step 1: 시작과 복구** 처음 열면 `parseFlags(location.search)`를 읽는다.
  - `reset`이면 확인 창 → `clearProgress` → `reset` 이벤트를 로컬에 남긴다.
  - 시작 화면 로고(판 제목)를 5회 연속 탭해도 같은 초기화를 한다. 탭 간격이 1.5초를 넘으면 횟수를 다시 센다.
  - 이어서 `/admin/problems` → `resolveSequence(loadSequence(), problems)` → `resumeTarget(loadProgress())` 순으로 화면을 정한다. `loadSequence()`는 지금은 `CONFIG.LESSON_SEQUENCE`를 돌려주는 한 줄 함수다. 나중에 서버 순서 엔드포인트가 생기면 이 함수만 바꾼다(설계 Q8·Q17).
  - `missing`이 있으면 시작 화면에 교사용 경고 한 줄을 띄운다(`순서에 없는 문항 ID: X-9`).
  - `FIELD_MODE=false`면 기존 홈으로 간다.
- [ ] **Step 2: 채점과 결과** `/grade` 본문은 `{problem_id, solution_steps, input_status:'confirmed', attempt_count: app.attempt, student_id: app.studentId}`이다.
  - 성공하면 `saveProgress({phase:'result', last_grade})`를 먼저 하고 화면을 그린다. 이어서 `grade_shown` 이벤트를 보낸다.
  - 실패(응답 오류·네트워크 오류)하면 같은 차수로 `다시 시도` 버튼을 보여 준다. 시간 제한은 두지 않는다.
  - 채점 중에는 `AI가 확인 중` 문구와 `mm:ss` 경과 시간을 표시한다.
  - `/ocr` 실패도 같은 원칙이다. 같은 필기로 `다시 시도`를 보여 주고, 차수는 바꾸지 않는다.
- [ ] **Step 3: 결과 화면** `studentView`로 그린다.
  - 머리말은 감자체 `headline`이다.
  - 연습장 줄 목록: 틀린 줄은 배경 `#FDF1EE`, 왼쪽 6px 분홍 띠, 분홍 물결 밑줄(`text-decoration: underline wavy`), `다시 볼 줄` 표시를 붙인다. 영향 줄은 흐리게 하고 `n번 줄의 영향` 칩을 붙인다.
  - 주 버튼은 `afterResult`에 따라 정한다: `고쳐 풀기`(attempt+1, 필기 초기화, phase problem) / `저장하고 다음`(`problem_done` 이벤트, seq_index+1, attempt 1) / `다시 쓰기`(차수 유지).
  - `canShowSolution`이 참일 때만 `해설 보기` 보조 버튼을 보여 준다. 해설 화면은 `/master_solution`이 성공하면 모범 풀이와 정답, 실패하면 `correct_answer` 한 줄만 보여 준다(오류 화면 아님). 이때 `solution_viewed` 이벤트를 보낸다.
  - 서버 피드백에 `detailed_feedback`이나 `next_focus`가 있으면, message 아래 `자세히 보기` 접이식 영역과 짧은 목록으로 보여 준다(설계 Q6의 응답 구조).
  - `SHOW_DIAGNOSTICS=true`면 결과 아래에 진단 상자(R코드·J·검토)를 보여 준다.
  - 마지막 문항 뒤에는 `s-end`(감자체 `끝! 수고했어`, 안내 `모든 문항을 마쳤어요. 태블릿을 선생님께 돌려주세요.`)로 가서 `lesson_done` 이벤트를 남기고 `clearProgress`한다.
- [ ] **Step 4: 중복 제출 방지** `app.busy`가 참인 동안 제출·채점·저장 버튼을 `disabled`로 두고 핸들러는 즉시 반환한다. 확인: mock `fail-once`에서 `이대로 채점하기`를 빠르게 두 번 누른다. `gradeCounters.grade`가 1만 증가해야 한다(브라우저 콘솔에서 `app.gradeCounters.grade`로 확인).
- [ ] **Step 5: 이벤트 전송** 모든 이벤트는 `appendLocalEvent` 후 `postEvent(apiFetch, CONFIG.EVENTS_ENDPOINT, ev)`로 보낸다. 개발용 내보내기: `?mock` 또는 `FIELD_MODE=false`일 때만 시작 화면에 `기록 내려받기` 링크를 보여 준다. 이 링크는 `readLocalEvents` JSON을 Blob으로 내려받게 한다.
- [ ] **Step 6: 흐름 확인** 일곱 시나리오를 `?mock=<시나리오>`로 800×1280에서 끝까지 진행한다(Playwright MCP).
  - 각 시나리오에서 결과 머리말과 버튼이 Task 3 표·Task 2 규칙과 일치하는지 본다.
  - 1차 retry 결과에서 `해설 보기`가 없는지 본다.
  - 결과 화면에서 새로고침하면 같은 결과가 복원되는지 본다.
  - 채점 중 새로고침하면 같은 차수의 문항 화면으로 가는지 본다.
- [ ] **Step 7: 기존 코드 정리** 쓰이지 않게 된 함수와 마크업(기존 홈 통계, `reveal_answer` 표시, 보라 칩)을 지운다. 개발용 홈·목록은 `FIELD_MODE=false` 경로로 남긴다. `node --test tests/frontend/`와 `.venv/bin/python -m pytest -q`가 모두 PASS인지 확인한다.
- [ ] **Step 8: 커밋** `git commit -am "Wire field flow: one retry, solution gating, resume, reset, events"`

### Task 9: QA, 마무리 검토, DESIGN.md, PR

**Files:**
- Create: `DESIGN.md`, `.impeccable/design.json`(documenter 산출), `.impeccable/review/*.png`(커밋 안 함)
- Modify: `../정리/04_프론트엔드_결정_다연전달.md`(검증 결과 한 줄)

- [ ] **Step 1: 자동 QA** `/qa`(gstack QA)를 `http://127.0.0.1:5055/student?mock=<시나리오>` 일곱 개에 대해 800×1280으로 돌린다. 발견된 문제는 고치고 다시 돌린다.
- [ ] **Step 2: 완료 기준 점검**(설계 문서 §7) 1~4번과 6번을 체크리스트로 확인한다. 5번(실서버 실채점)은 API 키가 있는 환경이 필요하다. 다연이나 준원이 실제 키로 한 문항을 돌리고 결과를 PR에 적는다.
- [ ] **Step 3: Impeccable 마무리**
  - `impeccable first-viewport http://127.0.0.1:5055/student?mock=wrong-correct --capture .impeccable/review`를 실행한다.
  - `impeccable detect --json student.html`을 실행해 기계적으로 고칠 수 있는 지적을 고친다.
  - `impeccable-finish-reviewer`를 새로 띄운다. 입력: 원 요청, 확정 답변, `student.html`, 캡처 경로, 방향 계약, `assigned.html`(비평 기준), craft-floor 경로, "code-led, 이미지 생성 없음".
  - 판정어(ship/fix/rebuild/recapture)에 따라 처리한다.
  - `impeccable-documenter`로 `DESIGN.md`와 `.impeccable/design.json`을 쓴다.
- [ ] **Step 4: 커밋과 PR**
  - `git add DESIGN.md .impeccable/design.json student.html && git commit -m "Document chalkboard design system"`
  - `git push -u origin frontend-field`. 권한이 없으면 fork에 push한다.
  - `gh pr create --base stabilize`로 PR을 연다. 본문에 들어갈 것: 설계 문서 링크, 다연 서버 요청 목록(`04_프론트엔드_결정_다연전달.md`의 표), mock 사용법, 완료 기준 체크 결과, 실서버 확인 대기 항목.
