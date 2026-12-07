# Hongsu 현장 앱 DB 스키마

작성: 이다연 (2026-12-07 기준)

SQL 전체본은 `sql/schema_hongsu_field.sql`입니다. 칸별 한 줄 설명은 SQL 주석에 있고, 이 문서에는 분석에 주로 쓰는 칸만 적었습니다. 서버 이전, 환경변수, 기록 유실 방지는 `docs/인계_서버_현장앱.md`를 봐 주세요.


## 1. 개요

| 표 | 내용 | 한 행 | 쓰는 곳 |
|---|---|---|---|
| `rv2_gradings` | AI 채점 결과 | 채점 요청 1건 | 서버 |
| `lesson_events` | 학생 화면 동작 (문항 시작, 줄 수정, 결과 확인, 힌트 등) | 동작 1건 | 태블릿 → 서버 |
| `ocr_images` | 손글씨 원본 이미지와 인식 결과 | 인식 요청 1건 | 서버 (실패 시 태블릿이 재전송) |
| `student_ids` | 연구 ID 배정 기록과 임시 번호 짝 | 학생 1명 | 서버 |
| `human_labels` | 사람이 붙인 검수 라벨 | 라벨 1건 | 연구팀 (앱은 쓰지 않음) |
| `problem_order` | 화면 번호 ↔ `problem_id` | 문항 1개 | 연구팀 (SQL에 미리 들어 있음) |

앞의 4개는 서버가 처음 저장할 때 자동으로 만들고, 뒤의 2개는 SQL로 만듭니다.

이름, 학번은 저장하지 않습니다. 학생은 연구 ID(`student_id`)로만 구분합니다.

### 연구 ID

- 학생이 '시작하기'를 누르면 서버가 `S001`, `S002` … 순으로 매깁니다. 전체 수업에서 겹치지 않고, 화면에는 보이지 않습니다.
- 새로고침하면 태블릿에 저장된 번호로 이어 갑니다. 교사 초기화 후 다시 시작하면 새 번호를 받습니다.
- 시작할 때 서버에 연결되지 않으면 임시 번호(`T-…`)로 진행하고, 연결되면 서버 번호를 받아 `student_ids`(temp_id → student_id)와 `id_assigned` 이벤트에 남깁니다. 이 학생의 기록은 `student_id`가 임시 번호로 남아 있으므로 분석할 때 `student_ids`로 바꿔 읽어야 합니다.

### 한 문항을 푸는 동안 쌓이는 기록

```
problem_start (attempt 1)                  → lesson_events
  필기 후 '제출'                            → lesson_events: canvas_process (길면 여러 건)
                                             + ocr_images 1행 (인식에 실패해도 이미지는 저장)
  (인식 실패 시)                            → lesson_events: ocr_failed, 이어서 ocr_retry 또는 ocr_rewrite
                                               ocr_retry는 같은 이미지를 다시 읽으므로 ocr_images에 1행 추가
  인식된 줄 확인, 수정 후 제출                → lesson_events: lines_edited (ocr_id, 인식 원문, 제출본)
  채점                                      → rv2_gradings 1행 (answer_id)
  결과 화면                                 → lesson_events: grade_shown
  ('힌트 한 번 더')                         → lesson_events: hint_used
  '고쳐 쓰기' → problem_start (attempt 2, retry_reason)
  다시 쓰고 제출                             → ocr_images, lines_edited
  백그라운드 채점 (결과 미표시)               → rv2_gradings, lesson_events: grade_done
problem_done                               → lesson_events
```

- 1차에 맞으면 2차 없이 `problem_done`으로 넘어갑니다. 10문항이 끝나면 `lesson_done`입니다.
- 끝 화면의 '풀이 결과 다시 보기'는 기록하지 않습니다.
- 1차 채점이 30초를 넘기면(`grade_timeout`) 학생이 '다시 시도' 또는 '다음 문제로'를 고릅니다. 어느 쪽이든 앞선 요청도 서버에서 끝까지 처리되므로 한 시도에 `rv2_gradings`가 2행 생길 수 있습니다.
  - '다시 시도': 학생이 본 결과는 `grade_shown`의 `answer_id`
  - '다음 문제로'(`grade_skipped`): 그 풀이를 백그라운드로 다시 채점하고, `grade_done`(attempt 1, `skipped: true`)의 `answer_id`를 씀. 2차 없음
