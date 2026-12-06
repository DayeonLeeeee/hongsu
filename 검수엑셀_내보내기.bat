@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 현장 기록을 검수용 엑셀과 손글씨 원본 이미지로 내보냅니다 (DB는 읽기만 합니다).
python experiments\export_review.py
pause
