# 홍수 현장 앱 DB 스키마 (회사 인계용)

2026-12-07 기준 (9~11절 실행, 확인, 내보내기 쿼리 추가), 대상: 역함수 오답 진단 현장 적용(염광고, 2026-12-21 주), SQL 전체본: `sql/schema_hongsu_field.sql`

이 문서에 없는 표, 칸, 사건은 앱이 만들지 않는다. 바꿀 일이 생기면 이 문서와 SQL을 같이 고치고 날짜를 올린다.

## 1. 한눈에 보기

| 표 | 무엇을 담나 | 한 행 | 누가 쓰나 | 앱이 지금 씀 |
|---|---|---|---|---|
| `rv2_gradings` | AI 채점 결과 | 채점 요청 1번 | 서버 | 예 |
| `lesson_events` | 학생 화면에서 일어난 일(문항 시작, 줄 수정, 결과 봄, 힌트 누름 등) | 사건 1개 | 태블릿 → 서버 | 예 |
| `ocr_images` | 손글씨 원본 이미지와 글자 인식 결과 | 인식 요청 1번 | 서버(태블릿이 재전송) | 예 |
| `student_ids` | 연구 ID 자동 배정 기록(S001 …)과 임시 번호 짝 | 학생(수업) 1명 | 서버 | 예 (12/7) |
| `research_students` | 연구 ID 목록, 학급 정보, 테스트 ID 표시 | 연구 ID 1개 | 연구팀 | 아니오 |
| `human_labels` | 사람이 붙인 라벨(모델 결과와 따로) | 라벨 1건 | 연구팀 | 아니오 |
| `problem_order` | 화면 번호 ↔ problem_id | 문항 1개 | 연구팀(미리 채워 둠) | 아니오 |

개인정보: 이름, 학번은 어느 표에도 넣지 않는다. 학생은 연구 ID(`student_id`)로만 구분한다.

연구 ID(12/7): 학생이 입력하지 않는다. 시작 화면의 '시작하기'를 누르면 서버가 다음 번호를 매긴다(`S001`, `S002` …, 모든 수업을 통틀어 겹치지 않음). 학생과 ID를 맞출 필요가 없어 화면에 보이지 않는다. 새로고침해도 태블릿이 기억한 번호로 이어 하고, 교사 초기화 뒤 다시 시작하면 새 번호를 받는다. 시작할 때 서버에 닿지 않으면 태블릿 임시 번호(`T-…`)로 수업을 이어 가고, 연결되면 서버 번호를 받아 `student_ids`(temp_id → student_id)와 `id_assigned` 사건으로 짝을 남긴다. 이 경우 그 학생의 기록은 `student_id` = 임시 번호로 남으므로 분석할 때 `student_ids`로 바꿔 읽는다.

### 학생 한 명이 한 문항을 푸는 동안 쌓이는 것

```
problem_start (attempt 1)                      → lesson_events
  풀이를 쓰고 '다 썼어요'                        → lesson_events: canvas_process (필기 과정, 길면 여러 건)
                                                 + ocr_images 1행 (ocr_id): 글씨 인식이 실패해도 이미지는 남는다
  (인식 실패 화면)                              → lesson_events: ocr_failed / 이어서 ocr_retry(다시 시도) 또는 ocr_rewrite(다시 쓰기)
                                                   ocr_retry는 같은 그림을 다시 읽으므로 ocr_images가 새 ocr_id로 1행 더 생긴다
  인식된 줄을 확인, 수정하고 제출                 → lesson_events: lines_edited (ocr_id, 인식 원문, 제출본)
  채점                                          → rv2_gradings 1행 (answer_id)
  결과 화면                                     → lesson_events: grade_shown (answer_id, 질문을 보여 줬는지)
  (힌트 한 번 더)                               → lesson_events: hint_used
  '고쳐 쓰기' → problem_start (attempt 2, retry_reason)
  다시 쓰고 제출                                 → ocr_images, lines_edited
  뒤에서 채점(학생은 결과를 보지 않음)            → rv2_gradings, lesson_events: grade_done
problem_done                                   → lesson_events
```
1차에 맞으면 2차 없이 problem_done으로 넘어간다. 10문항이 끝나면 lesson_done. 끝 화면의 '문제, 풀이 보기'는 기록하지 않는다(12/7: 열람은 분석 대상이 아님).
1차 채점이 30초를 넘기면(`grade_timeout`) 학생은 '다시 시도' 또는 '다음 문제로'를 고른다. 어느 쪽이든 늦게 끝난 앞 요청도 서버에 저장되므로 `rv2_gradings`가 같은 시도에 2행 생길 수 있다. '다시 시도'면 학생이 실제로 본 결과는 `grade_shown`의 `answer_id`로 고르고, '다음 문제로'(`grade_skipped`)면 그 풀이를 뒤에서 다시 채점해 `grade_done`(attempt 1, `skipped: true`)의 `answer_id`로 고른다(2차 없음).
1차 채점이 서버 오류나 연결 끊김으로 실패하면 학생 화면에는 '채점 결과를 받지 못했어요'와 '다시 시도'만 나오고, 실패 자체는 `lesson_events`에 남지 않는다(12/7 확인). 학생 풀이는 `lines_edited`에 이미 있고, '다시 시도'가 성공하면 평소처럼 저장된다.

