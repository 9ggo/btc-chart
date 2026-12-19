# -*- coding: utf-8 -*-
"""연구 근거 사전(知識庫).

각 요인(factor)마다
  - prior : 연구가 말하는 방향과 크기 (로그 오즈 단위, 표준화된 값 1단위당)
  - sd    : 그 믿음의 단단함. 작을수록 데이터가 많이 쌓여야 바뀜
  - why   : 사람이 읽는 원리 설명 (메일에 그대로 나감)
  - refs  : 근거 논문 키 (REFS 참고)

'논문을 학습한다'는 것은 신경망 학습이 아니라, 여기 적힌 연구 결과를
모델의 출발점(사전 믿음)으로 넣고, 실제 기록이 쌓이면 그 믿음을 고쳐 나가는
베이즈식 구조라는 뜻입니다.

부호 규칙: 'signed' 요인은 이미 '판단하려는 방향(롱/숏) 쪽으로 유리하면 +'가
되도록 계산되어 들어옵니다. 따라서 prior가 +면 "그 방향을 돕는다",
-면 "그 방향에 불리하다(역발상)"는 뜻입니다.
"""

REFS = {
    "rw": "랜덤워크 기준선: 표류가 없으면 +R 익절이 -1R 손절보다 먼저 닿을 확률은 1/(1+R) (도박사의 파산 문제)",
    "liu21": "Liu & Tsyvinski (2021), Risks and Returns of Cryptocurrency, Review of Financial Studies 34(6)",
    "moskowitz12": "Moskowitz, Ooi & Pedersen (2012), Time Series Momentum, Journal of Financial Economics",
    "shen22": "Shen, Urquhart & Wang (2022), Bitcoin intraday time-series momentum, Financial Review",
    "kitron26": "Kitron & Wengrowicz (2026), Short-horizon mean reversion in cryptocurrency markets, arXiv 2608.21888",
    "jegadeesh90": "Jegadeesh (1990), Evidence of Predictable Behavior of Security Returns, Journal of Finance (단기 반전)",
    "debondt85": "De Bondt & Thaler (1985), Does the Stock Market Overreact?, Journal of Finance (과잉반응)",
    "bis23": "Schmeling, Schrimpf & Todorov (2023), Crypto carry, BIS Working Paper 1087 (높은 캐리·펀딩 = 개인 쏠림 + 폭락 위험)",
    "he22": "He, Manela, Ross & von Wachter (2022), Fundamentals of Perpetual Futures (펀딩과 괴리)",
    "ofi": "Cont, Kukanov & Stoikov (2014), The Price Impact of Order Book Events; Bieganowski & Slepaczuk (2026) arXiv 2602.00776 (주문흐름 불균형)",
    "urquhart17": "Urquhart (2017), Price clustering in Bitcoin, Economics Letters 159 (라운드넘버 군집 = 기준점 효과)",
    "tk74": "Tversky & Kahneman (1974), Judgment under Uncertainty: Heuristics and Biases (기준점·가용성)",
    "kt79": "Kahneman & Tversky (1979), Prospect Theory (손실회피)",
    "thaler90": "Thaler & Johnson (1990), Gambling with the House Money and Trying to Break Even (본전 회복 심리)",
    "odean00": "Barber & Odean (2000), Trading Is Hazardous to Your Wealth, Journal of Finance (과잉매매)",
    "odean08": "Barber & Odean (2008), All That Glitters, Review of Financial Studies (관심 쏠림 매수)",
    "aysan19": "Aysan, Demir, Gozgor & Lau (2019), Effects of geopolitical risks on Bitcoin returns and volatility, RIBAF 47",
    "corbet20": "Corbet, Larkin, Lucey, Meegan & Yarovaya (2020), The impact of macroeconomic news on Bitcoin returns, European Journal of Finance",
    "imf22": "Adrian, Iyer & Qureshi (2022), Crypto Prices Move More in Sync With Stocks, IMF Blog / IMF WP 22/179",
    "fg": "공포·탐욕 지수 역발상 — 학술 근거는 약함(업계 분석 위주). 그래서 사전 믿음을 아주 작게 둠",
    "shen19": "Shen, Urquhart & Wang (2019), Does twitter predict Bitcoin?, Economics Letters (관심은 수익률보다 변동성·거래량을 예측)",
    "lopez18": "López de Prado (2018), Advances in Financial Machine Learning (3중 장벽 라벨, 퍼지 검증, 과최적화)",
    "bailey14": "Bailey, Borwein, López de Prado & Zhu (2014), Pseudo-Mathematics and Financial Charlatanism (백테스트 과최적화)",
    "kelly56": "Kelly (1956); MacLean, Thorp & Ziemba (2011) (분수 켈리 베팅)",
    "eross19": "Eross, McGroarty, Urquhart & Wolfe (2019), The intraday dynamics of bitcoin, RIBAF (시간대별 유동성)",
}