- 1차 채점이 서버 오류나 연결 끊김으로 실패하면 화면에 '다시 시도'만 나오고, 실패 자체는 `lesson_events`에 남지 않습니다. 풀이는 `lines_edited`에 이미 있습니다.

### 표를 잇는 키

| 키 | 연결 |
|---|---|
| `student_id` + `problem_id` + `attempt` | 세 표 공통 (`rv2_gradings`에서는 `attempt_count`) |
| `answer_id` | `rv2_gradings` ↔ `lesson_events`(grade_shown, grade_done, grade_record, problem_done, solution_viewed) ↔ `human_labels` |
| `ocr_id` | `ocr_images` ↔ `lesson_events`의 lines_edited `payload.ocr_id` |
| `problem_id` | 모든 표 ↔ `problem_order` |


## 2. 표별 주요 칸

### 2.1 `rv2_gradings`

| 칸 | 형식 | 값 |
|---|---|---|
| `answer_id` | text | 채점 1건의 고유 ID |
| `student_id`, `problem_id`, `attempt_count` | text, text, integer | attempt_count 1 = 1차, 2 = 2차 |
| `answer_text` | text | 채점에 들어간 풀이 (학생이 확인, 수정한 줄) |
| `lines` | jsonb | 줄별 판정 배열. `no`(줄 번호), `student_text`, `matched_criterion`(기준 번호), `judgment`(ok / wrong / depends 등), `violated_criterion`, `code`(R1~R11), `quote`, `reason`, `depends_on` |
| `main_error_code` | text | 주 오류 코드, 없으면 NULL |
| `justification_level` | text | J0 / J1 / J2 |
| `justification_reason` | text | J 판정 근거 |
| `math_result_correct` | boolean | 결론 정답 여부 |
| `review_needed`, `review_reason` | boolean, text | 모델의 '사람 확인 필요' 표시와 사유 |
| `response_complete` | boolean | 풀이 완결 여부 |
| `outcome` | text | graded / review / incomplete / not_attempted / unreadable / error |
| `code_candidates` | jsonb | 복수 코드 후보 |
| `prompt_version`, `codebook_version`, `model`, `git_commit` | text | 채점에 쓴 프롬프트, 코드북, 모델, 서버 버전 |
| `cost_usd` | numeric | 비용 |
| `raw_responses` | jsonb | 모델 응답 원문. 태블릿이 재전송한 결과에는 비어 있음 |

### 2.2 `lesson_events`

| 칸 | 형식 | 값 |
|---|---|---|
| `event` | text | 이벤트 종류 (3장) |
| `student_id`, `problem_id`, `attempt` | text, text, integer | |
| `answer_id` | text | 채점 관련 이벤트일 때 |
| `client_ts` | text | 태블릿 시각. 순서는 이 값으로 봅니다 (`created_at`은 서버 수신 시각이라 재전송분은 늦을 수 있음) |
| `result_status` | text | grade_shown, grade_done의 결과 상태 |
| `retry_reason` | text | 2차 problem_start의 사유 |
| `event_id` | text | 이벤트 고유 ID (UNIQUE, 중복 저장 방지) |
| `payload` | jsonb | 태블릿이 보낸 본문 전체 (3장) |

### 2.3 `ocr_images`

| 칸 | 형식 | 값 |
|---|---|---|
| `ocr_id` | text | 인식 1건의 고유 ID (UNIQUE) |
| `student_id`, `problem_id`, `attempt` | | |
| `image`, `mime_type`, `image_bytes`, `image_sha256` | bytea, text, integer, text | 원본 이미지, 형식, 크기, 해시 |
| `gemini_steps` | jsonb | 줄별 인식 결과 (학생에게 보여 준 줄) |
| `mathpix_raw` | text | 사용하지 않음 (12/7 이전 테스트 기록에만 값 있음) |


