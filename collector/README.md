# 고래 체결 수집기 설치 (오라클 클라우드 무료 서버)

사이트를 켜 두지 않아도 바이낸스·OKX·바이비트·코인베이스의 큰 체결을 24시간 모아 두는 작은 서버예요.
사이트는 열 때 여기서 기록을 받아 고래 CVD의 빈 구간을 채워요.

준비물: 오라클 클라우드 계정, 깃허브 계정(DuckDNS 로그인용). 비용은 0원이에요.

---

## 1. 무료 서버 만들기

1. https://www.oracle.com/kr/cloud/free/ 에서 가입해요. 카드 등록을 하지만 무료 범위에서는 청구되지 않아요.
   홈 지역은 **춘천 또는 서울**로 고르세요. 나중에 바꿀 수 없어요.
2. 콘솔에서 **컴퓨트 → 인스턴스 → 인스턴스 생성**을 눌러요.
   - 이미지: **Canonical Ubuntu 24.04**
   - 구성(Shape): **VM.Standard.E2.1.Micro** (Always Free). A1(Ampere)이 "용량 부족"이면 이걸로 하면 돼요.
   - SSH 키: **개인 키 저장**을 눌러 파일을 받아 두세요. 이 파일이 서버 열쇠예요.
3. 만들어지면 인스턴스 화면의 **공용 IP 주소**를 적어 두세요.

## 2. 80·443 포트 열기 (오라클 콘솔)

인스턴스 화면 → **서브넷** → **보안 목록(Default Security List)** → **수신 규칙 추가**:

- 소스 CIDR `0.0.0.0/0`, IP 프로토콜 TCP, 대상 포트 범위 `80,443`

## 3. 주소(도메인) 만들기 — DuckDNS

1. https://www.duckdns.org 에서 깃허브로 로그인해요.
2. 원하는 이름을 넣고 **add domain** (예: `myname` → `myname.duckdns.org`).
3. 그 줄의 **current ip**에 1번에서 적은 공용 IP를 넣고 **update ip**를 눌러요.

## 4. 서버 접속

맥 터미널(또는 윈도우 PowerShell)에서:

```bash
chmod 400 ~/Downloads/ssh-key-*.key          # 윈도우는 이 줄 생략
ssh -i ~/Downloads/ssh-key-*.key ubuntu@공용IP
```

처음에 `yes`를 한 번 입력하면 접속돼요. 아래 명령은 모두 이 접속 창에 붙여 넣어요.

## 5. 서버 안에서 포트 열기

```bash
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

## 6. Node.js 설치 + 수집기 내려받기

```bash
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt-get install -y nodejs git
git clone https://github.com/9ggo/btc-chart.git
node -v          # v22.x 가 나오면 성공
```

## 7. 수집기를 서비스로 등록 (재부팅해도 자동 실행)

```bash
sudo tee /etc/systemd/system/whale.service > /dev/null <<'UNIT'
[Unit]
Description=whale collector
After=network-online.target
[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/btc-chart/collector
ExecStart=/usr/bin/node whale-collector.js
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl enable --now whale
curl -s localhost:8787/health
```

`"connected":{"binance":true,...}` 처럼 나오면 모으기 시작한 거예요.

## 8. HTTPS 연결 (Caddy)

```bash
sudo apt install --yes debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo chmod o+r /usr/share/keyrings/caddy-stable-archive-keyring.gpg
sudo chmod o+r /etc/apt/sources.list.d/caddy-stable.list
sudo apt update
sudo apt install caddy
```

`myname`을 3번에서 만든 이름으로 바꿔서:

```bash
echo 'myname.duckdns.org {
  reverse_proxy localhost:8787
}' | sudo tee /etc/caddy/Caddyfile
sudo systemctl restart caddy
```

## 9. 확인

브라우저에서 `https://myname.duckdns.org/health` 를 열어 `"ok":true`가 보이면 끝이에요.
이 주소를 Claude에게 알려 주면 사이트에 연결해 줘요.

---

### 나중에 수집기 업데이트

```bash
cd ~/btc-chart && git pull && sudo systemctl restart whale
```

### 문제가 있을 때

