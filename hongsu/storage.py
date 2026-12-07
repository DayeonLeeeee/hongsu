# coding: utf-8
"""저장. 메모리 것은 재시작하면 날아감"""
import json
import threading
from collections import deque
from typing import Any, Dict, Optional

import rv2_codebook
from hongsu import clients, db
from hongsu.logging_setup import log
from hongsu.utils import now_iso

problems_db: Dict[str, dict] = {}
results_db: Dict[str, dict] = {}
_next_id = 1


def gen_id() -> str:
    global _next_id
    pid = f"P{_next_id:04d}"
    _next_id += 1
    return pid


RV2_SAVE_KEYS = ["answer_id", "problem_id", "student_id", "attempt_count", "mode", "input_status",
                 "answer_text", "lines", "main_error_code", "justification_level", "math_result_correct",
                 "review_needed", "review_reason", "response_complete", "missing_criteria",
                 "validation_issues", "error", "prompt_version", "codebook_version", "xlsx_sha8",
                 "allowed_codes", "model", "n_calls", "usage", "stop_reasons", "raw_responses"]
RV2_SAVE_KEYS_V13 = ["request_id", "outcome", "review_sources", "grader_version", "tool_choice",
                     "response_models", "extraction", "first_issues",
                     "reveal_answer", "feedback", "git_commit", "cost_usd",
                     "code_candidates", "justification_reason", "other_code_candidates"]

# DB 실패한 행은 잡아 뒀다가 다음 저장 때 다시 넣음
# 재시작하면 날아가니까 로그에도 통째로 남김 ("[DB 보류 행]")
_pending: "deque[dict]" = deque(maxlen=5000)
_pending_lock = threading.Lock()


def pending_count() -> int:
    return len(_pending)


def flush_pending() -> int:
    done = 0
    with _pending_lock:
        while _pending:
            try:
                # 태블릿이 먼저 넣었을 수 있음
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
    # False면 태블릿이 grade_record로 다시 보냄
    if db.enabled():
        row = {k: r.get(k) for k in RV2_SAVE_KEYS + RV2_SAVE_KEYS_V13}
        if _pending:
            flush_pending()
        try:
            if _pending:   # 순서 유지
                raise RuntimeError("앞선 보류 행이 남아 있음")
            db.insert_rv2(row)
            log.info(f"[DB] rv2_gradings 저장 완료 ({r.get('answer_id')})")
            return True
        except Exception as e:
            _pending.append(row)
            log.error(f"[DB] rv2_gradings 저장 실패, 보류 {len(_pending)}건 ({r.get('answer_id')}): "
                      f"{type(e).__name__}: {e}")
            log.error("[DB 보류 행] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False
    return save_rv2_to_supabase(r)


def save_rv2_record(r: dict) -> bool:
    # 태블릿이 다시 보낸 채점 결과. 원문(raw_responses)은 없음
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


# 이벤트도 같은 방식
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
    if not db.enabled():
        log.info("[이벤트] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False
    if _event_pending:
        flush_event_pending()
    try:
        if _event_pending:
            raise RuntimeError("앞선 보류 이벤트가 남아 있음")
        db.insert_event(row)
        return True
    except Exception as e:
        _event_pending.append(row)
        log.error(f"[DB] lesson_events 저장 실패, 보류 {len(_event_pending)}건: {type(e).__name__}: {e}")
        log.error("[이벤트 보류 행] %s", json.dumps(row, ensure_ascii=False, default=str))
        return False


# 이미지는 커서 보류 개수 작게, 로그엔 이미지 빼고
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
        log.error(f"[DB] ocr_images 저장 실패, 보류 {len(_ocr_pending)}건: {type(e).__name__}: {e}")
        log.error("[OCR 이미지 보류 행] %s", _ocr_meta(row))
        return False


# DB 없을 때(로컬)만. 재시작하면 1부터라 현장에선 쓰면 안 됨
_mem_ids: dict = {}
_mem_ids_lock = threading.Lock()


def assign_student_id(temp_id: str, offline: bool, client: Any = None, request_id: Any = None, git_commit: Any = None) -> Optional[str]:
    # 실패하면 None -> 태블릿이 임시 번호로 진행
    if not db.enabled():
        with _mem_ids_lock:
            if temp_id not in _mem_ids:
                _mem_ids[temp_id] = db.format_student_id(len(_mem_ids) + 1)
            log.warning("[연구 ID] DB 없음, 메모리에서 매김 %s: %s", temp_id, _mem_ids[temp_id])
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
        # minimal 아니면 select 권한 없을 때 RLS 에러
        sb.table("rv2_gradings").insert(row, returning="minimal").execute()
        log.info(f"[Supabase] rv2_gradings 저장 완료 ({r.get('answer_id')})")
        return True
    except Exception as e:
        msg = str(e)
        if not any(t in msg for t in ("column", "PGRST204", "schema cache")):
            log.warning(f"[Supabase] rv2_gradings 저장 실패: {e}")
            return False
        log.warning("[Supabase] 새 컬럼이 없어 기존 컬럼만 저장함. "
                    "sql/schema_hongsu_field.sql의 rv2_gradings 칸을 맞출 것")
    try:
        sb.table("rv2_gradings").insert({k: r.get(k) for k in RV2_SAVE_KEYS}, returning="minimal").execute()
        log.info(f"[Supabase] rv2_gradings 저장 완료(기존 컬럼만) ({r.get('answer_id')})")
        return True
    except Exception as e:
        log.warning(f"[Supabase] rv2_gradings 저장 실패: {e}")
        return False


def load_rv2_problems() -> None:
    for p in rv2_codebook.problems_for_server_db():
        p["created_at"] = now_iso()
        problems_db[p["id"]] = p


def load_initial_problems() -> None:
    mats = rv2_codebook.get()
    load_rv2_problems()
    add = mats.get("additions") or {}
    log.info(f"[초기 문제 등록] 문항 {len(mats['problems'])}개 로드 "
             f"(R코드 {len(mats['r_codebook'])}개, 기준판정 {len(mats['line_judgment'])}줄, x{mats['xlsx_sha8']}"
             + (f", 추가 {add.get('problems')} a{add.get('sha8')}" if add else "") + ")")