## 3. `lesson_events` 이벤트와 payload

모든 payload에 공통으로 `student_id`, `problem_id`, `attempt`, `event`, `answer_id`, `ts`(= client_ts), `client`, `event_id`가 있습니다. 아래는 그 외 항목입니다.

| 이벤트 | 시점 | 추가 항목 |
|---|---|---|
| `lesson_start` | '시작하기' | `id_source`: server / temp, `temp_id` |
| `id_assigned` | 임시 번호 학생이 서버 번호를 받음 | `temp_id`, `assigned_id`. 이 이벤트의 `student_id`는 임시 번호 |
| `problem_start` | 문항 시작(1차), '고쳐 쓰기'(2차) | 2차만 `retry_reason`: retry / incomplete / abstain |
| `page_turn` | 필기판 위아래 이동 | `dir`: up / down |
| `canvas_process` | 필기판 '제출' | 필기 과정 (아래 별도 설명) |
| `ocr_failed` | 인식 결과가 비어 '글씨를 읽지 못했어요' 표시 | `ocr_id`, `reason`: no_lines / error / no_response |
| `ocr_retry` | 인식 실패 화면에서 '다시 시도' | `ocr_id` (실패한 이미지) |
| `ocr_rewrite` | 인식 화면에서 '다시 쓰기' | `ocr_id`, `after`: failed / read / loading |
| `lines_edited` | 인식된 줄 제출 (수정 여부와 무관하게 매번) | `ocr_id`, `ocr_original`(인식 원문), `submitted`(제출본), `added`, `deleted`, `edited` |
| `grade_shown` | 1차 결과 화면 표시 | `result_status`: pass / retry / incomplete / abstain / rewrite, `review_needed`, `codes`, `line_mapping`([{`student_line`, `matched_criterion`, `code`}]), `unjudged`, `question_shown`(질문 표시 여부), `hint_offered`(힌트 버튼 표시 여부) |
| `grade_done` | 백그라운드 채점 완료 (2차, 또는 시간 초과로 넘긴 1차 `skipped: true`) | grade_shown의 `result_status`~`unjudged`, `no_second_attempt`, `skipped`, `retries` |
| `grade_failed` | 백그라운드 채점 실패 | `final`, `still_retrying`, `http_status`, `error`, `steps`, `no_second_attempt`, `skipped` (아래 설명) |
| `grade_timeout` | 1차 채점 30초 초과 | `waited_ms` |
| `grade_skipped` | 시간 초과 후 '다음 문제로' | `reason`: timeout, `no_second_attempt`: true |
| `grade_record` | 서버가 채점 결과를 DB에 못 넣었다고 응답해 태블릿이 결과 전체를 재전송. 서버가 `rv2_gradings`에도 저장 | `grade` |
| `hint_used` | '힌트 한 번 더' | `code` (첫 오류 줄의 코드, 학생 화면에는 미표시) |
| `problem_done` | 문항 종료 | `hint_used`, 시간 초과로 넘겼으면 `no_second_attempt`, `reason`: grading_timeout |
| `lesson_done` | 10문항 제출 완료 | `timed_out`, `pending_jobs` |
| `solution_viewed` | 해설 보기 (현장 설정에서 꺼져 있어 기록되지 않음) | 없음 |
| `reset` | 교사 초기화 | 없음 |

### `canvas_process`

