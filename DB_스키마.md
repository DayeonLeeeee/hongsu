# Hongsu 현장 앱 DB 스키마

작성: 이다연 (2026-12-07 기준)

DDL은 `sql/schema_hongsu_field.sql`이며 칸별 설명은 SQL 주석에 있습니다. 서버가 처음 저장할 때 같은 DDL로 표를 자동 생성합니다.


## 1. 개요

| 표 | 내용 | 행 단위 | 작성 주체 |
|---|---|---|---|
| `gradings` | AI 채점 결과 | 채점 요청 1건 | 서버 |
| `lesson_events` | 학생 화면 동작 (문항 시작, 줄 수정, 결과 확인, 힌트 등) | 동작 1건 | 태블릿 → 서버 |
| `ocr_images` | 손글씨 원본 이미지와 인식 결과 | 인식 요청 1건 | 서버 (실패 시 태블릿이 재전송) |
| `student_ids` | 연구 ID 배정 기록 | 학생 1명 | 서버 |

이름, 학번은 저장하지 않습니다. 학생은 연구 ID(`student_id`, `S001` …)로만 구분합니다.

### 설계상 주의

- **FK 없음**: 태블릿이 오프라인 동안 쌓은 기록을 나중에 재전송하므로 `lesson_events`가 `gradings`, `ocr_images`보다 먼저 들어올 수 있습니다. 그래서 표 사이에 FK를 두지 않았습니다.
- **중복 방지**: `gradings.answer_id`, `lesson_events.event_id`, `ocr_images.ocr_id`에 UNIQUE 인덱스가 있고, INSERT도 존재 여부를 확인한 뒤 넣습니다. 재전송이 반복돼도 1행만 남습니다.
- **기존 DB 자동 변환**: 12/7 이전 DB는 표 이름이 `rv2_gradings`(칸 `attempt_count`), `lesson_events.client_ts`가 text였습니다. 서버가 처음 연결할 때 데이터를 유지한 채 현재 구조로 바꿉니다. 기존 서버 DB를 `pg_dump`로 옮기는 경우에도 그대로 동작합니다.

### 연구 ID

- '시작하기'를 누르면 서버가 `student_ids.seq`로 번호를 매깁니다. 동시에 시작해도 겹치지 않습니다.
- 시작할 때 서버에 연결되지 않으면 태블릿 임시 번호(`T-…`)로 진행하고, 연결되면 서버 번호를 받아 `student_ids`(temp_id → student_id)에 남깁니다. 이 학생의 기록은 `student_id`가 임시 번호로 저장되어 있습니다(8.5).

### 문항별 기록 흐름

```
problem_start (attempt 1)                  → lesson_events
  필기 후 '제출'                            → lesson_events: canvas_process (필기 과정, 길면 여러 건)
                                             + ocr_images 1행 (인식에 실패해도 이미지는 저장)
  (인식 실패 시)                            → lesson_events: ocr_failed, 이어서 ocr_retry 또는 ocr_rewrite
  인식된 줄 확인, 수정 후 제출                → lesson_events: lines_edited (ocr_id, 인식 원문, 제출본)
  채점                                      → gradings 1행 (answer_id)
  결과 화면                                 → lesson_events: grade_shown
  '고쳐 쓰기' → problem_start (attempt 2)
  다시 쓰고 제출                             → ocr_images, lines_edited
  백그라운드 채점 (학생에게 미표시)           → gradings, lesson_events: grade_done
problem_done                               → lesson_events
```

- 1차에 맞으면 2차 없이 `problem_done`입니다. 10문항이 끝나면 `lesson_done`입니다.
- 1차 채점이 30초를 넘기면 학생이 '다시 시도' 또는 '다음 문제로'를 고릅니다. 앞선 요청도 서버에서 끝까지 처리되므로 한 시도에 `gradings`가 2행 생길 수 있습니다. 학생이 실제로 본 결과는 `grade_shown`, 백그라운드 채점 결과는 `grade_done`의 `answer_id`로 구분합니다.

### 조인 키

