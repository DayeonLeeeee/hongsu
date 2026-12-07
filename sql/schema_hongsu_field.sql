-- 홍수 현장 앱(역함수 오답 진단) DB 스키마 — 회사 인계용 전체본
-- 2026-12-07 기준. 설명은 docs/DB_스키마.md
-- PostgreSQL 14 이상. 여러 번 실행해도 안전하다(IF NOT EXISTS).
--
-- [A] 앱이 지금 쓰는 표 4개: rv2_gradings, lesson_events, ocr_images, student_ids(12/7 연구 ID 자동 배정)
--     서버(hongsu/db.py)가 처음 저장할 때 같은 문장으로 스스로 만든다. 이 파일과 db.py는 같은 내용이다.
-- [B] 앱이 아직 쓰지 않는 표 3개: research_students, human_labels, problem_order
--     연구 분석에 필요해 미리 정해 둔 것. 앱은 이 표에 쓰지 않는다(연구팀이 채운다).

------------------------------------------------------------------------------
-- [A-1] rv2_gradings: AI 채점 결과. 채점 요청 1번 = 1행.
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS rv2_gradings (
    id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at            timestamptz NOT NULL DEFAULT now(),
    answer_id             text,      -- 채점 1건의 고유 ID (lesson_events.answer_id와 연결)
    problem_id            text,      -- 예: INV-R-03
    student_id            text,      -- 연구 ID
    attempt_count         integer,   -- 1 = 1차 풀이, 2 = 고쳐 쓴 2차 풀이
    mode                  text,      -- with_codebook (현장은 항상 이 값)
    input_status          text,      -- confirmed | not_attempted | unreadable
    answer_text           text,      -- 채점에 들어간 학생 풀이(학생이 확인·수정한 줄을 줄바꿈으로 이은 것)
    lines                 jsonb,     -- 줄별 판정 [{no, student_text, matched_criterion, judgment, violated_criterion, code, quote, reason, depends_on}]
    main_error_code       text,      -- 주 오류 코드 R1~R11, 없으면 NULL
    justification_level   text,      -- J0 | J1 | J2
    math_result_correct   boolean,   -- 결론(답)이 맞았는가
    review_needed         boolean,   -- 모델이 '사람 확인 필요'로 표시했는가
    review_reason         text,      -- 그 이유 한 문장
    response_complete     boolean,   -- 풀이를 끝까지 썼는가(미완 판정)
    missing_criteria      jsonb,     -- 빠진 기준 번호 목록
    validation_issues     jsonb,     -- 서버 검증에서 고친·걸린 항목
    error                 text,      -- 채점 실패 시 오류 문장
    prompt_version        text,      -- 예: R-v3.1-...-hongsu-rv2-1.10-x887ae0cb
    codebook_version      text,      -- 코드북 엑셀 버전
    xlsx_sha8             text,      -- 코드북 엑셀 파일 지문(앞 8자)
    allowed_codes         jsonb,     -- 이 문항에서 쓸 수 있는 코드 목록
    model                 text,      -- 채점 모델 이름
    n_calls               integer,   -- 모델 호출 횟수(재시도 포함)
    usage                 jsonb,     -- 토큰 사용량
    stop_reasons          jsonb,     -- 호출별 종료 사유
    raw_responses         jsonb,     -- 모델 응답 원문(감사용)
    request_id            text,      -- 서버 요청 ID(로그와 연결)
    outcome               text,      -- graded | review | incomplete | not_attempted | unreadable | error
    review_sources        jsonb,     -- review로 간 이유 목록 (model | validation | max_tokens)
    grader_version        text,      -- 채점 코드 버전
    tool_choice           text,      -- 모델 호출 방식
    response_models       jsonb,     -- 실제 응답한 모델 이름(호출별)
    extraction            jsonb,     -- 호출별 결과를 읽은 곳 (tool | text | none)
    first_issues          jsonb,     -- 첫 호출의 검증 사유(재시도로 해결됐어도 남김)
    reveal_answer         boolean,   -- 정답 공개 여부(현장 화면은 쓰지 않음)
    feedback              jsonb,     -- 비어 있음(예약)
    git_commit            text,      -- 서버 코드 버전
    cost_usd              numeric,   -- 이 채점의 API 비용(달러)
    code_candidates       jsonb,     -- 복수 코드 후보 [{code, line, reason}]
    justification_reason  text,      -- J 판정 근거 한 문장
    other_code_candidates jsonb      -- 문항 코드 밖 오개념 기록(기본 꺼짐, 보통 NULL)
);
CREATE INDEX IF NOT EXISTS rv2_gradings_problem_idx ON rv2_gradings (problem_id);
CREATE INDEX IF NOT EXISTS rv2_gradings_student_idx ON rv2_gradings (student_id);
CREATE INDEX IF NOT EXISTS rv2_gradings_created_idx ON rv2_gradings (created_at);