- `canvas_id`, `part` / `parts`: 길면 여러 건으로 나뉩니다. 같은 `canvas_id`를 `part` 순으로 이으면 전체입니다.
- `strokes`, `erases`, `undos`, `clears`: 횟수
- `started_at`: 첫 획을 시작한 실제 시각. `problem_start`와의 차이가 첫 획 전 시간입니다.
- `duration_ms`: 첫 획부터 마지막 동작까지
- `log`: [{`t`(동작 끝 시각, ms), `t0`(stroke, erase의 시작 시각), `action`: stroke / erase / undo / clear, `tool`, `w`, `pts`[x,y,…] 또는 `removed`}]
- 획 사이 쉰 시간 = 다음 획 `t0` − 앞 획 `t`. 마지막 동작 후 제출까지 = 이벤트 `ts` − (`started_at` + `duration_ms`)
- 캔버스 1600×6400 단위, 좌표는 정수, 점은 하나 걸러 저장. 항목이 너무 크면 좌표를 줄이고 `thinned: true`

### `grade_failed`

서버 오류나 연결 끊김은 3회 실패 시 `final: false, still_retrying: true`로 한 번 남기고, 성공할 때까지 계속 재전송합니다(성공하면 `grade_done`). 재전송해도 소용없는 오류(문항 없음, 형식 오류)만 `final: true`로 남기고 중단합니다.


## 4. 이미지 저장

이미지는 `ocr_images.image`(bytea)에 그대로 들어갑니다. DB 덤프만으로 이미지까지 옮겨집니다.

용량은 학생 1명이 10문항을 2회씩 풀 때 `ocr_images` 약 2.5MB, `lesson_events` 약 1MB(대부분 `canvas_process`)였습니다. 테스트 필기는 실제보다 획이 많아 실제로는 이보다 작을 것으로 봅니다.

별도 파일 저장소(S3 등)로 옮기실 경우 `image`를 비우고 위치를 담을 칸(예: `image_uri`)을 추가하면 됩니다. `ocr_id`, `image_sha256`, `image_bytes`는 그대로 두어 주세요.


## 5. 연구용 표

앱 코드는 이 두 표를 읽거나 쓰지 않습니다.

- `human_labels`: 검수 라벨. 모델 출력과 분리해 저장합니다. 답안마다 주 코드, 첫 오류(기준 번호), J, 모델과 일치 여부를 두고, 모델이 틀렸다고 본 줄마다 사람 코드와 '목록 밖 오류' 여부(`line_labels`의 `out_of_list`)를 둡니다. 채점 1건에 여러 사람, 여러 차수 라벨을 둘 수 있습니다(`answer_id`, `labeler`, `label_round` 조합이 고유).
- `problem_order`: 화면 번호 1~10과 `problem_id`. 이번 수업 10문항이 SQL에 들어 있습니다.


## 6. 검수 엑셀

`tools/export_review.py`(또는 `검수엑셀_내보내기.bat`)가 DB를 읽기만 해서 `field_data/검수_날짜.xlsx`를 만듭니다.

| 시트 | 내용 |
|---|---|
| 답안 | 채점 1건 = 1행. [모델] 열과 빈 [사람] 열 (`human_labels`와 같은 항목) |
| 틀린줄 | 모델이 틀렸다고 본 줄. 코드가 빈 줄은 '목록 밖 후보' |
| 채점없음 | 제출했지만 채점 행이 없는 시도 |
| 이미지 | 저장된 손글씨 원본 전체와 해시 확인 |

원본 이미지는 엑셀 옆 `검수_날짜_이미지/` 폴더에 저장되고, 답안, 채점없음 시트의 '원본 이미지' 칸에서 바로 열립니다. 학생 풀이가 들어 있으므로 저장소에 올리지 않습니다.


## 7. SQL 실행

| 작업 | 명령 |
|---|---|
| 표 6개 생성 | `psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/schema_hongsu_field.sql` |
| 쿼리 실행 | `psql "$DATABASE_URL" -c "SELECT count(*) FROM lesson_events"` |
| CSV 저장 | `psql "$DATABASE_URL" -c "\copy (쿼리) TO '파일.csv' WITH (FORMAT csv, HEADER)"` |
| 백업 | `pg_dump "$DATABASE_URL" -Fc -f hongsu_20261221.dump` |
| 복원 | `pg_restore -d "$새_DATABASE_URL" --no-owner hongsu_20261221.dump` |

