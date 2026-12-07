# coding: utf-8
"""Postgres 저장 (DATABASE_URL 있을 때)

테이블은 처음 쓸 때 IF NOT EXISTS로 만듦. 요청이 적어서 매번 새로 연결함
"""
import threading
from typing import Any

from hongsu.config import DATABASE_URL
from hongsu.logging_setup import log

# sql/schema_hongsu_field.sql이랑 맞출 것
# API에서는 attempt_count, DB 칸은 attempt (다른 표와 같은 이름)
RV2_COLUMNS = {
    "answer_id": "text", "problem_id": "text", "student_id": "text", "attempt": "integer",
    "mode": "text", "input_status": "text", "answer_text": "text",
    "lines": "jsonb", "main_error_code": "text", "justification_level": "text",
    "math_result_correct": "boolean", "review_needed": "boolean", "review_reason": "text",
    "response_complete": "boolean", "missing_criteria": "jsonb", "validation_issues": "jsonb", "error": "text",
    "prompt_version": "text", "codebook_version": "text", "xlsx_sha8": "text", "allowed_codes": "jsonb",
    "model": "text", "n_calls": "integer", "usage": "jsonb", "stop_reasons": "jsonb", "raw_responses": "jsonb",
    "request_id": "text", "outcome": "text", "review_sources": "jsonb", "grader_version": "text",
    "tool_choice": "text", "response_models": "jsonb", "extraction": "jsonb", "first_issues": "jsonb",
    "reveal_answer": "boolean", "feedback": "jsonb", "git_commit": "text", "cost_usd": "numeric",
    "code_candidates": "jsonb", "justification_reason": "text", "other_code_candidates": "jsonb",
}

# 12/7 이전 DB: rv2_gradings(attempt_count)를 gradings(attempt)로 이름만 바꿈. 데이터는 그대로
_MIGRATE = ["DO $$ BEGIN "
            "IF to_regclass('rv2_gradings') IS NOT NULL AND to_regclass('gradings') IS NULL THEN "
            "ALTER TABLE rv2_gradings RENAME TO gradings; "
            "ALTER TABLE gradings RENAME COLUMN attempt_count TO attempt; "
            "END IF; "
            "IF to_regclass('rv2_gradings_pkey') IS NOT NULL AND to_regclass('gradings_pkey') IS NULL THEN "
            "ALTER INDEX rv2_gradings_pkey RENAME TO gradings_pkey; END IF; "
            "IF to_regclass('rv2_gradings_id_seq') IS NOT NULL AND to_regclass('gradings_id_seq') IS NULL THEN "
            "ALTER SEQUENCE rv2_gradings_id_seq RENAME TO gradings_id_seq; END IF; "
            "END $$",
            "DROP INDEX IF EXISTS rv2_gradings_problem_idx, rv2_gradings_student_idx, rv2_gradings_created_idx"]
_DDL = ["CREATE TABLE IF NOT EXISTS gradings ("
        "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
        "created_at timestamptz NOT NULL DEFAULT now(), "
        + ", ".join(f"{c} {t}" for c, t in RV2_COLUMNS.items()) + ")"]