| 키 | 대상 표 |
|---|---|
| `student_id` + `problem_id` + `attempt` | 세 표 공통 |
| `answer_id` | `gradings` ↔ `lesson_events` (grade_shown, grade_done, grade_record, problem_done) |
| `ocr_id` | `ocr_images` ↔ `lesson_events`의 lines_edited `payload.ocr_id` |


## 2. 표별 주요 칸

### 2.1 `gradings`

| 칸 | 형식 | 값 |
|---|---|---|
| `answer_id` | text | 채점 1건의 고유 ID (UNIQUE) |
| `student_id`, `problem_id`, `attempt` | text, text, integer | attempt 1 = 1차, 2 = 2차 (API 필드명은 `attempt_count`) |
| `answer_text` | text | 채점에 들어간 풀이 |
| `lines` | jsonb | 줄별 판정 배열 (`no`, `student_text`, `judgment`, `code` 등) |
| `main_error_code` | text | 주 오류 코드, 없으면 NULL |
| `outcome` | text | graded / review / incomplete / not_attempted / unreadable / error |
| `error` | text | 채점 실패 시 오류 메시지 |
| `model`, `prompt_version`, `git_commit` | text | 채점에 쓴 모델, 프롬프트, 서버 버전 |
| `usage`, `cost_usd` | jsonb, numeric | 토큰 사용량과 비용 |
| `raw_responses` | jsonb | 모델 응답 원문. 태블릿이 재전송한 결과에는 비어 있음 |

### 2.2 `lesson_events`

| 칸 | 형식 | 값 |
|---|---|---|
| `event` | text | 이벤트 종류 (3장) |
| `student_id`, `problem_id`, `attempt` | text, text, integer | |
| `answer_id` | text | 채점 관련 이벤트일 때 |
| `client_ts` | timestamptz | 태블릿 시각. 순서는 이 값으로 봅니다 (`created_at`은 서버 수신 시각이라 재전송분은 늦음). 원문은 `payload.ts` |
| `event_id` | text | 이벤트 고유 ID (UNIQUE) |
| `payload` | jsonb | 태블릿이 보낸 본문 전체 |

### 2.3 `ocr_images`

| 칸 | 형식 | 값 |
|---|---|---|
| `ocr_id` | text | 인식 1건의 고유 ID (UNIQUE) |
| `student_id`, `problem_id`, `attempt` | | |
| `image`, `mime_type`, `image_bytes`, `image_sha256` | bytea, text, integer, text | 원본 이미지, 형식, 크기, 해시 |
| `gemini_steps` | jsonb | 줄별 인식 결과 |
| `error` | text | 인식 실패 시 오류 메시지 |


## 3. `lesson_events` 이벤트

| 이벤트 | 시점 |
|---|---|
| `lesson_start` | '시작하기' |
| `id_assigned` | 임시 번호 학생이 서버 번호를 받음 |
| `problem_start` | 문항 시작(1차), '고쳐 쓰기'(2차) |
| `page_turn` | 필기판 위아래 이동 |
| `canvas_process` | 필기판 '제출' (획 좌표와 시각) |
| `ocr_failed`, `ocr_retry`, `ocr_rewrite` | 인식 실패, 다시 인식, 다시 쓰기 |
| `lines_edited` | 인식된 줄 제출 |
| `grade_shown` | 1차 결과 화면 표시. 학생에게 보여 준 질문 문장은 `payload.question` |
| `grade_done` | 백그라운드 채점 완료 |
| `grade_failed` | 백그라운드 채점 실패 (`payload.final = true`면 재시도 중단) |
| `grade_timeout`, `grade_skipped` | 1차 채점 30초 초과, 그 뒤 '다음 문제로' |
| `grade_record` | 서버가 채점 결과 저장에 실패해 태블릿이 결과 전체를 재전송. 서버가 `gradings`에도 저장 |
| `hint_used` | '힌트 한 번 더'. 보여 준 질문, 힌트 문장은 `payload.question`, `payload.hint` |
| `problem_done`, `lesson_done` | 문항 종료, 10문항 완료 |
| `reset` | 교사 초기화 |

모든 payload에 `student_id`, `problem_id`, `attempt`, `event`, `answer_id`, `ts`, `client`, `event_id`가 있습니다.


## 4. 용량