- SQL 파일은 여러 번 실행해도 됩니다 (`IF NOT EXISTS`, `ON CONFLICT DO NOTHING`).
- CSV는 UTF-8입니다.
- 이미지는 SQL 대신 검수 엑셀 스크립트로 꺼냅니다.

### 수업 직전 테스트 기록 삭제

```sql
TRUNCATE rv2_gradings, lesson_events, ocr_images, student_ids RESTART IDENTITY;
```

`RESTART IDENTITY`가 있어야 연구 ID가 S001부터 다시 시작합니다. 연구용 표 2개는 비우지 않습니다. 되돌릴 수 없으므로 실행 전에 백업 부탁드립니다.


## 8. 확인 쿼리

수업 중, 수업 직후 기록 적재를 확인하는 쿼리입니다. 모두 읽기 전용입니다.

### 8.1 표별 행 수와 마지막 기록 시각

```sql
SELECT 'rv2_gradings' AS 표, count(*) AS 행수, max(created_at) AS 마지막 FROM rv2_gradings
UNION ALL SELECT 'lesson_events', count(*), max(created_at) FROM lesson_events
UNION ALL SELECT 'ocr_images', count(*), max(created_at) FROM ocr_images
UNION ALL SELECT 'student_ids', count(*), max(created_at) FROM student_ids;
```

수업 중 `마지막`이 몇 분째 그대로면 `/health?deep=1`을 확인해 주세요.

### 8.2 오늘 학생별 진행

```sql
SELECT student_id,
       count(DISTINCT problem_id) FILTER (WHERE event = 'problem_done') AS 끝낸_문항,
       bool_or(event = 'lesson_done') AS 수업_끝,
       max(client_ts) AS 마지막_기록
FROM lesson_events
WHERE created_at >= current_date
GROUP BY student_id
ORDER BY student_id;
```

### 8.3 제출했는데 채점 행이 없는 시도

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.client_ts
FROM lesson_events e
WHERE e.event = 'lines_edited'
  AND NOT EXISTS (
    SELECT 1 FROM rv2_gradings g
    WHERE g.student_id = e.student_id AND g.problem_id = e.problem_id
      AND g.attempt_count = e.attempt)
ORDER BY e.client_ts;
```

수업 직후에는 백그라운드 채점이 남아 있을 수 있습니다. 태블릿마다 '서버로 보낼 기록'이 0건인 뒤에도 남는 행이 실제 누락입니다. 풀이는 `lines_edited`의 `payload.submitted`에 있어 재채점할 수 있습니다.

### 8.4 원본 이미지가 없는 제출

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.payload->>'ocr_id' AS ocr_id
FROM lesson_events e
WHERE e.event = 'lines_edited'
  AND NOT EXISTS (SELECT 1 FROM ocr_images o WHERE o.ocr_id = e.payload->>'ocr_id');
```

### 8.5 채점 오류와 최종 실패

```sql
SELECT created_at, student_id, problem_id, attempt_count AS attempt, outcome, error
FROM rv2_gradings WHERE outcome = 'error'
UNION ALL
SELECT created_at, student_id, problem_id, attempt, 'grade_failed', payload->>'error'
FROM lesson_events WHERE event = 'grade_failed' AND (payload->>'final')::boolean
ORDER BY created_at;
```

### 8.6 임시 번호로 시작한 학생

```sql
SELECT temp_id, student_id, created_at FROM student_ids WHERE temp_id IS NOT NULL ORDER BY seq;
```

이 학생들의 기록은 `student_id`가 `T-…`로 남아 있습니다. 9장 쿼리는 이 표로 연구 ID로 바꿔 읽습니다.


## 9. 내보내기 쿼리

분석용 쿼리입니다. CSV로 저장하려면 7장의 `\copy`로 감싸면 됩니다.

### 9.1 학생이 본 1차 결과 (답안 1건 = 1행)