_DDL += [f"ALTER TABLE gradings ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in RV2_COLUMNS.items()]
_DDL += ["CREATE INDEX IF NOT EXISTS gradings_problem_idx ON gradings (problem_id)",
         "CREATE INDEX IF NOT EXISTS gradings_student_idx ON gradings (student_id)",
         "CREATE INDEX IF NOT EXISTS gradings_created_idx ON gradings (created_at)"]
# 기존 DB에 같은 answer_id가 이미 있으면 실패할 수 있어서 따로 실행 (실패해도 저장은 됨)
_DDL_UNIQUE = ["CREATE UNIQUE INDEX IF NOT EXISTS gradings_answer_id_idx ON gradings (answer_id) "
               "WHERE answer_id IS NOT NULL"]

# 자주 보는 값만 컬럼으로, 나머지는 payload
EVENT_COLUMNS = {
    "student_id": "text", "problem_id": "text", "attempt": "integer", "event": "text",
    "answer_id": "text", "client_ts": "timestamptz", "client": "text",
    "payload": "jsonb", "request_id": "text", "git_commit": "text",
    "result_status": "text",   # pass / retry / incomplete / abstain / rewrite
    "retry_reason": "text",    # 2차 problem_start에서만
    "event_id": "text",        # 중복 방지
}

_DDL_EVENTS = ["CREATE TABLE IF NOT EXISTS lesson_events ("
               "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
               "created_at timestamptz NOT NULL DEFAULT now(), "
               + ", ".join(f"{c} {t}" for c, t in EVENT_COLUMNS.items()) + ")"]
_DDL_EVENTS += [f"ALTER TABLE lesson_events ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in EVENT_COLUMNS.items()]
_DDL_EVENTS += ["CREATE INDEX IF NOT EXISTS lesson_events_student_idx ON lesson_events (student_id)",
                "CREATE INDEX IF NOT EXISTS lesson_events_event_idx ON lesson_events (event)",
                "CREATE INDEX IF NOT EXISTS lesson_events_created_idx ON lesson_events (created_at)",
                "CREATE UNIQUE INDEX IF NOT EXISTS lesson_events_event_id_idx ON lesson_events (event_id) "
                "WHERE event_id IS NOT NULL"]
# 12/7 이전 DB: 쓰지 않는 mock 칸은 값이 하나도 없을 때만 지움
_DROP_MOCK = ["DO $$ BEGIN "
              "IF EXISTS (SELECT 1 FROM information_schema.columns WHERE table_name = 'lesson_events' AND column_name = 'mock') "
              "AND NOT EXISTS (SELECT 1 FROM lesson_events WHERE mock IS NOT NULL) THEN "
              "ALTER TABLE lesson_events DROP COLUMN mock; END IF; END $$"]
# 12/7 이전 DB: client_ts가 text. 형식이 맞는 값만 옮기고 원문은 payload.ts에 그대로 있음
_MIGRATE_EVENTS = ["ALTER TABLE lesson_events ALTER COLUMN client_ts TYPE timestamptz USING "
                   "CASE WHEN client_ts ~ '^\\d{4}-\\d{2}-\\d{2}T\\d{2}:\\d{2}' THEN client_ts::timestamptz END"]

# 손글씨 원본 이미지 + 인식 결과
OCR_COLUMNS = {
    "ocr_id": "text", "student_id": "text", "problem_id": "text", "attempt": "integer",
    "mime_type": "text", "image": "bytea", "image_bytes": "integer", "image_sha256": "text",
    "gemini_steps": "jsonb", "cost_usd": "numeric", "error": "text",
    "request_id": "text", "git_commit": "text",
}

_DDL_OCR = ["CREATE TABLE IF NOT EXISTS ocr_images ("
            "id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "created_at timestamptz NOT NULL DEFAULT now(), "
            + ", ".join(f"{c} {t}" for c, t in OCR_COLUMNS.items()) + ")"]
_DDL_OCR += [f"ALTER TABLE ocr_images ADD COLUMN IF NOT EXISTS {c} {t}" for c, t in OCR_COLUMNS.items()]
_DDL_OCR += ["CREATE UNIQUE INDEX IF NOT EXISTS ocr_images_ocr_id_idx ON ocr_images (ocr_id)",
             "CREATE INDEX IF NOT EXISTS ocr_images_student_idx ON ocr_images (student_id, problem_id, attempt)"]

# 연구 ID (S001...). seq는 DB가 올려서 동시에 시작해도 안 겹침
# temp_id: 태블릿 임시 번호. 오프라인으로 한 학생을 나중에 이어 붙일 때 씀
_DDL_IDS = ["CREATE TABLE IF NOT EXISTS student_ids ("
            "seq bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, "
            "created_at timestamptz NOT NULL DEFAULT now(), "
            "student_id text UNIQUE, temp_id text UNIQUE, offline boolean NOT NULL DEFAULT false, "
            "client text, request_id text, git_commit text)"]

_ready = False
_events_ready = False
_ocr_ready = False
_ids_ready = False
_lock = threading.Lock()


def enabled() -> bool:
    return bool(DATABASE_URL)


def _connect() -> Any:
    import psycopg
    return psycopg.connect(DATABASE_URL, connect_timeout=10)


def ensure_table() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        with _connect() as conn:
            for stmt in _MIGRATE + _DDL:
                conn.execute(stmt)
        _try_ddl(_DDL_UNIQUE)
        _ready = True
        log.info("[DB] gradings 테이블 확인 완료")


def _try_ddl(stmts: list) -> None:
    """기존 데이터 때문에 실패할 수 있는 DDL. 실패해도 저장은 계속"""
    for stmt in stmts:
        try:
            with _connect() as conn:
                conn.execute(stmt)
        except Exception as e:
            log.warning(f"[DB] 건너뜀: {stmt[:60]}… ({type(e).__name__}: {e})")


def _grading_row(row: dict) -> dict:
    if "attempt_count" in row and "attempt" not in row:
        row = {**row, "attempt": row["attempt_count"]}
    return row


def _value(col: str, v: Any) -> Any:
    if v is None:
        return None
    if RV2_COLUMNS[col] == "jsonb":
        from psycopg.types.json import Jsonb
        return Jsonb(v)
    if RV2_COLUMNS[col] == "text" and not isinstance(v, str):
        return str(v)
    return v


def insert_rv2(row: dict) -> None:
    """모르는 키는 버린다. 같은 answer_id가 이미 있으면 넣지 않음"""
    ensure_table()
    row = _grading_row(row)
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO gradings ({', '.join(cols)}) "
           f"SELECT {', '.join(['%s'] * len(cols))} "
           f"WHERE NOT EXISTS (SELECT 1 FROM gradings WHERE answer_id = %s)")
    with _connect() as conn:
        conn.execute(sql, [_value(c, row[c]) for c in cols] + [row.get("answer_id")])


def insert_rv2_if_absent(row: dict) -> bool:
    """같은 answer_id 있으면 안 넣음"""
    ensure_table()
    row = _grading_row(row)
    cols = [c for c in RV2_COLUMNS if c in row]
    sql = (f"INSERT INTO gradings ({', '.join(cols)}) "
           f"SELECT {', '.join(['%s'] * len(cols))} "
           f"WHERE NOT EXISTS (SELECT 1 FROM gradings WHERE answer_id = %s)")
    with _connect() as conn:
        cur = conn.execute(sql, [_value(c, row[c]) for c in cols] + [row.get("answer_id")])
        inserted = (cur.rowcount or 0) > 0
        if not inserted and row.get("raw_responses") is not None:
            # 태블릿 쪽 행이 먼저 들어갔으면 원문만 채움
            conn.execute("UPDATE gradings SET raw_responses = %s WHERE answer_id = %s AND raw_responses IS NULL",
                         [_value("raw_responses", row["raw_responses"]), row.get("answer_id")])
        return inserted


def ensure_events_table() -> None:
    global _events_ready
    if _events_ready:
        return
    with _lock:
        if _events_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_EVENTS:
                conn.execute(stmt)
            old = conn.execute("SELECT data_type FROM information_schema.columns "
                               "WHERE table_name = 'lesson_events' AND column_name = 'client_ts'").fetchone()
        if old and old[0] == "text":
            _try_ddl(_MIGRATE_EVENTS)
        _try_ddl(_DROP_MOCK)
        _events_ready = True
        log.info("[DB] lesson_events 테이블 확인 완료")


def _parse_ts(v: Any) -> Any:
    """태블릿 시각(ISO 8601). 형식이 틀리면 NULL (원문은 payload.ts에 남음)"""
    if not isinstance(v, str) or not v:
        return None
    from datetime import datetime
    try:
        return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        return None


def insert_event(row: dict) -> None:
    """모르는 키는 버린다."""
    from psycopg.types.json import Jsonb
    ensure_events_table()
    if "client_ts" in row:
        row = {**row, "client_ts": _parse_ts(row["client_ts"])}
    cols = [c for c in EVENT_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if EVENT_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO lesson_events ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))})")
    if row.get("event_id"):   # 이미 있으면 저장된 걸로
        sql += " ON CONFLICT (event_id) WHERE event_id IS NOT NULL DO NOTHING"
    with _connect() as conn:
        conn.execute(sql, vals)