# key: (이름, signed?, prior, sd, 원리 설명, refs)
FACTORS = [
    # ---- 기준선
    ("ln_rr", "목표 손익비 (ln R)", False, -1.0, 0.25,
     "익절 목표가 멀수록 먼저 닿기 어려워요. 아무 정보가 없으면 확률은 1/(1+R)입니다.",
     ["rw"]),
    ("is_long", "롱 방향 기본 기울기", False, 0.0, 0.15,
     "같은 조건이면 롱이 나은지 숏이 나은지를 기록으로 배웁니다(장기 상승 표류 등).",
     []),
    # ---- 추세/모멘텀 (가격)
    ("tsmom", "4일 추세(시계열 모멘텀)", True, 0.06, 0.06,
     "최근 며칠 오른 자산은 조금 더 오르는 경향이 있어요. 암호화폐에서 특히 강하게 관찰됐어요.",
     ["liu21", "moskowitz12"]),
    ("trend1h", "1시간봉 추세 위치", True, 0.04, 0.05,
     "1시간봉 EMA50 위(아래)에서는 같은 방향 진입이 덜 흔들려요.",
     ["moskowitz12"]),
    ("intraday", "당일 흐름(일중 모멘텀)", True, 0.03, 0.05,
     "하루 안에서 먼저 나온 방향이 이어지는 경향이 있고, 거래량·변동성이 클 때 더 강해요.",
     ["shen22"]),
    ("breakout", "20시간 박스 안 위치/돌파", True, 0.02, 0.05,
     "박스 상단(하단)을 뚫은 쪽은 추세 연장 가능성이 조금 커요. 다만 15분 단위에선 효과가 작아요.",
     ["moskowitz12"]),
    # ---- 단기 반전 / 과잉반응
    ("rev15", "직전 15분봉 방향", True, -0.04, 0.05,
     "15분 단위에서는 직전 봉 반대로 되돌아가는 경향이 널리 관찰돼요. 특히 시장가 주문이 몰린 봉 뒤에 강하지만, 크기는 수수료보다 작아요.",
     ["kitron26", "jegadeesh90"]),
    ("move1h", "직전 1시간 급등락", True, -0.05, 0.06,
     "짧은 시간 크게 움직이면 사람들이 과잉반응한 경우가 많아 일부 되돌림이 와요. 쫓아 들어가는 자리는 불리해요.",
     ["debondt85", "jegadeesh90"]),
    ("rsi", "RSI 과열/과매도", True, -0.03, 0.05,
     "RSI가 한쪽으로 치우치면 단기 되돌림이 잦아요.",
     ["jegadeesh90"]),
    ("volspike", "거래량 급증 방향", True, 0.0, 0.05,
     "큰 거래량은 모멘텀을 키우기도(Shen 2022) 되돌림을 키우기도(Kitron 2026) 해서, 방향은 기록으로 정합니다.",
     ["shen22", "kitron26"]),
    ("round_ahead", "앞을 막는 라운드넘버", True, -0.04, 0.05,
     "비트코인 가격은 1000·500달러 같은 숫자에 몰려요(기준점 효과). 진입 방향 바로 앞의 큰 숫자는 저항이 되기 쉬워요.",
     ["urquhart17", "tk74"]),
    # ---- 파생상품 / 군중 쏠림
    ("funding", "펀딩비 쏠림", True, -0.06, 0.06,
     "펀딩비가 높다는 건 레버리지 개인 투자자가 한쪽에 몰렸다는 뜻이에요. 이런 쏠림은 폭락·강제청산 위험을 키워요.",
     ["bis23", "he22"]),
    ("oi_flow", "미결제약정 증가 방향", True, 0.03, 0.05,
     "가격과 같은 방향으로 미결제약정이 늘면 새 돈이 들어오는 움직임이라 이어질 가능성이 조금 커요.",
     ["he22"]),
    ("flush", "반대쪽 강제청산 소진", True, 0.05, 0.06,
     "가격이 급하게 움직이며 미결제약정이 크게 줄면 강제청산이 끝난 경우가 많아, 반대로 튀는 경향이 있어요.",
     ["debondt85", "bis23"]),
    ("taker", "시장가 매수/매도 우위", True, 0.02, 0.05,
     "주문흐름 불균형은 아주 짧은 시간 같은 방향을 예측하지만, 15분 이상에선 효과가 빨리 줄어요.",
     ["ofi", "kitron26"]),
    ("ls_crowd", "개인 롱숏 계정비 쏠림", True, -0.04, 0.05,
     "계정 수 기준 한쪽으로 쏠리면 반대 방향이 유리한 경우가 많아요(군중 역발상).",
     ["bis23", "odean08"]),
    # ---- 심리 지수
    ("fear_greed", "공포·탐욕 지수", True, -0.02, 0.03,
     "극단적 탐욕 때 롱, 극단적 공포 때 숏은 군중을 따라가는 거라 불리하다고 봐요. 다만 학술 근거는 약해서 아주 작게만 반영해요.",
     ["fg", "odean08"]),
    # ---- 거시
    ("dxy", "달러 인덱스 24시간 변화", True, 0.03, 0.04,
     "달러가 강해지면 위험자산인 비트코인에 불리한 경향이 있어요.",
     ["corbet20"]),
    ("nasdaq", "나스닥 선물 24시간 변화", True, 0.04, 0.04,
     "2020년 이후 비트코인은 미국 기술주와 같이 움직이는 경우가 많아요.",
     ["imf22"]),
    ("us10y", "미 10년물 금리 24시간 변화", True, 0.02, 0.04,
     "금리가 오르면 유동성이 줄어 위험자산에 불리한 경향이 있어요.",
     ["corbet20"]),
    ("event_near", "주요 미국 지표·FOMC 임박", False, -0.15, 0.10,
     "CPI·고용·FOMC 발표 앞뒤엔 위아래로 크게 흔들어 손절이 먼저 닿기 쉬워요.",
     ["corbet20"]),
    # ---- 뉴스 / 지정학
    ("news_tone", "최근 3시간 뉴스 논조", True, 0.03, 0.04,
     "뉴스 논조는 방향보다 변동성을 더 잘 예측해요. 그래서 방향 반영은 작게 둡니다.",
     ["shen19", "corbet20"]),
    ("news_shock", "충격 뉴스(전쟁·해킹·규제 등)", False, -0.08, 0.06,
     "지정학·해킹·규제 충격은 변동성을 크게 키워서 단타 손절을 자주 건드려요.",
     ["aysan19"]),
    # ---- 시장 상태
    ("atr_pct", "변동성 크기", False, 0.0, 0.05,
     "변동성이 크면 같은 거리에서도 결과가 빨리 나요. 유불리는 기록으로 배웁니다.",
     ["eross19"]),
    ("weekend", "주말", False, -0.03, 0.04,
     "주말엔 유동성이 얇아 가짜 움직임이 잦아요.",
     ["eross19"]),
    ("us_session", "미국 장 시간", False, 0.0, 0.04,
     "미국 장중엔 거래량이 많아 신호가 더 깔끔한지 기록으로 확인해요.",
     ["eross19"]),
    # ---- 손절 폭 (계획 후보마다 다름)
    ("stop_atr", "손절 폭 (변동성 대비)", False, 0.0, 0.12,
     "손절을 너무 붙이면 잡음에 걸리고 수수료 비중이 커지며, 너무 넓으면 정해진 시간 안에 결과가 잘 안 나요. 어느 폭이 나은지 기록으로 배워요.",
     ["lopez18"]),
]

