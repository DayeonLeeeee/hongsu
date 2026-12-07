# coding: utf-8
"""외부 API 클라이언트. 테스트에서 갈아끼우려고 clients.get_claude() 식으로 부름"""
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import anthropic
    import google.generativeai as genai

from hongsu.config import (ANTHROPIC_API_KEY, CLAUDE_MAX_RETRIES, CLAUDE_TIMEOUT_S, GEMINI_API_KEY,
                           MODEL_GEMINI)

claude_client = None
_gemini_configured = False


def get_claude() -> "anthropic.Anthropic":
    global claude_client
    if claude_client is None:
        import anthropic
        claude_client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY,
                                            max_retries=CLAUDE_MAX_RETRIES,
                                            timeout=CLAUDE_TIMEOUT_S)
    return claude_client


def get_gemini_model() -> "genai.GenerativeModel":
    global _gemini_configured
    import google.generativeai as genai
    if not _gemini_configured:
        genai.configure(api_key=GEMINI_API_KEY)
        _gemini_configured = True
    return genai.GenerativeModel(MODEL_GEMINI)
