@echo off
chcp 65001 >nul
rem BTC 판단 보조 - 윈도우 설치: 첫 학습, 로그인할 때 자동 실행 등록, 판단 페이지 열기
cd /d "%~dp0"
set "DIR=%~dp0"
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY goto nopy
%PY% --version >nul 2>nul || goto nopy

for /f "usebackq delims=" %%i in (`%PY% -c "import sys,os;print(os.path.join(os.path.dirname(sys.executable),'pythonw.exe'))"`) do set "PYW=%%i"
if not exist "%PYW%" for /f "usebackq delims=" %%i in (`%PY% -c "import sys;print(sys.executable)"`) do set "PYW=%%i"
echo 파이썬: %PYW%
echo.

rem 1) 메일 알림 (선택)
set "A="
set /p A=메일 알림도 받을까요? 기본은 판단 페이지에서만 봐요. [y/N] 
if /i "%A%"=="y" goto mail
%PY% -c "import json;p='config.json';d=json.load(open(p,encoding='utf-8'));d['email_alerts']=False;json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)"
goto aftermail
:mail
set /p NUSER=네이버 아이디(@ 앞부분): 
set /p NPASS=네이버 메일 비밀번호(2단계 인증이면 애플리케이션 비밀번호): 
set "MTO="
set /p MTO=알림 받을 메일 주소(엔터 = %NUSER%@naver.com): 
if "%MTO%"=="" set "MTO=%NUSER%@naver.com"
cls
setx NAVER_USER "%NUSER%" >nul
setx NAVER_PASS "%NPASS%" >nul
setx MAIL_TO "%MTO%" >nul
set "NAVER_USER=%NUSER%"
set "NAVER_PASS=%NPASS%"
set "MAIL_TO=%MTO%"
%PY% -c "import json;p='config.json';d=json.load(open(p,encoding='utf-8'));d['email_alerts']=True;json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)"
echo 메일 알림을 켰어요.
:aftermail
set PYTHONIOENCODING=utf-8

rem 2) 아직 학습 전이면 과거 1년으로 학습 (이미 했으면 건너뜀)
echo.
echo 과거 1년 데이터 학습을 확인해요. 처음이면 몇 분 걸려요...
%PY% -u judge.py bootstrap --days 365 --if-needed

rem 3) 예전 단타 알림 작업 정리 (선택)
set "B="
schtasks /query /tn BTCScalpAlert >nul 2>nul && set /p B=예전 단타 알림 작업(BTCScalpAlert)이 있어요. 겹치지 않게 지울까요? [y/N] 
if /i "%B%"=="y" schtasks /delete /tn BTCScalpAlert /f

rem 4) 매매일지 수집기와 같은 방식: 시작 프로그램 폴더의 vbs가 로그인할 때 창 없이 켬
%PY% judge.py stop >nul 2>nul
schtasks /end /tn BTCJudge >nul 2>nul
schtasks /delete /tn BTCJudge /f >nul 2>nul
set "STARTUP=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup"
if exist "%STARTUP%\BTCJudge.cmd" del "%STARTUP%\BTCJudge.cmd"
> "%DIR%start_judge.vbs" echo Set sh = CreateObject("WScript.Shell")
>> "%DIR%start_judge.vbs" echo sh.CurrentDirectory = "%DIR%"
>> "%DIR%start_judge.vbs" echo sh.Run """%PYW%"" ""%DIR%judge.py"" run --log ""%DIR%btc_judge.log""", 0, False
copy /y "%DIR%start_judge.vbs" "%STARTUP%\start_judge.vbs" >nul
start "" wscript "%DIR%start_judge.vbs"
echo 시작 프로그램에 등록했어요. 로그인할 때마다 창 없이 켜져요.

rem 5) 판단 페이지 바로가기와 열기
> "%DIR%판단 페이지 열기.url" echo [InternetShortcut]
>> "%DIR%판단 페이지 열기.url" echo URL=http://localhost:8765/
echo 판단 페이지를 엽니다: http://localhost:8765
timeout /t 8 /nobreak >nul
start "" "http://localhost:8765/"
echo.
echo 진행 기록: %DIR%btc_judge.log
echo 멈추기: stop_windows.bat 더블클릭
pause
exit /b 0

:nopy
echo 파이썬이 없어요. python.org 에서 설치할 때 "Add python.exe to PATH"를 체크해 주세요.
pause
exit /b 1
