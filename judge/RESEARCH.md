# 근거 정리

프로그램이 쓰는 요인마다, 어떤 연구에서 왔는지와 출발 값(사전 믿음)을 적었어요.
출발 값은 '그 요인이 표준 크기(1)만큼 유리할 때 로그오즈가 얼마나 오르는가'이고, 불확실성(sd)이 클수록 기록에 따라 많이 움직여요.

## 핵심 결론

1. **기준선은 동전 던지기예요.** 아무 정보가 없으면 +R 익절이 -1R 손절보다 먼저 닿을 확률은 1/(1+R)이에요. 모든 판단은 이 기준선보다 얼마나 나은지로 설명해요.
2. **추세는 며칠 단위에서 이어지고, 아주 짧은 움직임은 되돌아오는 경향**이 있어요 (Liu·Tsyvinski 2021, Shen 외 2022 / Jegadeesh 1990, Kitron·Wengrowicz 2026).
3. **15분 단위 우위는 수수료보다 작을 수 있어요.** Kitron·Wengrowicz(2026)는 15분 반전이 실재하지만 거래당 약 1.3bp라 비용을 넘기 어렵다고 보고했어요. 그래서 이 프로그램은 '거르기'와 '크기 관리'에 무게를 둬요.
4. **레버리지 쏠림은 위험 신호예요.** 높은 펀딩·캐리는 개인 투자자의 레버리지 쏠림과 이후 폭락 위험과 연결돼요 (BIS 2023, He 외 2022).
5. **사람의 편향이 손실을 키워요.** 손실 뒤 본전 심리(Kahneman·Tversky 1979, Thaler·Johnson 1990), 과잉매매(Barber·Odean 2000), 눈에 띄는 움직임 추격(Barber·Odean 2008)을 매번 점검해요.
6. **백테스트는 쉽게 속여요.** 결과 채점(3중 장벽)과 시간 순 검증, 겹친 표본 가중치 낮추기는 López de Prado(2018), Bailey 외(2014)를 따랐어요.

## 요인별