### 표를 잇는 키

| 키 | 잇는 곳 |
|---|---|
| `student_id` + `problem_id` + `attempt` | 세 표 모두 (`rv2_gradings`에서는 `attempt_count`) |
| `answer_id` | `rv2_gradings` ↔ `lesson_events`(grade_shown, grade_done, grade_record, problem_done, solution_viewed) ↔ `human_labels` |
| `ocr_id` | `ocr_images` ↔ `lesson_events`의 lines_edited `payload.ocr_id` |
| `problem_id` | 모든 표 ↔ `problem_order` (화면 번호) |

## 2. 표별 칸

칸마다의 한 줄 설명은 `sql/schema_hongsu_field.sql`의 주석에 모두 있다. 여기서는 분석에 주로 쓰는 칸만 적는다.

### 2.1 `rv2_gradings` (AI 채점 결과)

| 칸 | 형식 | 값 |
|---|---|---|
| `answer_id` | text | 채점 1건의 고유 ID |
| `student_id`, `problem_id`, `attempt_count` | text, text, integer | attempt_count 1 = 1차, 2 = 2차 |
| `answer_text` | text | 채점에 들어간 풀이(학생이 확인, 수정한 줄) |
| `lines` | jsonb | 줄별 판정 배열. 원소: `no`(학생 답안 줄 번호), `student_text`, `matched_criterion`(기준 번호), `judgment`(ok / wrong / depends 등), `violated_criterion`, `code`(R1~R11), `quote`, `reason`, `depends_on` |
| `main_error_code` | text | 주 오류 코드, 없으면 NULL |
| `justification_level` | text | J0 / J1 / J2 |
| `math_result_correct` | boolean | 결론이 맞았는가 |
| `review_needed`, `review_reason` | boolean, text | 모델의 '사람 확인 필요' 표시와 이유 |
| `response_complete` | boolean | 끝까지 썼는가 |
| `outcome` | text | graded / review / incomplete / not_attempted / unreadable / error |
| `code_candidates` | jsonb | 복수 코드 후보 |
| `justification_reason` | text | J 판정 근거 한 문장 |
| `prompt_version`, `codebook_version`, `model`, `git_commit` | text | 어떤 프롬프트, 코드북, 모델, 서버로 채점했는가 |
| `cost_usd` | numeric | 비용 |
| `raw_responses` | jsonb | 모델 응답 원문(감사용). 태블릿이 재전송한 결과에는 비어 있음 |

### 2.2 `lesson_events` (학생 화면 기록)

| 칸 | 형식 | 값 |
|---|---|---|
| `event` | text | 사건 종류(3절의 20종) |
| `student_id`, `problem_id`, `attempt` | text, text, integer | |
| `answer_id` | text | 채점 관련 사건일 때 |
| `client_ts` | text | 태블릿 시각. 사건 순서는 이 값으로 본다(`created_at`은 서버가 받은 시각이라 와이파이가 끊겼다 붙으면 늦을 수 있음) |
| `result_status` | text | grade_shown, grade_done의 결과 상태 |
| `retry_reason` | text | 2차 problem_start의 이유 |
| `event_id` | text | 사건 고유 번호. 같은 값은 한 번만 저장(UNIQUE) |
| `payload` | jsonb | 태블릿이 보낸 본문 전체. 사건별 항목은 3절 |

