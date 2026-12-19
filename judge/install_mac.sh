#!/bin/bash
# BTC 판단 보조를 맥에서 자동 실행하도록 등록 (launchd)
# 사용법: 이 폴더에서  bash install_mac.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$(command -v python3)"
LABEL="com.wonsik.btcjudge"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
LOG="$HOME/Documents/btc_judge.log"

if [ -z "$PY" ]; then echo "python3가 없어요. 터미널에서 xcode-select --install 을 먼저 해 주세요."; exit 1; fi
echo "폴더: $DIR"
echo "파이썬: $PY ($($PY --version))"

NUSER=""; NPASS=""; MTO=""
read -p "메일 알림도 받을까요? 기본은 판단 페이지에서만 봐요. [y/N] " M
if [ "$M" = "y" ] || [ "$M" = "Y" ]; then
  read -p "네이버 아이디(@ 앞부분): " NUSER
  read -s -p "네이버 메일 비밀번호(2단계 인증이면 애플리케이션 비밀번호): " NPASS; echo
  read -p "알림 받을 메일 주소(엔터 = $NUSER@naver.com): " MTO
  MTO="${MTO:-$NUSER@naver.com}"
  ONOFF=True
else
  ONOFF=False
fi
"$PY" -c "import json;p='$DIR/config.json';d=json.load(open(p,encoding='utf-8'));d['email_alerts']=$ONOFF;json.dump(d,open(p,'w',encoding='utf-8'),ensure_ascii=False,indent=2)"

echo "과거 1년 데이터 학습을 확인해요. 처음이면 몇 분 걸려요..."
(cd "$DIR" && "$PY" -u judge.py bootstrap --days 365 --if-needed)

if launchctl list | grep -q "com.wonsik.btcscalp"; then
  read -p "예전 단타 알림(com.wonsik.btcscalp)이 돌고 있어요. 메일이 겹치지 않게 멈출까요? [y/N] " A
  if [ "$A" = "y" ] || [ "$A" = "Y" ]; then
    launchctl unload "$HOME/Library/LaunchAgents/com.wonsik.btcscalp.plist" 2>/dev/null || true
    echo "예전 알림을 멈췄어요. (다시 켜려면 launchctl load ~/Library/LaunchAgents/com.wonsik.btcscalp.plist)"
  fi
fi

mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/caffeinate</string><string>-s</string>
    <string>$PY</string><string>-u</string><string>$DIR/judge.py</string><string>run</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>NAVER_USER</key><string>$NUSER</string>
    <key>NAVER_PASS</key><string>$NPASS</string>
    <key>MAIL_TO</key><string>$MTO</string>
    <key>PYTHONIOENCODING</key><string>utf-8</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PL
chmod 600 "$PLIST"
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "등록했어요. 판단 페이지: http://localhost:8765  (진행 기록: tail -f $LOG)"
sleep 6; open "http://localhost:8765/" 2>/dev/null || true
echo "멈추기: launchctl unload $PLIST"
