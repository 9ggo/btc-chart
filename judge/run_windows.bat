@echo off
chcp 65001 >nul
rem BTC 판단 보조 - 창을 띄워 놓고 실행 (창을 닫으면 멈춰요). 판단 페이지도 열어요.
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
%PY% -u judge.py run --open
pause