------------------------------------------------------------------------------
-- [A-2] lesson_events: 학생 화면에서 일어난 일. 사건 1개 = 1행.
--        사건별 세부 내용은 payload(태블릿이 보낸 본문 전체)에 있다. 사건 종류와 payload 항목은 문서 3절에 고정.
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS lesson_events (
    id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at     timestamptz NOT NULL DEFAULT now(),   -- 서버가 받은 시각
    student_id     text,
    problem_id     text,
    attempt        integer,     -- 1 | 2
    event          text,        -- 사건 종류 (문서 3절의 20종)
    answer_id      text,        -- 채점과 관련된 사건이면 rv2_gradings.answer_id
    client_ts      text,        -- 태블릿 시각(ISO 8601). 사건 순서는 이 값으로 본다
    client         text,        -- 화면 버전 (student.html@field-1)
    mock           text,        -- 시험용 가짜 채점 표시(현장은 NULL)
    payload        jsonb,       -- 태블릿이 보낸 본문 전체
    request_id     text,
    git_commit     text,
    result_status  text,        -- grade_shown·grade_done: pass | retry | incomplete | abstain | rewrite
    retry_reason   text,        -- 2차 problem_start: retry | incomplete | abstain
    event_id       text         -- 태블릿이 붙인 사건 고유 번호. 다시 보내도 한 번만 저장
);
CREATE INDEX IF NOT EXISTS lesson_events_student_idx ON lesson_events (student_id);
CREATE INDEX IF NOT EXISTS lesson_events_event_idx ON lesson_events (event);
CREATE INDEX IF NOT EXISTS lesson_events_created_idx ON lesson_events (created_at);
CREATE UNIQUE INDEX IF NOT EXISTS lesson_events_event_id_idx ON lesson_events (event_id) WHERE event_id IS NOT NULL;

------------------------------------------------------------------------------
-- [A-3] ocr_images: 손글씨 원본 이미지와 글자 인식 결과. 인식 요청 1번 = 1행.
--        이미지 저장 위치(이 표의 image 칸 또는 별도 파일 저장소)는 회사가 정한다. 문서 4절.
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ocr_images (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at    timestamptz NOT NULL DEFAULT now(),
    ocr_id        text,      -- 인식 1건의 고유 ID (lesson_events의 lines_edited.payload.ocr_id와 연결)
    student_id    text,
    problem_id    text,
    attempt       integer,
    mime_type     text,      -- image/png 등
    image         bytea,     -- 원본 이미지(한 장 수십~수백 KB)
    image_bytes   integer,
    image_sha256  text,      -- 이미지 지문(중복·손상 확인)
    gemini_steps  jsonb,     -- 줄별 인식 결과(학생 화면에 보여 준 줄)
    mathpix_raw   text,      -- 보조 인식 결과 원문
    cost_usd      numeric,
    error         text,
    request_id    text,
    git_commit    text
);
CREATE UNIQUE INDEX IF NOT EXISTS ocr_images_ocr_id_idx ON ocr_images (ocr_id);
CREATE INDEX IF NOT EXISTS ocr_images_student_idx ON ocr_images (student_id, problem_id, attempt);

