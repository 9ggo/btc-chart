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