### 2.3 `ocr_images` (손글씨 이미지)

| 칸 | 형식 | 값 |
|---|---|---|
| `ocr_id` | text | 인식 1건의 고유 ID(UNIQUE) |
| `student_id`, `problem_id`, `attempt` | | |
| `image`, `mime_type`, `image_bytes`, `image_sha256` | bytea, text, integer, text | 원본 이미지와 크기, 지문(4절) |
| `gemini_steps` | jsonb | 줄별 인식 결과(학생에게 보여 준 줄) |
| `mathpix_raw` | text | 보조 인식 결과 원문 |

## 3. `lesson_events` 사건 20종과 payload

payload에는 모든 사건에 공통 항목이 있다: `student_id`, `problem_id`, `attempt`, `event`, `answer_id`, `ts`(= client_ts), `client`, `event_id`. 아래는 공통 항목 외에 더 붙는 항목이다.

| 사건 | 언제 | payload에 더 붙는 항목 |
|---|---|---|
| `lesson_start` | '시작하기'를 누름 | `id_source`: server(서버가 번호를 매김) / temp(서버에 닿지 않아 임시 번호로 시작), `temp_id` (12/7) |
| `id_assigned` | 임시 번호로 시작한 학생이 나중에 서버 번호를 받음 (12/7) | `temp_id`, `assigned_id`(S…). 이 사건의 `student_id`는 임시 번호 |
| `problem_start` | 문항을 열 때(1차), '고쳐 쓰기'를 누를 때(2차) | 2차만 `retry_reason`: retry(틀린 줄) / incomplete(미완) / abstain(기권) |
| `page_turn` | 필기판에서 위로, 아래로 | `dir`: up / down |
| `canvas_process` | 필기판에서 '제출'을 누름(제출마다) (12/7) | 필기 과정: `canvas_id`, `part`/`parts`(길면 여러 건으로 나뉨, `canvas_id`가 같은 건을 `part` 순으로 이으면 전체), `strokes`/`erases`/`undos`/`clears`(횟수), `started_at`(0초 = 첫 획에 펜을 댄 순간의 실제 시각, 12/7 추가: `problem_start`와의 차이가 첫 획 전 생각한 시간), `duration_ms`(첫 획부터 마지막 동작까지), `log`([{`t`(ms, 펜을 뗀, 동작한 시각), `t0`(stroke, erase만, 펜을 댄 시각, 12/7 추가), `action`: stroke / erase / undo / clear, `tool`, `w`, `pts`[x,y,x,y…] 또는 `removed`(지운 획 좌표)}]). 획 사이 쉰 시간 = 다음 획 `t0` − 앞 획 `t`, 마지막 동작 뒤 제출까지 = 이 사건의 `ts` − (`started_at` + `duration_ms`). 캔버스는 1600×6400 단위. 좌표는 캔버스 단위 정수, 점은 하나 걸러 저장. 한 항목이 너무 크면 좌표를 줄이고 `thinned: true` |
| `ocr_failed` | 글씨 인식이 줄을 못 돌려줘 '글씨를 읽지 못했어요'를 보여 줌 (12/7) | `ocr_id`(그 이미지), `reason`: no_lines(읽은 줄 없음) / error(인식 오류) / no_response(서버 응답 없음) |
| `ocr_retry` | 인식 실패 화면에서 '다시 시도'(같은 그림을 다시 읽음) (12/7) | `ocr_id`(실패했던 이미지) |
| `ocr_rewrite` | 인식 화면에서 '다시 쓰기'(필기판으로 돌아감) (12/7) | `ocr_id`, `after`: failed(실패 화면에서) / read(읽은 줄을 보고) / loading(읽는 중에) |
| `lines_edited` | 인식된 줄을 확인하고 제출(고쳤든 안 고쳤든 제출마다 1번) | `ocr_id`, `ocr_original`(인식 원문 줄 배열), `submitted`(제출한 줄 배열), `added`, `deleted`, `edited`(줄 수) |
| `grade_shown` | 1차 결과 화면을 보여 줌 | `result_status`: pass / retry / incomplete / abstain / rewrite, `review_needed`, `codes`(틀린 줄의 코드 배열), `line_mapping`([{`student_line`, `matched_criterion`, `code`}]: 학생 줄 번호와 기준 번호의 대응), `unjudged`(incomplete / abstain / null), `question_shown`(질문 문장을 보여 줬는가), `hint_offered`('힌트 한 번 더' 버튼이 있었는가): 뒤의 둘은 12/7 추가. 질문을 띄우는 코드 표가 바뀌어도 그때 화면을 알 수 있다 |
| `grade_done` | 뒤에서 하는 채점이 끝남(학생은 보지 않음): 2차 풀이, 또는 시간 초과로 넘긴 1차 풀이(`skipped: true`) | grade_shown의 `result_status`~`unjudged` + `no_second_attempt`, `skipped`, `retries`(실패 뒤 다시 보낸 횟수) |
| `grade_failed` | 뒤에서 하는 채점이 실패(1차 화면의 채점 실패는 남지 않음, 1절 참고) | `final`, `still_retrying`, `http_status`, `error`, `steps`(final일 때 학생 줄), `no_second_attempt`, `skipped`. 서버 오류, 연결 끊김은 3번 실패하면 `final: false, still_retrying: true`로 1번 남기고 성공할 때까지 계속 보낸다(성공하면 `grade_done`). 다시 보내도 소용없는 오류(문항 없음, 형식 오류)만 `final: true`로 남기고 그만둔다 |
| `grade_timeout` | 1차 채점이 제한 시간을 넘김 | `waited_ms` |
| `grade_skipped` | 시간 초과 뒤 '다음 문제로'(그 풀이는 뒤에서 채점, 2차 없음) | `reason`: timeout, `no_second_attempt`: true |
| `grade_record` | 서버가 채점 결과를 DB에 못 넣었다고 답했을 때 태블릿이 결과 전체를 다시 보냄. 서버는 `rv2_gradings`에도 넣는다 | `grade`(채점 결과 전체) |
| `hint_used` | '힌트 한 번 더'를 누름. 버튼은 1차 결과에서 문항의 질문 코드 표에 든 코드가 나왔을 때만 뜬다(`grade_shown.hint_offered`) | `code`(첫 오류 줄의 코드. 학생 화면에는 코드가 나오지 않음) |
| `problem_done` | 문항을 마치고 다음으로 | `hint_used`(true/false), 시간 초과로 넘어갔으면 `no_second_attempt`, `reason`: grading_timeout |
| `lesson_done` | 10문항을 모두 제출 | `timed_out`, `pending_jobs`(아직 채점 중인 수) |
| `solution_viewed` | 결과 화면의 해설 보기(현장 설정에서는 꺼져 있어 남지 않음) | 없음 |
| `reset` | 교사가 태블릿을 초기화 | 없음 |

