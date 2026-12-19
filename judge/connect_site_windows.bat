@echo off
chcp 65001 >nul
rem btc-chart 사이트의 '단타 판단' 화면 연결: 새 매매일지 수집기(/judge 중계 추가)를 PC 수집기 폴더에 넣고 다시 켬
cd /d "%~dp0"
set "J=%USERPROFILE%\btc_tools\journal"
if exist "%J%\journal-collector.js" goto found
echo 매매일지 수집기 폴더를 찾지 못했어요: %J%
set /p J=journal-collector.js 가 있는 폴더 경로를 붙여 넣어 주세요: 
if not exist "%J%\journal-collector.js" goto notfound
:found
echo 수집기 폴더: %J%
copy /y "%J%\journal-collector.js" "%J%\journal-collector.js.bak" >nul
copy /y "%~dp0collector\journal-collector.js" "%J%\journal-collector.js" >nul
echo 새 수집기 파일을 넣었어요. 예전 파일은 journal-collector.js.bak 으로 남겨 뒀어요.
if exist "%J%\stop_journal.cmd" call "%J%\stop_journal.cmd"
timeout /t 2 /nobreak >nul
if exist "%J%\start_journal.vbs" (
  start "" wscript "%J%\start_journal.vbs"
  echo 수집기를 다시 켰어요.
) else (
  echo start_journal.vbs 가 없어서 수집기는 직접 다시 켜 주세요.
)
echo.
echo 판단 프로그램도 켜져 있어야 해요. 안 켰다면 install_windows.bat 을 먼저 실행해 주세요.
timeout /t 3 /nobreak >nul
start "" "https://9ggo.github.io/btc-chart/judge.html"
pause
exit /b 0
:notfound
echo 그 폴더에도 journal-collector.js 가 없어요. 경로를 확인하고 다시 실행해 주세요.
pause
exit /b 1
