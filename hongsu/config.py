# coding: utf-8
"""환경변수와 서버 전역 상수."""
import os

# 저장소 루트 (student.html, manifest.json 위치)
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GEMINI_API_KEY    = os.environ.get("GEMINI_API_KEY", "")

MATHPIX_APP_ID  = os.environ.get("MATHPIX_APP_ID", "")
MATHPIX_APP_KEY = os.environ.get("MATHPIX_APP_KEY", "")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")

# 채점 결과 저장소: DATABASE_URL(PostgreSQL, 예: Railway Postgres)이 있으면 그쪽, 없으면 Supabase
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# 채점 모델은 rv2_grader.RV2_MODEL. 아래는 OCR과 /refine용.
MODEL_HAIKU  = "claude-haiku-4-5-20251001"
MODEL_GEMINI = "gemini-2.5-flash"

# 이 횟수를 넘게 틀리면 정답을 보여 준다
MAX_ATTEMPTS_BEFORE_REVEAL = 3

# SDK가 429, 5xx, 연결 오류를 알아서 다시 시도한다.
# 최악의 경우 한 요청은 2회 호출 x 3번 시도 x 120초 = 720초라서 gunicorn --timeout(900)보다 짧다.
CLAUDE_MAX_RETRIES = int(os.environ.get("CLAUDE_MAX_RETRIES", "2"))
CLAUDE_TIMEOUT_S = float(os.environ.get("CLAUDE_TIMEOUT_S", "120"))

# 입력 상한 (hongsu/guard.py)
MAX_ANSWER_CHARS = int(os.environ.get("MAX_ANSWER_CHARS", "5000"))
MAX_STEPS = int(os.environ.get("MAX_STEPS", "60"))
MAX_REQUEST_MB = float(os.environ.get("MAX_REQUEST_MB", "20"))      # 이미지 포함
MAX_EVENT_BYTES = int(os.environ.get("MAX_EVENT_BYTES", "65536"))   # /lesson_events 1건
MAX_EVENT_BATCH = int(os.environ.get("MAX_EVENT_BATCH", "50"))      # 태블릿이 한 번에 다시 보내는 이벤트 수
MAX_EVENT_BATCH_BYTES = int(os.environ.get("MAX_EVENT_BATCH_BYTES", "2097152"))
# 요청 횟수 제한 (1분당, 엔드포인트별). 0이면 끈다.
RATE_LIMIT_PER_MIN = int(os.environ.get("RATE_LIMIT_PER_MIN", "30"))        # 학생별
# 설정하면 문항 추가, 수정, 삭제와 엑셀 다시 읽기, 사용량 조회에 X-Admin-Token 헤더가 필요하다. 비우면 열려 있다.
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
RATE_LIMIT_IP_PER_MIN = int(os.environ.get("RATE_LIMIT_IP_PER_MIN", "600"))  # IP별 (교실은 공유기 IP 하나)