FACTOR_KEYS = [f[0] for f in FACTORS]
FACTOR_INFO = {f[0]: {"name": f[1], "signed": f[2], "prior": f[3], "sd": f[4],
                      "why": f[5], "refs": f[6]} for f in FACTORS}
INTERCEPT_PRIOR = 0.0
INTERCEPT_SD = 0.3


# ---------------------------------------------------------------- 뉴스 단어 사전
# (단어, 방향 점수) 방향: +면 비트코인에 우호, -면 비우호
NEWS_LEXICON = [
    ("etf inflow", 2), ("inflows", 1), ("approval", 2), ("approves", 2), ("approved", 2),
    ("rate cut", 2), ("cuts rates", 2), ("dovish", 1), ("stimulus", 1), ("easing", 1),
    ("adopt", 1), ("reserve", 1), ("buys bitcoin", 2), ("accumulat", 1), ("record high", 1),
    ("all-time high", 1), ("rally", 1), ("surge", 1), ("bullish", 1), ("ceasefire", 1),
    ("peace", 1), ("truce", 1), ("soft landing", 1), ("cooler", 1), ("cools", 1),
    ("etf outflow", -2), ("outflows", -1), ("rate hike", -2), ("hikes rates", -2),
    ("hawkish", -1), ("hotter", -1), ("sticky inflation", -1), ("crackdown", -2),
    ("ban", -2), ("lawsuit", -1), ("sues", -1), ("charges", -1), ("hack", -2),
    ("exploit", -2), ("stolen", -2), ("bankrupt", -2), ("insolven", -2), ("liquidation", -1),
    ("sell-off", -1), ("selloff", -1), ("plunge", -1), ("crash", -2), ("bearish", -1),
    ("tariff", -1), ("sanction", -1), ("recession", -1), ("default", -1), ("downgrade", -1),
    ("war", -1), ("missile", -2), ("strike", -1), ("invasion", -2), ("attack", -1),
    ("mt. gox", -1), ("mt gox", -1), ("dump", -1), ("delist", -1), ("probe", -1),
]
# 충격 단어: 방향과 별개로 변동성 위험
SHOCK_WORDS = ["war", "missile", "invasion", "nuclear", "attack", "hack", "exploit",
               "stolen", "emergency", "ban", "crackdown", "bankrupt", "insolven",
               "default", "sanction", "coup", "assassinat", "martial law", "halt",
               "depeg", "flash crash"]