이미지는 `ocr_images.image`(bytea)에 그대로 들어가므로 DB 덤프만으로 함께 옮겨집니다. 학생 1명(10문항, 2회씩) 기준 `ocr_images` 약 2.5MB, `lesson_events` 약 1MB(대부분 `canvas_process`)입니다.

별도 저장소(S3 등)로 옮길 경우 `image`를 비우고 경로 칸을 추가하면 됩니다. `ocr_id`, `image_sha256`, `image_bytes`는 그대로 두어 주세요.


## 5. 백업, 복원

```
pg_dump "$DATABASE_URL" -Fc -f hongsu_20261221.dump
pg_restore -d "$NEW_DATABASE_URL" --no-owner hongsu_20261221.dump
```


## 6. 수업 전 테스트 기록 삭제

```sql
TRUNCATE gradings, lesson_events, ocr_images, student_ids RESTART IDENTITY;
```

`RESTART IDENTITY`가 있어야 연구 ID가 S001부터 다시 시작합니다. 되돌릴 수 없으므로 실행 전에 백업 부탁드립니다.


## 7. 확인 쿼리

수업 중 또는 수업 직후 적재 상태 확인용입니다.

### 7.1 표별 행 수와 마지막 기록 시각

```sql
SELECT 'gradings' AS tbl, count(*) AS n, max(created_at) AS last_at FROM gradings
UNION ALL SELECT 'lesson_events', count(*), max(created_at) FROM lesson_events
UNION ALL SELECT 'ocr_images', count(*), max(created_at) FROM ocr_images
UNION ALL SELECT 'student_ids', count(*), max(created_at) FROM student_ids;
```

수업 중 `last_at`이 몇 분째 그대로면 `/health?deep=1`을 확인해 주세요.

### 7.2 오늘 학생별 진행

```sql
SELECT student_id,
       count(DISTINCT problem_id) FILTER (WHERE event = 'problem_done') AS problems_done,
       bool_or(event = 'lesson_done') AS lesson_done,
       max(client_ts) AS last_ts
FROM lesson_events
WHERE created_at >= current_date
GROUP BY student_id
ORDER BY student_id;
```


## 8. 누락 점검 쿼리

### 8.1 채점 누락

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.client_ts
FROM lesson_events e
WHERE e.event = 'lines_edited'
  AND NOT EXISTS (
    SELECT 1 FROM gradings g
    WHERE g.student_id = e.student_id AND g.problem_id = e.problem_id AND g.attempt = e.attempt)
ORDER BY e.client_ts;
```

수업 직후에는 백그라운드 채점이 진행 중일 수 있습니다. 모든 태블릿의 '서버로 보낼 기록'이 0건이 된 뒤에도 남는 행이 실제 누락입니다. 풀이는 `lines_edited`의 `payload.submitted`에 있으므로 재채점할 수 있습니다.

### 8.2 이미지 누락

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.payload->>'ocr_id' AS ocr_id
FROM lesson_events e
WHERE e.event = 'lines_edited'
  AND NOT EXISTS (SELECT 1 FROM ocr_images o WHERE o.ocr_id = e.payload->>'ocr_id');
```

### 8.3 채점 오류와 최종 실패

```sql
SELECT created_at, student_id, problem_id, attempt, outcome, error
FROM gradings WHERE outcome = 'error'
UNION ALL
SELECT created_at, student_id, problem_id, attempt, 'grade_failed', payload->>'error'
FROM lesson_events WHERE event = 'grade_failed' AND (payload->>'final')::boolean
ORDER BY created_at;
```

### 8.4 비용

```sql
SELECT (SELECT sum(cost_usd) FROM gradings) AS grading_usd,
       (SELECT sum(cost_usd) FROM ocr_images) AS ocr_usd,
       (SELECT round(sum(image_bytes) / 1024.0 / 1024.0, 1) FROM ocr_images) AS image_mb;
```

### 8.5 임시 번호 학생

```sql
SELECT temp_id, student_id, created_at FROM student_ids WHERE temp_id IS NOT NULL AND offline ORDER BY seq;
```

해당 학생의 기록은 `student_id`가 `T-…`로 저장되어 있으므로 이 표로 연구 ID를 매핑합니다.

위 쿼리는 모두 PostgreSQL 16에서 실행 확인했습니다.
