# coding: utf-8
"""입력 검증, 요청 수 제한

BadInput 던지면 400.
rate_limited는 돈 드는 엔드포인트에만. 카운터가 워커 메모리라 워커 늘리면 따로 셈
"""
import hmac
import threading
import time
from collections import defaultdict, deque
from functools import wraps
from typing import Any, Callable, Deque, Dict, Optional

from flask import jsonify, request

from hongsu import config
from hongsu.config import RATE_LIMIT_IP_PER_MIN, RATE_LIMIT_PER_MIN

INTERNAL_FLAG = "hongsu.internal"   # 내부 호출 표시 (밖에서 못 넣음)


class BadInput(ValueError):
    """-> 400"""


def json_body() -> dict:
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadInput("JSON 객체 본문이 필요함 (Content-Type: application/json)")
    return data


def get_str(data: dict, key: str, default: str = "", max_len: Optional[int] = None) -> str:
    v = data.get(key, default)
    if v is None:
        v = default
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        v = str(v)
    if not isinstance(v, str):
        raise BadInput(f"{key}: 문자열이어야 함")
    if max_len is not None and len(v) > max_len:
        raise BadInput(f"{key}: 너무 김 ({len(v)}자, 최대 {max_len}자)")
    return v


def get_int(data: dict, key: str, default: int, lo: int, hi: int) -> int:
    v = data.get(key, default)
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise BadInput(f"{key}: 정수여야 함 ({v!r})")
    if isinstance(v, bool) or (isinstance(v, float) and not v.is_integer()):
        raise BadInput(f"{key}: 정수여야 함 ({v!r})")
    if not lo <= n <= hi:
        raise BadInput(f"{key}: {lo}~{hi} 사이여야 함 ({n})")
    return n


def admin_only(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        token = config.ADMIN_TOKEN
        if token and not hmac.compare_digest(request.headers.get("X-Admin-Token", ""), token):
            resp = jsonify({"success": False, "error": "관리자 토큰이 필요함 (X-Admin-Token)"})
            resp.status_code = 401
            return resp
        return fn(*args, **kwargs)
    return wrapper


_hits: Dict[str, Deque[float]] = defaultdict(deque)
_lock = threading.Lock()
WINDOW_S = 60.0


def reset() -> None:
    """테스트용."""
    with _lock:
        _hits.clear()


def _client_ip() -> str:
    # X-Forwarded-For는 조작 가능해서 X-Real-IP 먼저
    real = (request.headers.get("X-Real-IP") or "").strip()
    if real:
        return real
    fwd = request.headers.get("X-Forwarded-For", "")
    return (fwd.split(",")[0].strip() if fwd else "") or request.remote_addr or "?"


def rate_limited(fn: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(fn)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        if request.environ.get(INTERNAL_FLAG):
            return fn(*args, **kwargs)
        body = request.get_json(silent=True)
        sid = body.get("student_id") if isinstance(body, dict) else None
        checks = []
        if RATE_LIMIT_PER_MIN > 0 and isinstance(sid, (str, int)) and str(sid) not in ("", "anonymous"):
            checks.append((f"{request.path}|s:{sid}", RATE_LIMIT_PER_MIN, "학생"))
        if RATE_LIMIT_IP_PER_MIN > 0:
            checks.append((f"{request.path}|ip:{_client_ip()}", RATE_LIMIT_IP_PER_MIN, "IP"))
        now = time.monotonic()
        with _lock:
            for key, limit, who in checks:
                q = _hits[key]
                while q and now - q[0] >= WINDOW_S:
                    q.popleft()
                if len(q) >= limit:
                    wait = int(WINDOW_S - (now - q[0])) + 1
                    resp = jsonify({"success": False, "error": f"요청이 너무 많음 ({who}별 1분 {limit}회). "
                                                              f"{wait}초 뒤 다시 시도"})
                    resp.status_code = 429
                    resp.headers["Retry-After"] = str(wait)
                    return resp
            for key, _limit, _who in checks:
                _hits[key].append(now)
        return fn(*args, **kwargs)
    return wrapper