## 4. 이미지 저장 (회사가 정함)

지금은 `ocr_images.image`(bytea)에 이미지 파일 내용을 그대로 넣는다. 한 장 수십~수백 KB, 학생 1명 × 10문항 × 최대 2회(인식 '다시 시도'는 1장 더).

용량 참고(12/7 실서버 시험, 학생 1명이 10문항을 1, 2차까지 푼 경우): `ocr_images` 약 2.5MB, `lesson_events` 약 1MB(이 중 `canvas_process`가 대부분, 0.97MB). 시험 글씨는 실제 필기보다 획이 많아 실제는 이보다 작을 것으로 본다.

| 방식 | 내용 |
|---|---|
| 가. DB 안 (지금) | 추가 설정 없음. DB 덤프 하나로 이미지까지 함께 옮겨진다 |
| 나. 별도 파일 저장소 | 이미지는 파일 저장소(S3 등)에 두고 `image`는 비우되, 저장 위치를 담을 칸 하나(예: `image_uri text`)를 이 문서와 SQL에 함께 더한다. `image_sha256`으로 파일이 맞는지 확인한다 |

어느 쪽이든 `ocr_id`, `image_sha256`, `image_bytes`는 그대로 둔다.

## 5. 앱이 아직 쓰지 않는 표 (미리 정해 둠)

나중에 칸을 더하지 않도록 연구 분석에 필요한 것을 미리 표로 정했다. 앱 코드는 이 표를 읽거나 쓰지 않는다.

