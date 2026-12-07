# coding: utf-8
"""학생 풀이 OCR. Mathpix와 Gemini Flash를 동시에 부른다."""
import base64
import contextvars
import json
from typing import Any, Callable, TypeVar
from concurrent.futures import Future, ThreadPoolExecutor

import requests as http_requests

import usage_cost

from hongsu import clients
from hongsu.config import MATHPIX_APP_ID, MATHPIX_APP_KEY
from hongsu.logging_setup import log
from prompts import ocr as p_ocr

T = TypeVar("T")

executor = ThreadPoolExecutor(max_workers=4)


def submit_with_context(fn: Callable[..., T], *args: Any, **kwargs: Any) -> "Future[T]":
    """request_id가 이어지도록 컨텍스트를 복사해서 넘긴다."""
    ctx = contextvars.copy_context()
    return executor.submit(ctx.run, fn, *args, **kwargs)


def call_mathpix(image_b64: str, mime_type: str = "image/jpeg") -> str:
    """Mathpix 수식 OCR. 실패하면 빈 문자열.

    text 형식만 받는다. $...$ 안에 수식이 든 평문이라 normalize_plain으로 정리된다.
    rm_spaces를 끄는 건 손글씨 간격으로 분수를 구분하기 위해서다.
    """
    if not (MATHPIX_APP_ID and MATHPIX_APP_KEY):
        return ""
    try:
        url = "https://api.mathpix.com/v3/text"
        headers = {
            "app_id": MATHPIX_APP_ID,
            "app_key": MATHPIX_APP_KEY,
            "Content-Type": "application/json",
        }
        payload = {
            "src": f"data:{mime_type};base64,{image_b64}",
            "formats": ["text"],
            "math_inline_delimiters": ["$", "$"],
            "rm_spaces": False,
            "numbers_default_to_math": True,
        }
        resp = http_requests.post(url, headers=headers, data=json.dumps(payload), timeout=30)
        if resp.status_code == 200:
            data = resp.json()
            text = (data.get("text", "") or "").strip()
            conf = data.get("confidence")
            if conf is not None:
                log.info(f"[Mathpix] confidence={conf:.2f}, {len(text)}자")
            return text
        else:
            log.warning(f"[Mathpix 실패] HTTP {resp.status_code}: {resp.text[:120]}")
    except Exception as e:
        log.warning(f"[Mathpix 실패] {e}")
    return ""


def call_gemini_ocr(image_b64: str, mime_type: str) -> dict:
    """Gemini Flash로 풀이를 줄별 평문으로 읽는다."""
    instruction = p_ocr.build_solution_ocr_prompt()
    try:
        model = clients.get_gemini_model()
        response = model.generate_content(
            [instruction, {"mime_type": mime_type, "data": base64.b64decode(image_b64)}],
            generation_config={"response_mime_type": "application/json"},
        )
        usage = usage_cost.gemini_usage(response)   # 파싱이 실패해도 토큰은 썼다
        try:
            out = json.loads(response.text)
        except (json.JSONDecodeError, ValueError):
            log.warning("[Gemini OCR 실패] JSON 아님")
            out = {"steps": []}
        out = out if isinstance(out, dict) else {"steps": []}
        out["_usage"] = usage
        return out
    except Exception as e:
        log.warning(f"[Gemini OCR 실패] {e}")
        return {"steps": []}