def ensure_ocr_table() -> None:
    global _ocr_ready
    if _ocr_ready:
        return
    with _lock:
        if _ocr_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_OCR:
                conn.execute(stmt)
        _ocr_ready = True
        log.info("[DB] ocr_images 테이블 확인 완료")


def insert_ocr(row: dict) -> None:
    """모르는 키는 버린다."""
    from psycopg.types.json import Jsonb
    ensure_ocr_table()
    cols = [c for c in OCR_COLUMNS if c in row]
    vals = [Jsonb(row[c]) if OCR_COLUMNS[c] == "jsonb" and row[c] is not None else row[c] for c in cols]
    sql = (f"INSERT INTO ocr_images ({', '.join(cols)}) "
           f"VALUES ({', '.join(['%s'] * len(cols))}) ON CONFLICT (ocr_id) DO NOTHING")
    with _connect() as conn:
        conn.execute(sql, vals)


def ensure_ids_table() -> None:
    global _ids_ready
    if _ids_ready:
        return
    with _lock:
        if _ids_ready:
            return
        with _connect() as conn:
            for stmt in _DDL_IDS:
                conn.execute(stmt)
        _ids_ready = True
        log.info("[DB] student_ids 테이블 확인 완료")


def format_student_id(seq: int) -> str:
    return f"S{seq:03d}"