| 요인 | 출발 값 | 불확실성 | 이유 | 출처 |
|---|---|---|---|---|
| 목표 손익비 (ln R) | -1.00 | 0.25 | 익절 목표가 멀수록 먼저 닿기 어려워요. 아무 정보가 없으면 확률은 1/(1+R)입니다. | rw |
| 롱 방향 기본 기울기 | +0.00 | 0.15 | 같은 조건이면 롱이 나은지 숏이 나은지를 기록으로 배웁니다(장기 상승 표류 등). |  |
| 4일 추세(시계열 모멘텀) | +0.06 | 0.06 | 최근 며칠 오른 자산은 조금 더 오르는 경향이 있어요. 암호화폐에서 특히 강하게 관찰됐어요. | liu21, moskowitz12 |
| 1시간봉 추세 위치 | +0.04 | 0.05 | 1시간봉 EMA50 위(아래)에서는 같은 방향 진입이 덜 흔들려요. | moskowitz12 |
| 당일 흐름(일중 모멘텀) | +0.03 | 0.05 | 하루 안에서 먼저 나온 방향이 이어지는 경향이 있고, 거래량·변동성이 클 때 더 강해요. | shen22 |
| 20시간 박스 안 위치/돌파 | +0.02 | 0.05 | 박스 상단(하단)을 뚫은 쪽은 추세 연장 가능성이 조금 커요. 다만 15분 단위에선 효과가 작아요. | moskowitz12 |
| 직전 15분봉 방향 | -0.04 | 0.05 | 15분 단위에서는 직전 봉 반대로 되돌아가는 경향이 널리 관찰돼요. 특히 시장가 주문이 몰린 봉 뒤에 강하지만, 크기는 수수료보다 작아요. | kitron26, jegadeesh90 |
| 직전 1시간 급등락 | -0.05 | 0.06 | 짧은 시간 크게 움직이면 사람들이 과잉반응한 경우가 많아 일부 되돌림이 와요. 쫓아 들어가는 자리는 불리해요. | debondt85, jegadeesh90 |
| RSI 과열/과매도 | -0.03 | 0.05 | RSI가 한쪽으로 치우치면 단기 되돌림이 잦아요. | jegadeesh90 |
| 거래량 급증 방향 | +0.00 | 0.05 | 큰 거래량은 모멘텀을 키우기도(Shen 2022) 되돌림을 키우기도(Kitron 2026) 해서, 방향은 기록으로 정합니다. | shen22, kitron26 |
| 앞을 막는 라운드넘버 | -0.04 | 0.05 | 비트코인 가격은 1000·500달러 같은 숫자에 몰려요(기준점 효과). 진입 방향 바로 앞의 큰 숫자는 저항이 되기 쉬워요. | urquhart17, tk74 |
| 펀딩비 쏠림 | -0.06 | 0.06 | 펀딩비가 높다는 건 레버리지 개인 투자자가 한쪽에 몰렸다는 뜻이에요. 이런 쏠림은 폭락·강제청산 위험을 키워요. | bis23, he22 |
| 미결제약정 증가 방향 | +0.03 | 0.05 | 가격과 같은 방향으로 미결제약정이 늘면 새 돈이 들어오는 움직임이라 이어질 가능성이 조금 커요. | he22 |
| 반대쪽 강제청산 소진 | +0.05 | 0.06 | 가격이 급하게 움직이며 미결제약정이 크게 줄면 강제청산이 끝난 경우가 많아, 반대로 튀는 경향이 있어요. | debondt85, bis23 |
| 시장가 매수/매도 우위 | +0.02 | 0.05 | 주문흐름 불균형은 아주 짧은 시간 같은 방향을 예측하지만, 15분 이상에선 효과가 빨리 줄어요. | ofi, kitron26 |
| 개인 롱숏 계정비 쏠림 | -0.04 | 0.05 | 계정 수 기준 한쪽으로 쏠리면 반대 방향이 유리한 경우가 많아요(군중 역발상). | bis23, odean08 |
| 공포·탐욕 지수 | -0.02 | 0.03 | 극단적 탐욕 때 롱, 극단적 공포 때 숏은 군중을 따라가는 거라 불리하다고 봐요. 다만 학술 근거는 약해서 아주 작게만 반영해요. | fg, odean08 |
| 달러 인덱스 24시간 변화 | +0.03 | 0.04 | 달러가 강해지면 위험자산인 비트코인에 불리한 경향이 있어요. | corbet20 |
| 나스닥 선물 24시간 변화 | +0.04 | 0.04 | 2020년 이후 비트코인은 미국 기술주와 같이 움직이는 경우가 많아요. | imf22 |
| 미 10년물 금리 24시간 변화 | +0.02 | 0.04 | 금리가 오르면 유동성이 줄어 위험자산에 불리한 경향이 있어요. | corbet20 |
| 주요 미국 지표·FOMC 임박 | -0.15 | 0.10 | CPI·고용·FOMC 발표 앞뒤엔 위아래로 크게 흔들어 손절이 먼저 닿기 쉬워요. | corbet20 |
| 최근 3시간 뉴스 논조 | +0.03 | 0.04 | 뉴스 논조는 방향보다 변동성을 더 잘 예측해요. 그래서 방향 반영은 작게 둡니다. | shen19, corbet20 |
| 충격 뉴스(전쟁·해킹·규제 등) | -0.08 | 0.06 | 지정학·해킹·규제 충격은 변동성을 크게 키워서 단타 손절을 자주 건드려요. | aysan19 |
| 변동성 크기 | +0.00 | 0.05 | 변동성이 크면 같은 거리에서도 결과가 빨리 나요. 유불리는 기록으로 배웁니다. | eross19 |
| 주말 | -0.03 | 0.04 | 주말엔 유동성이 얇아 가짜 움직임이 잦아요. | eross19 |
| 미국 장 시간 | +0.00 | 0.04 | 미국 장중엔 거래량이 많아 신호가 더 깔끔한지 기록으로 확인해요. | eross19 |

## 문헌