- `research_students`: 연구 ID, 학교, 학년, 반, 수업 회차, `is_test`(테스트, 시연 ID면 true). 이름은 넣지 않는다. 회사 DB는 수업 직전에 비우고 시작하므로 그 전의 테스트 기록은 남지 않는다. 비운 뒤에 시험한 ID가 있으면 `is_test = true`로 표시해 분석에서 뺀다.
- `human_labels`: 사람이 붙인 라벨(12/6 교수님: 검수 때 붙이는 코드는 모델 출력과 다른 칸에). 답안마다 주 코드, 첫 오류(기준표 번호), J, 모델과 같은지. 모델이 틀렸다고 본 줄마다 사람 코드와 '목록 밖 오류' 표시(`line_labels`의 `out_of_list`): 목록 밖 오류가 어느 문항에서 얼마나 나오는지 세기 위함. 채점 1건에 여러 사람, 여러 차례 라벨을 둘 수 있다(`answer_id`, `labeler`, `label_round`가 겹치지 않게).
- `problem_order`: 화면 번호 1~10과 problem_id. 이번 수업의 10문항이 SQL에 들어 있다(INV-R-08은 이번 수업에서 뺌).

## 6. 기록이 빠지지 않게 하는 장치 (회사 서버에서도 유지해야 할 것)

| 무엇 | 어떻게 |
|---|---|
| 학생 화면 기록 | 태블릿이 먼저 자기 안에 저장하고, 서버가 '저장됨'(`saved: true`)이라고 답할 때까지 다시 보낸다. 같은 `event_id`는 한 번만 저장된다 |
| 채점 결과 | 서버가 DB에 못 넣으면 태블릿이 결과 전체를 `grade_record`로 다시 보낸다. 서버는 같은 `answer_id`를 두 번 넣지 않는다 |
| 손글씨 이미지 | 서버가 저장하지 못하면 태블릿이 보관해 두었다가 `/ocr_image`로 다시 보낸다. 같은 `ocr_id`는 한 번만 저장된다 |
| DB 장애 | 서버는 DB에 못 쓴 행을 메모리에 잠시 두었다가 다시 넣고, 행 전체를 로그에도 남긴다 |

따라서 회사 서버는 위 응답 형식(`saved`, `results[{event_id, saved}]`)을 바꾸지 않아야 한다.

## 7. 회사 서버로 옮길 때

1. 회사 PostgreSQL을 만들고 서버의 환경변수 `DATABASE_URL`에 넣는다. 표 A 4개는 서버가 처음 저장할 때 스스로 만든다(이 SQL을 먼저 실행해도 된다). 표 B 3개는 이 SQL로 만든다.
2. 기존 데이터를 옮길 때는 `pg_dump`로 지금 DB를 덤프해 회사 DB에 넣는다.
3. 태블릿 주소를 바꾸기 전에, 각 태블릿의 시작 화면에 '서버로 보낼 기록 0건'인지 확인한다(남은 기록이 있으면 예전 서버로 먼저 보내지도록 와이파이를 켜 둔다).
4. 백업: 회사 DB의 자동 백업 여부를 확인한다. 없다면 수업 날마다 `pg_dump`를 받는다.
5. 수업 직전에 표 A 4개를 비운다(테스트 기록 제거). `student_ids`는 `TRUNCATE student_ids RESTART IDENTITY`로 비워야 번호가 S001부터 다시 시작한다. 그 뒤 리허설로 쓴 ID는 `research_students.is_test`로 표시한다.

## 8. 수업 뒤 검수

`검수엑셀_내보내기.bat`(= `experiments/export_review.py`)이 DB를 읽기만 해서 `field_data/검수_날짜.xlsx`를 만든다. 시트: 답안(채점 1건 = 1행, [모델] 열과 빈 [사람] 열), 틀린줄(모델이 틀렸다고 본 줄, 모델 코드가 빈 줄은 '목록 밖 후보'), 채점없음(제출했지만 채점 행이 없는 시도), 이미지(저장된 손글씨 원본 전부와 지문 확인), 안내. 손글씨 원본은 엑셀 옆 `검수_날짜_이미지/` 폴더에 파일로 저장되고, 답안, 채점없음 시트의 '원본 이미지' 칸을 누르면 그 시도에서 제출한 사진이 열린다(lines_edited의 ocr_id로 찾음). [사람] 열은 `human_labels` 표와 같은 항목이다. 학생 풀이가 들어 있으므로 저장소에 올리지 않는다.

## 9. SQL 실행 방법

