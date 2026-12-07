# coding: utf-8
"""저장소: 문항·결과 인메모리 DB, rv2_gradings 저장, 엑셀 문항 로드.

인메모리 DB는 서버 재시작 시 초기화된다. 채점 결과의 영구 저장은 rv2_gradings 테이블:
DATABASE_URL이 있으면 PostgreSQL(Railway, hongsu/db.py), 없으면 Supabase.
"""
import json
import threading
from collections import deque
from typing import Any, Dict, Optional

import rv2_codebook
from hongsu import clients, db
from hongsu.logging_setup import log
from hongsu.utils import now_iso

problems_db: Dict[str, dict] = {}   # id -> problem dict
results_db: Dict[str, dict] = {}    # id -> 학생 결과 dict (인메모리, /results)
_next_id = 1


def gen_id() -> str:
    global _next_id
    pid = f"P{_next_id:04d}"
    _next_id += 1
    return pid


# ─── Supabase 저장: R v2 진단 (rv2_gradings 테이블) ───
RV2_SAVE_KEYS = ["answer_id", "problem_id", "student_id", "attempt_count", "mode", "input_status",
                 "answer_text", "lines", "main_error_code", "justification_level", "math_result_correct",
                 "review_needed", "review_reason", "response_complete", "missing_criteria",
                 "validation_issues", "error", "prompt_version", "codebook_version", "xlsx_sha8",
                 "allowed_codes", "model", "n_calls", "usage", "stop_reasons", "raw_responses"]
RV2_SAVE_KEYS_V13 = ["request_id", "outcome", "review_sources", "grader_version", "tool_choice",
                     "response_models", "extraction", "first_issues",
                     "reveal_answer", "feedback",   # 학생이 실제로 본 것 (공개 기준·피드백이 바뀌어도 복원 가능)
                     "git_commit", "cost_usd",
                     "code_candidates",   # 프롬프트 1.8~
                     "justification_reason",    # 프롬프트 1.9~
                     "other_code_candidates"]   # 프롬프트 1.11~  (표 구조: sql/schema_hongsu_field.sql)

# DB에 못 쓴 행: 메모리에 잡아 두고 다음 저장(또는 /health?deep=1) 때 다시 넣는다.
# 서버가 재시작되면 사라지므로, 행 전체를 로그에도 남긴다 ("[DB 보류 행]" 줄로 복구 가능).
_pending: "deque[dict]" = deque(maxlen=5000)
_pending_lock = threading.Lock()


def pending_count() -> int:
    return len(_pending)


def flush_pending() -> int:
    """보류 행을 순서대로 다시 넣는다. 넣은 수를 돌려준다. 하나라도 실패하면 거기서 멈춘다."""
    done = 0
    with _pending_lock:
        while _pending:
            try:
                # 그 사이 태블릿이 같은 결과를 grade_record로 먼저 넣었을 수 있으므로 같은 answer_id는 한 번만
                db.insert_rv2_if_absent(_pending[0])
            except Exception as e:
                log.warning(f"[DB] 보류 행 다시 넣기 실패 (남은 {len(_pending)}건): {type(e).__name__}: {e}")
                break
            _pending.popleft()
            done += 1
    if done:
        log.info(f"[DB] 보류 행 {done}건 저장 완료 (남은 {len(_pending)}건)")
    return done


