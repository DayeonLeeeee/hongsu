# coding: utf-8
"""잡다한 함수"""
import datetime
import re
from typing import Any

import rv2_grader

def now_iso() -> str:
    return datetime.datetime.now().isoformat()


def parse_tool_use(response: Any) -> dict:
    parsed, _source = rv2_grader.extract_result(getattr(response, "content", []))
    if not isinstance(parsed, dict):
        raise ValueError("Claude 응답에서 구조화된 결과를 찾지 못함")
    return parsed

def make_image_block(image_b64: str, mime_type: str = "image/jpeg") -> dict:
    return {
        "type": "image",
        "source": {
            "type": "base64",
            "media_type": mime_type,
            "data": image_b64,
        }
    }


def normalize_plain(text: str) -> str:
    # Gemini가 가끔 LaTeX 섞어서 보냄
    if not text:
        return ""
    s = text
    # 괄호 없으면 x-2/3으로 읽힘
    def _frac(m: "re.Match") -> str:
        a, b = (t.strip() for t in m.groups())
        wrap = lambda t: t if re.fullmatch(r"[\w.√^]+", t) else f"({t})"  # noqa: E731
        return f"({wrap(a)}/{wrap(b)})"
    s = re.sub(r'\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}', _frac, s)
    # 마찬가지로 √(x+1)
    s = re.sub(r'\\sqrt\s*\{([^{}]+)\}',
               lambda m: "√" + (m.group(1) if re.fullmatch(r"[\w.^]+", m.group(1).strip()) else f"({m.group(1).strip()})"), s)
    s = re.sub(r'\\log_\s*\{([^{}]+)\}', r'log_\1', s)
    s = re.sub(r'\\log', 'log', s)
    s = re.sub(r'\\ln', 'ln', s)
    for f in ['sin', 'cos', 'tan', 'sec', 'csc', 'cot']:
        s = re.sub(rf'\\{f}\b', f, s)
    greek = {'theta': 'θ', 'alpha': 'α', 'beta': 'β', 'gamma': 'γ',
             'delta': 'δ', 'lambda': 'λ', 'pi': 'π', 'infty': '∞'}
    for k, v in greek.items():
        s = re.sub(rf'\\{k}\b', v, s)
    s = re.sub(r'\\cdot', '·', s)
    s = re.sub(r'\\times', '×', s)
    s = re.sub(r'\\div', '÷', s)
    s = re.sub(r'\\leq', '≤', s)
    s = re.sub(r'\\geq', '≥', s)
    s = re.sub(r'\\neq', '≠', s)
    s = re.sub(r'\\pm', '±', s)
    s = re.sub(r'\\left', '', s)
    s = re.sub(r'\\right', '', s)
    s = s.replace('$', '')
    s = re.sub(r'\\[a-zA-Z]+', '', s)
    s = re.sub(r'\{([^{}]+)\}', r'\1', s)
    s = s.replace('{', '').replace('}', '')
    s = re.sub(r'\s+', ' ', s).strip()
    return s