```sql
SELECT COALESCE(s.student_id, e.student_id) AS 연구id, po.display_no AS 화면번호, e.problem_id,
       e.result_status AS 학생이_본_결과, g.main_error_code, g.justification_level,
       g.math_result_correct, g.review_needed, g.review_reason, g.answer_text, e.answer_id
FROM lesson_events e
JOIN rv2_gradings g ON g.answer_id = e.answer_id
LEFT JOIN student_ids s ON s.temp_id = e.student_id
LEFT JOIN problem_order po ON po.problem_id = e.problem_id AND po.lesson_label = '2026-12 역함수'
WHERE e.event = 'grade_shown'
ORDER BY 1, 2;
```

### 9.2 시도별 채점 (1차, 2차, 시간 초과로 넘긴 1차 포함)

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.event, e.result_status,
       g.main_error_code, g.math_result_correct, e.answer_id
FROM lesson_events e
JOIN rv2_gradings g ON g.answer_id = e.answer_id
WHERE e.event IN ('grade_shown', 'grade_done')
ORDER BY e.student_id, e.problem_id, e.attempt;
```

한 시도에 채점 행이 여러 개일 수 있으므로(1장) `rv2_gradings`를 바로 세지 말고 `grade_shown`, `grade_done`의 `answer_id`로 골라 주세요.

### 9.3 줄별 판정 펼치기 (줄 1개 = 1행)

```sql
SELECT g.answer_id, g.student_id, g.problem_id, g.attempt_count,
       (l->>'no')::int AS 줄, l->>'student_text' AS 학생_줄, l->>'judgment' AS 판정,
       l->>'code' AS 코드, l->>'matched_criterion' AS 맞춘_기준, l->>'violated_criterion' AS 어긴_기준,
       l->>'reason' AS 사유
FROM rv2_gradings g, jsonb_array_elements(g.lines) AS l
WHERE g.answer_id IN (SELECT answer_id FROM lesson_events WHERE event IN ('grade_shown', 'grade_done'))
ORDER BY g.answer_id, 줄;
```

### 9.4 문항별 주 오류 코드 분포

```sql
SELECT g.problem_id, g.attempt_count, COALESCE(g.main_error_code, '(없음)') AS 주코드, count(*) AS 답안수
FROM rv2_gradings g
WHERE g.answer_id IN (SELECT answer_id FROM lesson_events WHERE event IN ('grade_shown', 'grade_done'))
GROUP BY 1, 2, 3
ORDER BY 1, 2, 4 DESC;
```

### 9.5 문항별 재시도 화면과 힌트 사용

```sql
SELECT problem_id,
       count(*) FILTER (WHERE result_status = 'retry') AS 재시도_화면,
       (SELECT count(*) FROM lesson_events h
        WHERE h.event = 'hint_used' AND h.problem_id = e.problem_id) AS 힌트_누름
FROM lesson_events e
WHERE event = 'grade_shown'
GROUP BY problem_id
ORDER BY problem_id;
```

### 9.6 인식 결과 수정 정도

```sql
SELECT student_id, problem_id, attempt,
       payload->'ocr_original' AS 인식_원문, payload->'submitted' AS 제출본,
       (payload->>'added')::int AS 추가, (payload->>'deleted')::int AS 삭제, (payload->>'edited')::int AS 수정
FROM lesson_events
WHERE event = 'lines_edited'
ORDER BY student_id, problem_id, attempt, client_ts;
```

### 9.7 비용과 이미지 용량

```sql
SELECT sum(cost_usd) AS 채점비용_usd, count(*) AS 채점수 FROM rv2_gradings;
SELECT sum(cost_usd) AS 인식비용_usd, count(*) AS 인식수,
       round(sum(image_bytes) / 1024.0 / 1024.0, 1) AS 이미지_mb
FROM ocr_images;
```

위 쿼리는 모두 PostgreSQL 16에서 이 SQL로 만든 표에 예시 데이터를 넣어 실행해 확인했습니다.
