# coding: utf-8
"""로그마다 request_id 붙임"""
import contextvars
import logging
import os
import re
import uuid
from typing import Optional

from flask import Flask, Response, request

_request_id = contextvars.ContextVar("request_id", default="-")


class _RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id.get()
        return True


def _setup_logging() -> logging.Logger:
    logger = logging.getLogger("hongsu")
    if not logger.handlers:
        h = logging.StreamHandler()
        h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(request_id)s] %(message)s"))
        h.addFilter(_RequestIdFilter())
        logger.addHandler(h)
    logger.setLevel(os.environ.get("LOG_LEVEL", "INFO").upper())
    logger.propagate = False
    return logger


log = _setup_logging()


# flask.g에 두면 내부 요청(/measure_consistency -> /grade) 때 덮어써짐
_RID_KEY = "hongsu.request_id"
_RID_TOKEN_KEY = "hongsu.request_id_token"


def current_request_id() -> Optional[str]:
    rid = _request_id.get()
    return None if rid == "-" else rid


def _assign_request_id() -> None:
    rid = re.sub(r"[^A-Za-z0-9_.:-]", "", request.headers.get("X-Request-ID") or "")[:64] or uuid.uuid4().hex[:12]
    request.environ[_RID_KEY] = rid
    request.environ[_RID_TOKEN_KEY] = _request_id.set(rid)


def _return_request_id(resp: Response) -> Response:
    rid = request.environ.get(_RID_KEY)
    if rid:
        resp.headers["X-Request-ID"] = rid
    return resp


def _clear_request_id(exc: Optional[BaseException]) -> None:
    tok = request.environ.pop(_RID_TOKEN_KEY, None)
    if tok is not None:
        _request_id.reset(tok)


def init_app(app: Flask) -> None:
    app.before_request(_assign_request_id)
    app.after_request(_return_request_id)
    app.teardown_request(_clear_request_id)
