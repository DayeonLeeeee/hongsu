# coding: utf-8
"""환경변수, 상수"""
import os

# 저장소 루트
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")

MATHPIX_APP_ID  = os.environ.get("MATHPIX_APP_ID", "")
MATHPIX_APP_KEY = os.environ.get("MATHPIX_APP_KEY", "")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# 있으면 Postgres, 없으면 Supabase
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# OCR, /refine용 (채점 모델은 rv2_grader.RV2_MODEL)
MODEL_HAIKU  = "claude-haiku-4-5-20251001"
MODEL_GEMINI = "gemini-2.5-flash"

# 이만큼 넘게 틀리면 정답 공개
MAX_ATTEMPTS_BEFORE_REVEAL = 3

# 재시도는 SDK가 알아서 함
# 최악 2회 호출 x 3번 x 120초 = 720초 < gunicorn timeout 900
CLAUDE_MAX_RETRIES = int(os.environ.get("CLAUDE_MAX_RETRIES", "2"))
CLAUDE_TIMEOUT_S = float(os.environ.get("CLAUDE_TIMEOUT_S", "120"))

# 입력 상한
MAX_ANSWER_CHARS = int(os.environ.get("MAX_ANSWER_CHARS", "5000"))
MAX_STEPS = int(os.environ.get("MAX_STEPS", "60"))
MAX_REQUEST_MB = float(os.environ.get("MAX_REQUEST_MB", "20"))   
MAX_EVENT_BYTES = int(os.environ.get("MAX_EVENT_BYTES", "65536"))   # 이벤트 1건
MAX_EVENT_BATCH = int(os.environ.get("MAX_EVENT_BATCH", "50"))      # 재전송 묶음
MAX_EVENT_BATCH_BYTES = int(os.environ.get("MAX_EVENT_BATCH_BYTES", "2097152"))
# 1분당 요청 수 제한, 0이면 끔
RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "30"))
# 관리 API 잠금 (X-Admin-Token). 비우면 안 잠김
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
RATE_LIMIT_IP_PER_MIN = int(os.environ.get("RATE_LIMIT_IP_PER_MIN", "600"))  # 교실은 IP 하나라 넉넉히