def assign_student_id(temp_id: str, offline: bool, client: Any, request_id: Any, git_commit: Any) -> str:
    """같은 temp_id면 같은 번호"""
    ensure_ids_table()
    with _connect() as conn:
        row = conn.execute("SELECT student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
        if row and row[0]:
            return row[0]
        got = conn.execute(
            "INSERT INTO student_ids (temp_id, offline, client, request_id, git_commit) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (temp_id) DO NOTHING RETURNING seq",
            (temp_id, offline, client, request_id, git_commit)).fetchone()
        if not got:   # 동시에 들어온 경우
            row = conn.execute("SELECT seq, student_id FROM student_ids WHERE temp_id = %s", (temp_id,)).fetchone()
            if row[1]:
                return row[1]
            got = (row[0],)
        sid = format_student_id(got[0])
        conn.execute("UPDATE student_ids SET student_id = %s WHERE seq = %s", (sid, got[0]))
        return sid


def usage_by_day(days: int = 14) -> list:
    ensure_table()
    sql = """
        SELECT to_char(created_at AT TIME ZONE 'Asia/Seoul', 'YYYY-MM-DD') AS day, model,
               count(*), coalesce(sum(n_calls), 0),
               coalesce(sum((usage->>'input_tokens')::bigint), 0),
               coalesce(sum((usage->>'output_tokens')::bigint), 0),
               coalesce(sum(cost_usd), 0), count(*) FILTER (WHERE cost_usd IS NULL)
        FROM gradings
        WHERE created_at >= now() - make_interval(days => %s)
        GROUP BY 1, 2 ORDER BY 1 DESC, 2"""
    with _connect() as conn:
        rows = conn.execute(sql, [days]).fetchall()
    return [{"day": d, "model": m, "gradings": n, "calls": int(c), "input_tokens": int(i), "output_tokens": int(o),
             "cost_usd": round(float(cost), 6), "unpriced": int(up)} for d, m, n, c, i, o, cost, up in rows]


def check() -> dict:
    try:
        ensure_table()
        with _connect() as conn:
            n = conn.execute("SELECT count(*) FROM gradings").fetchone()[0]
        return {"ok": True, "backend": "postgres", "rows": n}
    except Exception as e:
        return {"ok": False, "backend": "postgres", "error": f"{type(e).__name__}: {str(e)[:200]}"}
