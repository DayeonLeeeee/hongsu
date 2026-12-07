# coding: utf-8
"""hongsu 서버 패키지.

  config.py         환경변수
  logging_setup.py  로그, request_id
  clients.py        Claude / Gemini / Supabase
  utils.py          잡다한 함수
  ocr.py            Mathpix + Gemini
  storage.py        저장 (메모리, DB)
  app.py            create_app
  routes/           엔드포인트

채점 로직은 저장소 루트의 rv2_grader.py, 엑셀 로더는 rv2_codebook.py, 프롬프트는 prompts/.
"""