------------------------------------------------------------------------------
-- [A-4] student_ids: 연구 ID 자동 배정(12/7). '시작하기'를 누르면 서버가 다음 번호를 매긴다(S001, S002 …).
--        seq는 DB가 하나씩 올리므로 태블릿 여러 대가 동시에 시작해도 겹치지 않는다.
--        temp_id = 태블릿이 만든 임시 번호(T-…). 같은 temp_id로 다시 물으면 같은 번호를 돌려준다.
--        인터넷이 끊겨 임시 번호로 수업한 학생은 나중에 offline = true로 번호를 받는다
--        (그 학생의 기록은 student_id = 임시 번호로 남고, 이 표의 temp_id → student_id로 잇는다).
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS student_ids (
    seq         bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at  timestamptz NOT NULL DEFAULT now(),
    student_id  text UNIQUE,                    -- 'S' + seq 세 자리(1000부터는 네 자리)
    temp_id     text UNIQUE,                    -- 태블릿 임시 번호 T-…
    offline     boolean NOT NULL DEFAULT false, -- 임시 번호로 수업한 뒤 나중에 받은 번호면 true
    client      text,
    request_id  text,
    git_commit  text
);

------------------------------------------------------------------------------
-- [B-1] research_students: 연구 ID 목록과 학급 정보. 이름 등 개인정보는 넣지 않는다.
--        is_test = true인 ID의 기록은 분석에서 뺀다(테스트 기록 표시).
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS research_students (
    student_id     text PRIMARY KEY,        -- 연구 ID (앱 시작 화면에 입력하는 값)
    school         text,                    -- 예: 염광고
    grade          integer,                 -- 학년
    class_no       text,                    -- 반
    session_label  text,                    -- 수업 회차 (예: 2026-12-21 1교시)
    is_test        boolean NOT NULL DEFAULT false,   -- 테스트·시연 ID
    note           text,
    created_at     timestamptz NOT NULL DEFAULT now()
);

------------------------------------------------------------------------------
-- [B-2] human_labels: 사람이 붙인 라벨. 모델 결과(rv2_gradings)와 따로 둔다.
--        채점 1건(answer_id)에 여러 사람·여러 차례 라벨을 둘 수 있다.
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS human_labels (
    id                   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    answer_id            text NOT NULL,     -- rv2_gradings.answer_id
    labeler              text NOT NULL,     -- 라벨 붙인 사람(이니셜 등)
    label_round          integer NOT NULL DEFAULT 1,   -- 1차 라벨, 합의 후 2차 …
    main_error_code      text,              -- R1~R11 또는 NULL(없음)
    first_error_line     integer,           -- 학생 답안의 처음 틀린 줄 번호, 없으면 NULL
    justification_level  text,              -- J0 | J1 | J2
    line_labels          jsonb,             -- 틀린 줄의 사람 라벨 [{no, code, out_of_list, note}] (out_of_list: 문항 코드 목록 밖 오류면 true)
    agrees_with_model    boolean,           -- 모델 결과에 동의하는가 (선택)
    note                 text,
    created_at           timestamptz NOT NULL DEFAULT now(),
    UNIQUE (answer_id, labeler, label_round)
);
CREATE INDEX IF NOT EXISTS human_labels_answer_idx ON human_labels (answer_id);

------------------------------------------------------------------------------
-- [B-3] problem_order: 화면 표시 번호와 problem_id의 대응 (수업안 12/5 '개발팀 준비').
--        기록에는 problem_id만 있으므로 '문항 N / 10'의 N은 이 표로 찾는다.
------------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS problem_order (
    lesson_label  text NOT NULL,     -- 예: 2026-12 역함수
    display_no    integer NOT NULL,  -- 화면 번호 1~10
    problem_id    text NOT NULL,
    PRIMARY KEY (lesson_label, display_no),
    UNIQUE (lesson_label, problem_id)
);
INSERT INTO problem_order (lesson_label, display_no, problem_id) VALUES
    ('2026-12 역함수', 1, 'INV-R-01'), ('2026-12 역함수', 2, 'INV-R-04'),
    ('2026-12 역함수', 3, 'INV-R-03'), ('2026-12 역함수', 4, 'INV-R-06'),
    ('2026-12 역함수', 5, 'INV-R-07'), ('2026-12 역함수', 6, 'INV-R-02'),
    ('2026-12 역함수', 7, 'INV-R-05'), ('2026-12 역함수', 8, 'INV-R-G1'),
    ('2026-12 역함수', 9, 'INV-R-09'), ('2026-12 역함수', 10, 'INV-R-10')
ON CONFLICT DO NOTHING;