아래 명령의 `$DATABASE_URL`은 DB 접속 주소다(`postgresql://사용자:비밀번호@호스트:포트/DB이름`). 주소에 비밀번호가 들어 있으므로 문서나 메신저에 붙여 넣지 않는다.

| 할 일 | 명령 |
|---|---|
| 표 7개 만들기 | `psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f sql/schema_hongsu_field.sql` |
| 쿼리 하나 실행 | `psql "$DATABASE_URL" -c "SELECT count(*) FROM lesson_events"` |
| 결과를 CSV로 저장 | `psql "$DATABASE_URL" -c "\copy (쿼리) TO '파일.csv' WITH (FORMAT csv, HEADER)"` |
| 백업 받기 | `pg_dump "$DATABASE_URL" -Fc -f hongsu_20261221.dump` |
| 백업을 새 DB에 넣기 | `pg_restore -d "$새_DATABASE_URL" --no-owner hongsu_20261221.dump` |

- SQL 파일은 여러 번 실행해도 된다. 표는 `IF NOT EXISTS`, 문항 순서는 `ON CONFLICT DO NOTHING`이라 이미 있는 것은 건드리지 않는다.
- psql 없이 Railway에서 볼 때는 DB 서비스의 Data 탭 쿼리 칸에 SELECT 문을 넣는다. 큰 표는 끝에 `LIMIT 100`을 붙인다.
- CSV는 UTF-8이다. 엑셀에서 한글이 깨지면 더블클릭하지 말고 '데이터 → 텍스트/CSV에서'로 열고 파일 원본을 UTF-8로 고른다.
- 손글씨 이미지는 SQL로 꺼내지 않고 `experiments/export_review.py`로 꺼낸다(파일로 저장하고 지문을 확인함).

### 수업 직전에 비우기

```sql
TRUNCATE rv2_gradings, lesson_events, ocr_images, student_ids RESTART IDENTITY;
```

`RESTART IDENTITY`가 있어야 연구 ID가 S001부터 다시 매겨진다. 연구용 표 3개(`research_students`, `human_labels`, `problem_order`)는 비우지 않는다. 되돌릴 수 없으므로 실행 전에 백업을 받는다.

## 10. 확인 쿼리

수업 중이나 수업 직후에 기록이 제대로 들어오는지 보는 쿼리다. 모두 읽기만 한다.

### 10.1 표별 행 수와 마지막 기록 시각

```sql
SELECT 'rv2_gradings' AS 표, count(*) AS 행수, max(created_at) AS 마지막 FROM rv2_gradings
UNION ALL SELECT 'lesson_events', count(*), max(created_at) FROM lesson_events
UNION ALL SELECT 'ocr_images', count(*), max(created_at) FROM ocr_images
UNION ALL SELECT 'student_ids', count(*), max(created_at) FROM student_ids;
```

수업 중에 `마지막`이 몇 분째 그대로면 서버나 DB 연결을 본다(`/health?deep=1`).

### 10.2 오늘 학생별 진행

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

### 10.3 제출했는데 채점 행이 없는 시도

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

수업 직후에는 뒤에서 하는 채점이 아직 끝나지 않았을 수 있다. 태블릿마다 '서버로 보낼 기록 0건'을 확인한 뒤에도 남는 행이 진짜 빠진 채점이다. 학생 풀이는 `lines_edited`의 `payload.submitted`에 있으므로 다시 채점할 수 있다.

### 10.4 원본 이미지가 없는 제출

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.payload->>'ocr_id' AS ocr_id
FROM lesson_events e
WHERE e.event = 'lines_edited'
  AND NOT EXISTS (SELECT 1 FROM ocr_images o WHERE o.ocr_id = e.payload->>'ocr_id');
