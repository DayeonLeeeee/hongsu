-- lesson_events: 학생 화면(student.html)이 보내는 수업 이벤트 (POST /lesson_events)
-- Railway Postgres(DATABASE_URL)는 첫 이벤트를 저장할 때 hongsu/db.py가 자동으로 만든다. 이 파일은 구조 참고용.
-- DATABASE_URL이 없으면(Supabase 저장) 서버는 이벤트를 DB에 넣지 않고 로그("[이벤트]" 줄)에만 남긴다.

CREATE TABLE IF NOT EXISTS lesson_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT now(),  -- 서버가 받은 시각
  student_id text,
  problem_id text,
  attempt integer,
  event text,          -- lesson_start, problem_start, lines_edited, grade_shown, grade_done, grade_failed,
                       -- hint_used, problem_done, solution_viewed, lesson_done, reset
  answer_id text,      -- /grade가 준 answer_id (rv2_gradings.answer_id와 이어짐)
  client_ts text,      -- 태블릿 시각 (ISO8601, 본문의 ts)
  client text,         -- 예: student.html@field-1
  mock text,           -- ?mock= 시험 경로이면 그 이름 (현장 기록과 구분)
  payload jsonb,       -- 프론트가 보낸 본문 전체 (hint_used, ocr_original, submitted, line_mapping 등)
  result_status text,  -- grade_shown·grade_done: pass | retry(틀린 줄) | incomplete(미완) | abstain(기권) | rewrite(백지·판독 불가)
  retry_reason text,   -- 2차 problem_start: 왜 다시 푸는지 (retry | incomplete | abstain)
  request_id text,
  git_commit text
);
CREATE INDEX IF NOT EXISTS lesson_events_student_idx ON lesson_events (student_id);
CREATE INDEX IF NOT EXISTS lesson_events_event_idx ON lesson_events (event);
CREATE INDEX IF NOT EXISTS lesson_events_created_idx ON lesson_events (created_at);

-- 예: 2차 힌트("힌트 한 번 더")를 눌러 본 학생·문항
-- SELECT student_id, problem_id, attempt, created_at FROM lesson_events
--  WHERE event = 'hint_used' AND mock IS NULL ORDER BY created_at;