- **rw**: 랜덤워크 기준선: 표류가 없으면 +R 익절이 -1R 손절보다 먼저 닿을 확률은 1/(1+R) (도박사의 파산 문제)
- **liu21**: Liu & Tsyvinski (2021), Risks and Returns of Cryptocurrency, Review of Financial Studies 34(6)
- **moskowitz12**: Moskowitz, Ooi & Pedersen (2012), Time Series Momentum, Journal of Financial Economics
- **shen22**: Shen, Urquhart & Wang (2022), Bitcoin intraday time-series momentum, Financial Review
- **kitron26**: Kitron & Wengrowicz (2026), Short-horizon mean reversion in cryptocurrency markets, arXiv 2608.21888
- **jegadeesh90**: Jegadeesh (1990), Evidence of Predictable Behavior of Security Returns, Journal of Finance (단기 반전)
- **debondt85**: De Bondt & Thaler (1985), Does the Stock Market Overreact?, Journal of Finance (과잉반응)
- **bis23**: Schmeling, Schrimpf & Todorov (2023), Crypto carry, BIS Working Paper 1087 (높은 캐리·펀딩 = 개인 쏠림 + 폭락 위험)
- **he22**: He, Manela, Ross & von Wachter (2022), Fundamentals of Perpetual Futures (펀딩과 괴리)
- **ofi**: Cont, Kukanov & Stoikov (2014), The Price Impact of Order Book Events; Bieganowski & Slepaczuk (2026) arXiv 2602.00776 (주문흐름 불균형)
- **urquhart17**: Urquhart (2017), Price clustering in Bitcoin, Economics Letters 159 (라운드넘버 군집 = 기준점 효과)
- **tk74**: Tversky & Kahneman (1974), Judgment under Uncertainty: Heuristics and Biases (기준점·가용성)
- **kt79**: Kahneman & Tversky (1979), Prospect Theory (손실회피)
- **thaler90**: Thaler & Johnson (1990), Gambling with the House Money and Trying to Break Even (본전 회복 심리)
- **odean00**: Barber & Odean (2000), Trading Is Hazardous to Your Wealth, Journal of Finance (과잉매매)
- **odean08**: Barber & Odean (2008), All That Glitters, Review of Financial Studies (관심 쏠림 매수)
- **aysan19**: Aysan, Demir, Gozgor & Lau (2019), Effects of geopolitical risks on Bitcoin returns and volatility, RIBAF 47
- **corbet20**: Corbet, Larkin, Lucey, Meegan & Yarovaya (2020), The impact of macroeconomic news on Bitcoin returns, European Journal of Finance
- **imf22**: Adrian, Iyer & Qureshi (2022), Crypto Prices Move More in Sync With Stocks, IMF Blog / IMF WP 22/179
- **fg**: 공포·탐욕 지수 역발상 — 학술 근거는 약함(업계 분석 위주). 그래서 사전 믿음을 아주 작게 둠
- **shen19**: Shen, Urquhart & Wang (2019), Does twitter predict Bitcoin?, Economics Letters (관심은 수익률보다 변동성·거래량을 예측)
- **lopez18**: López de Prado (2018), Advances in Financial Machine Learning (3중 장벽 라벨, 퍼지 검증, 과최적화)
- **bailey14**: Bailey, Borwein, López de Prado & Zhu (2014), Pseudo-Mathematics and Financial Charlatanism (백테스트 과최적화)
- **kelly56**: Kelly (1956); MacLean, Thorp & Ziemba (2011) (분수 켈리 베팅)
- **eross19**: Eross, McGroarty, Urquhart & Wolfe (2019), The intraday dynamics of bitcoin, RIBAF (시간대별 유동성)

## 심리학이 들어간 곳

- 요인: 라운드넘버(기준점 효과, Tversky·Kahneman 1974; Urquhart 2017), 급등락 뒤 되돌림(과잉반응, De Bondt·Thaler 1985), 공포·탐욕과 롱숏 쏠림(군중 심리).
- 사용자 점검: 연속 손실 2번 이상이면 권장 크기 절반, 큰 수익 뒤 과신 경고, 24시간 3번 이상 진입 시 과잉매매 경고, 급등 추격 경고, 군중과 같은 방향 경고, 지표 발표 임박 경고.
- 알림 상한: 하루 4번, 같은 방향 60분 재알림 금지 — 알림 자체가 과잉매매를 부르지 않게.
