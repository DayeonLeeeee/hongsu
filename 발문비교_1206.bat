@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem 12/6: 3번(INV-R-03)과 8번(INV-R-G1)을 엑셀 발문과 학생 문항지 발문으로 한 번에 채점하고 비교표를 만든다
python experiments\run.py statements --yes
echo.
echo 끝. 비교표는 experiments\out\1206_발문비교_*.csv
pause