- 상태 보기: `sudo systemctl status whale` / 로그: `journalctl -u whale -n 50`
- HTTPS가 안 되면: 2번(보안 목록), 5번(iptables), 3번(DuckDNS IP)을 다시 확인해요.

---

# 매매기록 수집기 (OKX 선물 매매일지)

> 지금은 오라클 대신 **윈도우 PC**(`btc_tools\journal`)에서 돌려요: Node.js 설치 → `journal.env`에 키 → `install_startup.vbs` 더블클릭 → `tailscale serve --bg 8788`.
> 아래는 리눅스 서버에 올릴 때의 안내예요.

같은 서버에서 고래 수집기와 함께 돌아가요. OKX 선물 포지션 기록을 24시간 모으고,
사이트의 `journal.html`(매매일지)에서 실현손익·승률·손익비·최대 낙폭 등을 보여 줘요.

## 1. OKX API 키 만들기 (읽기 전용)

OKX → 프로필 → **API** → **API 키 만들기**:

- 용도: API 거래 / 이름 아무거나
- **권한: "읽기"만 체크** (거래·출금은 절대 켜지 마세요)
- **IP 주소 허용 목록: 오라클 서버 공용 IP** (키가 새도 다른 곳에선 못 씀)
- 패스프레이즈(Passphrase)를 정해서 적어 두세요

API 키·시크릿 키·패스프레이즈 세 개가 나와요. **채팅이나 깃에 올리지 마세요.**

## 2. 서버에 설정 파일 만들기

```bash
cd ~/btc-chart && git pull
nano collector/journal.env
```

아래처럼 넣고 저장(Ctrl+O, 엔터, Ctrl+X):

```
OKX_KEY=발급받은_API_키
OKX_SECRET=발급받은_시크릿_키
OKX_PASS=정한_패스프레이즈
VIEW_TOKEN=매매일지_볼_때_쓸_긴_비밀번호
```

VIEW_TOKEN은 아래 명령으로 만들면 편해요(나온 글자를 복사해서 넣기):

```bash
openssl rand -hex 16
```

설정 파일은 나만 읽게:

```bash
chmod 600 collector/journal.env
```

## 3. 서비스로 등록

```bash
sudo tee /etc/systemd/system/journal.service > /dev/null <<'UNIT'
[Unit]
Description=OKX trade journal collector
After=network-online.target
[Service]
User=ubuntu
WorkingDirectory=/home/ubuntu/btc-chart/collector
ExecStart=/usr/bin/node journal-collector.js
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
sudo systemctl enable --now journal
sleep 5; curl -s localhost:8788/journal/health
```

`"connected":{"ws":true,"rest":true}` 이 나오면 성공이에요.
로그에 `50110`(IP 오류)이 보이면 OKX 허용 목록의 IP를, `50113`·`50111`이면 키·시크릿·패스프레이즈를 다시 확인하세요.

## 4. HTTPS 주소에 연결 (Caddy)

`myname`을 내 DuckDNS 이름으로 바꿔서:

```bash
echo 'myname.duckdns.org {
  handle /journal* {
    reverse_proxy localhost:8788
  }
  handle {
    reverse_proxy localhost:8787
  }
}' | sudo tee /etc/caddy/Caddyfile
sudo systemctl restart caddy
```

브라우저에서 `https://myname.duckdns.org/journal/health` 가 열리면 끝이에요.

## 5. 매매일지 열기

https://9ggo.github.io/btc-chart/journal.html → 오른쪽 위 **연결** →
서버 주소 `https://myname.duckdns.org` + VIEW_TOKEN 입력.
(`journal.html?demo`는 예시 데이터로 화면만 보기)

### 참고

- OKX는 최근 3개월 포지션 기록만 줘요. 그 이전은 수집기를 켠 날부터 계속 쌓여요(`journal-data.json`).
- 화면은 5초마다 새로 받아요. 수집기는 웹소켓으로 체결을 바로 받고, 1분마다 REST로 한 번 더 맞춰요.
- 비밀번호를 15분 안에 10번 틀리면 15분 동안 막혀요.
- 업데이트: `cd ~/btc-chart && git pull && sudo systemctl restart journal`
- 상태·로그: `sudo systemctl status journal` / `journalctl -u journal -n 50`
