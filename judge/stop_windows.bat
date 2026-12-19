@echo off
chcp 65001 >nul
rem BTC 판단 보조 멈추기 (자동 실행 등록은 그대로라 다음 로그인 때 다시 켜져요)
cd /d "%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
schtasks /end /tn BTCJudge >nul 2>nul
%PY% judge.py stop
echo 다시 켜기: start_judge.vbs 더블클릭.  자동 실행까지 없애려면 시작 프로그램 폴더(Win+R 후 shell:startup)의 start_judge.vbs 삭제
pause