def save_rv2(r: dict) -> bool:
    """R v2 진단 1건 저장. 응답 원문(raw_responses)까지 저장. 실패해도 서버는 계속 동작.
    DB에 실제로 들어갔으면 True. False면 /grade 응답의 saved=false를 보고 태블릿이 결과를 다시 보낸다(grade_record)."""
    if db.enabled():
        row = {k: r.get(k) for k in RV2_SAVE_KEYS + RV2_SAVE_KEYS_V13}
        if _pending:
            flush_pending()
        try:
            if _pending:   # 앞선 행이 아직 못 들어갔으면 순서를 지키려고 뒤에 붙인다
                raise RuntimeError("앞선 보류 행이 남아 있음")
            db.insert_rv2(row)
            log.info(f"[DB] rv2_gradings 저장 완료 ({r.get('answer_id')})")
            return True
        except Exception as e:
            _pending.append(row)
            log.error(f"[DB] rv2_gradings 저장 실패 → 보류 {len(_pending)}건 ({r.get('answer_id')}): "
                      f"{type(e).__name__}: {e}")
            log.error("[DB 보류 행] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False
    return save_rv2_to_supabase(r)


def save_rv2_record(r: dict) -> bool:
    """태블릿이 다시 보낸 채점 결과(이벤트 grade_record의 grade)를 rv2_gradings에 넣는다.
    같은 answer_id가 이미 있으면(서버 보류 행이 먼저 들어간 경우 등) 넣지 않고 저장된 것으로 본다.
    응답 원문(raw_responses)은 태블릿에 없으므로 비어 있다. 저장됐으면 True."""
    if not r.get("answer_id"):
        return False
    if not db.enabled():
        log.info("[채점 결과 재전송] DB 없음: %s", r.get("answer_id"))
        return False
    row = {k: r.get(k) for k in RV2_SAVE_KEYS + RV2_SAVE_KEYS_V13 if k != "raw_responses"}
    try:
        inserted = db.insert_rv2_if_absent(row)
        log.info(f"[DB] 태블릿이 다시 보낸 채점 결과 {'저장' if inserted else '이미 있음'} ({r.get('answer_id')})")
        return True
    except Exception as e:
        log.error(f"[DB] 태블릿이 다시 보낸 채점 결과 저장 실패 ({r.get('answer_id')}): {type(e).__name__}: {e}")
        return False


# ─── 수업 이벤트 (lesson_events) ───
# 채점 행과 같은 방식: DB에 못 쓴 이벤트는 메모리에 보류했다가 다음 저장(또는 /health?deep=1) 때 다시 넣는다.
# 재시작하면 사라지므로 행 전체를 로그에도 남긴다("[이벤트 보류 행]"). 프론트도 태블릿에 같은 기록을 따로 쌓는다.
_event_pending: "deque[dict]" = deque(maxlen=20000)
_event_lock = threading.Lock()


def event_pending_count() -> int:
    return len(_event_pending)


def flush_event_pending() -> int:
    done = 0
    with _event_lock:
        while _event_pending:
            try:
                db.insert_event(_event_pending[0])
            except Exception as e:
                log.warning(f"[DB] 보류 이벤트 다시 넣기 실패 (남은 {len(_event_pending)}건): {type(e).__name__}: {e}")
                break
            _event_pending.popleft()
            done += 1
    if done:
        log.info(f"[DB] 보류 이벤트 {done}건 저장 완료 (남은 {len(_event_pending)}건)")
    return done


def save_event(row: dict) -> bool:
    """수업 이벤트 1건 저장. 저장했으면 True. 실패해도 서버는 계속 동작한다.
    DATABASE_URL이 없으면(Supabase 저장 중) DB에 넣지 않고 로그에만 남긴다."""
    if not db.enabled():
        log.info("[이벤트] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False
    if _event_pending:
        flush_event_pending()
    try:
        if _event_pending:   # 순서를 지키려고 앞선 보류 이벤트 뒤에 붙인다
            raise RuntimeError("앞선 보류 이벤트가 남아 있음")
        db.insert_event(row)
        return True
    except Exception as e:
        _event_pending.append(row)
        log.error(f"[DB] lesson_events 저장 실패 → 보류 {len(_event_pending)}건: {type(e).__name__}: {e}")
        log.error("[이벤트 보류 행] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False


# ─── 손글씨 원본 이미지 (ocr_images) ───
# 이미지가 커서 보류 개수를 작게 잡는다. 로그에는 이미지 없이 메타데이터만 남긴다.
_ocr_pending: "deque[dict]" = deque(maxlen=200)
_ocr_lock = threading.Lock()


def ocr_pending_count() -> int:
    return len(_ocr_pending)


def _ocr_meta(row: dict) -> str:
    return json.dumps({k: v for k, v in row.items() if k != "image"}, ensure_ascii=False, default=str)


def flush_ocr_pending() -> int:
    done = 0
    with _ocr_lock:
        while _ocr_pending:
            try:
                db.insert_ocr(_ocr_pending[0])
            except Exception as e:
                log.warning(f"[DB] 보류 이미지 다시 넣기 실패 (남은 {len(_ocr_pending)}건): {type(e).__name__}: {e}")
                break
            _ocr_pending.popleft()
            done += 1
    if done:
        log.info(f"[DB] 보류 이미지 {done}건 저장 완료 (남은 {len(_ocr_pending)}건)")
    return done


def save_ocr(row: dict) -> bool:
    """손글씨 이미지 1건과 인식 결과 저장. 저장했으면 True. 실패해도 OCR 응답은 나간다.
    DATABASE_URL이 없으면 저장하지 않고 로그에 메타데이터만 남긴다."""
    if not db.enabled():
        log.warning("[OCR 이미지] DB 없음, 이미지 저장 안 함: %s", _ocr_meta(row))
        return False
    if _ocr_pending:
        flush_ocr_pending()
    try:
        if _ocr_pending:
            raise RuntimeError("앞선 보류 이미지가 남아 있음")
        db.insert_ocr(row)
        return True
    except Exception as e:
        if len(_ocr_pending) == _ocr_pending.maxlen:
            log.error("[OCR 이미지 유실] 보류 한도 초과로 가장 오래된 이미지를 버림: %s", _ocr_meta(_ocr_pending[0]))
        _ocr_pending.append(row)
        log.error(f"[DB] ocr_images 저장 실패 → 보류 {len(_ocr_pending)}건: {type(e).__name__}: {e}")
        log.error("[OCR 이미지 보류 행] %s", _ocr_meta(row))
        return False


# ─── 연구 ID 자동 배정 (student_ids, 12/7) ───
# DATABASE_URL이 없으면(로컬 점검) 메모리에서 매긴다 — 서버를 다시 켜면 1부터 다시 시작하므로 현장에서는 쓰지 않는다.
_mem_ids: dict = {}
_mem_ids_lock = threading.Lock()


def assign_student_id(temp_id: str, offline: bool, client: Any = None, request_id: Any = None, git_commit: Any = None) -> Optional[str]:
    """연구 ID를 매긴다. DB가 안 되면 None(태블릿은 임시 번호로 진행하고 나중에 다시 묻는다)."""
    if not db.enabled():
        with _mem_ids_lock:
            if temp_id not in _mem_ids:
                _mem_ids[temp_id] = db.format_student_id(len(_mem_ids) + 1)
            log.warning("[연구 ID] DB 없음 — 메모리에서 매김 %s → %s", temp_id, _mem_ids[temp_id])
            return _mem_ids[temp_id]
    try:
        return db.assign_student_id(temp_id, offline, client, request_id, git_commit)
    except Exception as e:
        log.error(f"[DB] 연구 ID 배정 실패: {type(e).__name__}: {e}")
        return None


def save_rv2_to_supabase(r: dict) -> bool:
    sb = clients.get_supabase()
    if not sb:
        log.warning("[Supabase] 클라이언트 없음, R v2 저장 스킵")
        return False
    row = {k: r.get(k) for k in RV2_SAVE_KEYS + RV2_SAVE_KEYS_V13}
    try:
        # returning="minimal": RLS에서 insert만 허용(select 정책 없음)해도 저장되도록.
        # 기본값(representation)은 저장한 행을 다시 읽어 오므로 select 권한이 없으면 RLS 오류가 난다.
        sb.table("rv2_gradings").insert(row, returning="minimal").execute()
        log.info(f"[Supabase] rv2_gradings 저장 완료 ({r.get('answer_id')})")
        return True
    except Exception as e:
        msg = str(e)
        if not any(t in msg for t in ("column", "PGRST204", "schema cache")):
            log.warning(f"[Supabase] rv2_gradings 저장 실패: {e}")
            return False
        log.warning("[Supabase] 새 컬럼이 없어 기존 컬럼만 저장합니다 — "
                    "sql/schema_hongsu_field.sql의 rv2_gradings 칸을 맞출 것")
    try:
        sb.table("rv2_gradings").insert({k: r.get(k) for k in RV2_SAVE_KEYS}, returning="minimal").execute()
        log.info(f"[Supabase] rv2_gradings 저장 완료(기존 컬럼만) ({r.get('answer_id')})")
        return True
    except Exception as e:
        log.warning(f"[Supabase] rv2_gradings 저장 실패: {e}")
        return False


def load_rv2_problems() -> None:
    """엑셀 01_PROBLEMS 문항을 문항 DB에 (다시) 올린다. 서버 시작과 /admin/rv2/reload에서 쓴다."""
    for p in rv2_codebook.problems_for_server_db():
        p["created_at"] = now_iso()
        problems_db[p["id"]] = p


def load_initial_problems() -> None:
    """엑셀 01_PROBLEMS(INV-R-01~10)를 초기 문제로 등록."""
    mats = rv2_codebook.get()
    load_rv2_problems()
    add = mats.get("additions") or {}
    log.info(f"[초기 문제 등록] 문항 {len(mats['problems'])}개 로드 "
             f"(R코드 {len(mats['r_codebook'])}개, 기준판정 {len(mats['line_judgment'])}줄, x{mats['xlsx_sha8']}"
             + (f", 추가 {add.get('problems')} a{add.get('sha8')}" if add else "") + ")")