```

### 10.5 채점 오류와 최종 실패

```sql
SELECT created_at, student_id, problem_id, attempt_count AS attempt, outcome, error
FROM rv2_gradings WHERE outcome = 'error'
UNION ALL
SELECT created_at, student_id, problem_id, attempt, 'grade_failed', payload->>'error'
FROM lesson_events WHERE event = 'grade_failed' AND (payload->>'final')::boolean
ORDER BY created_at;
```

### 10.6 임시 번호로 시작한 학생

```sql
SELECT temp_id, student_id, created_at FROM student_ids WHERE temp_id IS NOT NULL ORDER BY seq;
```

이 학생들의 기록은 `student_id`가 임시 번호(`T-…`)로 남아 있다. 11절 쿼리는 이 표로 연구 ID로 바꿔 읽는다.

## 11. 내보내기 쿼리

분석용으로 꺼내는 쿼리다. CSV로 저장하려면 9절의 `\copy`로 감싼다. 테스트 ID(`research_students.is_test`)는 11.1처럼 빼고 본다.

### 11.1 학생이 본 1차 결과 (답안 1건 = 1행)

```sql
SELECT COALESCE(s.student_id, e.student_id) AS 연구id, po.display_no AS 화면번호, e.problem_id,
       e.result_status AS 학생이_본_결과, g.main_error_code, g.justification_level,
       g.math_result_correct, g.review_needed, g.review_reason, g.answer_text, e.answer_id
FROM lesson_events e
JOIN rv2_gradings g ON g.answer_id = e.answer_id
LEFT JOIN student_ids s ON s.temp_id = e.student_id
LEFT JOIN problem_order po ON po.problem_id = e.problem_id AND po.lesson_label = '2026-12 역함수'
LEFT JOIN research_students r ON r.student_id = COALESCE(s.student_id, e.student_id)
WHERE e.event = 'grade_shown' AND NOT COALESCE(r.is_test, false)
ORDER BY 1, 2;
```

### 11.2 시도별 채점 (1차, 2차, 시간 초과로 넘긴 1차 포함)

```sql
SELECT e.student_id, e.problem_id, e.attempt, e.event, e.result_status,
       g.main_error_code, g.math_result_correct, e.answer_id
FROM lesson_events e
JOIN rv2_gradings g ON g.answer_id = e.answer_id
WHERE e.event IN ('grade_shown', 'grade_done')
ORDER BY e.student_id, e.problem_id, e.attempt;
```

같은 시도에 채점 행이 여러 개일 수 있으므로(1절) `rv2_gradings`를 바로 세지 않고 이 쿼리처럼 `grade_shown`, `grade_done`의 `answer_id`로 고른다.

### 11.3 줄별 판정 펼치기 (줄 1개 = 1행)

```sql
SELECT g.answer_id, g.student_id, g.problem_id, g.attempt_count,
       (l->>'no')::int AS 줄, l->>'student_text' AS 학생_줄, l->>'judgment' AS 판정,
       l->>'code' AS 코드, l->>'matched_criterion' AS 맞춘_기준, l->>'violated_criterion' AS 어긴_기준,
       l->>'reason' AS 사유
FROM rv2_gradings g, jsonb_array_elements(g.lines) AS l
WHERE g.answer_id IN (SELECT answer_id FROM lesson_events WHERE event IN ('grade_shown', 'grade_done'))
ORDER BY g.answer_id, 줄;
```

### 11.4 문항별 주 오류 코드 분포

```sql
SELECT g.problem_id, g.attempt_count, COALESCE(g.main_error_code, '(없음)') AS 주코드, count(*) AS 답안수
FROM rv2_gradings g
WHERE g.answer_id IN (SELECT answer_id FROM lesson_events WHERE event IN ('grade_shown', 'grade_done'))
GROUP BY 1, 2, 3
ORDER BY 1, 2, 4 DESC;
```

### 11.5 문항별 재시도 화면과 힌트 사용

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

### 11.6 학생이 인식 결과를 고친 정도

```sql
SELECT student_id, problem_id, attempt,
       payload->'ocr_original' AS 인식_원문, payload->'submitted' AS 제출본,
       (payload->>'added')::int AS 추가, (payload->>'deleted')::int AS 삭제, (payload->>'edited')::int AS 수정
FROM lesson_events
WHERE event = 'lines_edited'
ORDER BY student_id, problem_id, attempt, client_ts;
```

### 11.7 비용과 이미지 용량

```sql
SELECT sum(cost_usd) AS 채점비용_usd, count(*) AS 채점수 FROM rv2_gradings;
SELECT sum(cost_usd) AS 인식비용_usd, count(*) AS 인식수,
       round(sum(image_bytes) / 1024.0 / 1024.0, 1) AS 이미지_mb
FROM ocr_images;
```

위 쿼리는 모두 로컬 PostgreSQL 16에서 이 SQL 파일로 만든 표에 예시 행을 넣어 실행해 확인했다(12/7).
