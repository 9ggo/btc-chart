#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""BTC 단타 판단 보조 — 실행 명령

  python3 judge.py bootstrap [--days 365]   과거 데이터로 기록을 만들고 첫 학습 (처음 한 번)
  python3 judge.py run [--open]             15분마다 판단 + 판단 페이지(http://localhost:8765) 켜기 (계속 실행)
  python3 judge.py web [--open]             판단 페이지만 켜기 (판단은 run이 하고 있을 때)
  python3 judge.py stop                     켜져 있는 run 멈추기
  python3 judge.py update                   새 버전 바로 받기 (run은 30분마다 스스로 확인)
  python3 judge.py now [--email]            지금 상황을 양방향 모두 설명 (알림 기준과 무관)
  python3 judge.py once [--dry]             판단 한 번만 (메일 조건 맞으면 보냄, --dry면 안 보냄)
  python3 judge.py retrain                  지금 바로 재학습
  python3 judge.py report [--email]         성적표 (확률이 맞았는지, 요인 가중치 변화)
  python3 judge.py mark ID took|skip        알림에 실제로 들어갔는지 표시
  python3 judge.py mark ID r 1.2            실제 결과(R 배수) 기록
  python3 judge.py test-mail                메일 설정 확인

주문은 절대 내지 않아요. 판단과 기록만 해요. 메일은 config.json의 email_alerts를 true로 하면 켜져요.
"""
import os
import sys
import time
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from btcjudge import engine as E
from btcjudge.store import Store  # noqa: E402
from btcjudge.notify import make_notifier, send_mail, configured
from btcjudge.features import M15


def opt(name, default=None, cast=str):
    if name in sys.argv:
        k = sys.argv.index(name)
        if k + 1 < len(sys.argv):
            return cast(sys.argv[k + 1])
    return default


def db_path(cfg):
    return cfg["db"] if os.path.isabs(cfg["db"]) else os.path.join(E.HERE, cfg["db"])


def open_store(cfg):
    return Store(db_path(cfg))


def open_browser(cfg):
    import webbrowser
    import threading
    url = f"http://localhost:{cfg.get('web_port', 8765)}"
    threading.Timer(2.0, lambda: webbrowser.open(url)).start()


def cmd_bootstrap(cfg, st):
    days = opt("--days", 365, int)
    if "--if-needed" in sys.argv and st.current_model() is not None and st.get("schema") == E.SCHEMA:
        print("이미 과거 기록으로 학습돼 있어서 건너뛰어요. (다시 하려면 --if-needed 없이 실행)")
        return
    t0 = time.time()
    mk = E.fetch_history(days)
    print(f"과거 판단 재현 중 (1시간마다 롱·숏 각각, 결과는 이후 {cfg['horizon_bars']//4}시간 안에 채점)...", flush=True)
    rows = E.build_samples(mk, cfg, src="boot", hourly=True)
    st.delete_src("boot")                              # 예전 방식으로 만든 과거 표본은 지우고 새로
    first_live = st.db.execute("SELECT MIN(t) FROM samples WHERE src='live'").fetchone()[0]
    if first_live:
        rows = [r for r in rows if r["t"] < first_live]   # 실시간 기록과 겹치지 않게
    st.add_samples(rows)
    tot, lab = st.count()
    wins = sum(r["label"] for r in rows)
    print(f"과거 표본 {len(rows):,}건 저장 (익절1 먼저 닿음 {wins/len(rows)*100:.1f}%) · 전체 기록 {tot:,}건"
          f" · {time.time()-t0:.0f}초", flush=True)
    st.put("schema", E.SCHEMA)
    E.retrain(st, cfg, first=True)


def cmd_run(cfg, st):
    from btcjudge import web
    mail_on = bool(cfg.get("email_alerts")) and configured()
    notify = make_notifier(send=mail_on)
    from btcjudge import update
    srv = web.start(db_path(cfg), cfg)
    if srv is None and "--restarted" in sys.argv:      # 업데이트 뒤 다시 켜질 때: 이전 것이 포트를 놓을 때까지 기다림
        for _ in range(30):
            time.sleep(1)
            srv = web.start(db_path(cfg), cfg)
            if srv:
                break
    if "--open" in sys.argv:
        open_browser(cfg)
    if srv is None:
        print("판단 프로그램이 이미 켜져 있는 것 같아요. 하나만 돌면 돼요.", flush=True)
        time.sleep(3)
        return
    with open(os.path.join(E.HERE, "run.pid"), "w") as f:
        f.write(str(os.getpid()))
    print(f"판단 프로그램 버전: {update.local_version() or '?'} (자동 업데이트 "
          + ("켜짐" if cfg.get("auto_update", True) else "꺼짐") + ")", flush=True)
    print("메일 알림: " + ("켜짐" if mail_on else "꺼짐 (판단은 페이지에서 보세요)"), flush=True)

    def try_update():
        try:
            if update.check(cfg):
                srv.shutdown()
                srv.server_close()
                update.restart()
        except Exception as ex:  # noqa
            print(f"[업데이트 확인 실패] {str(ex)[:150]}", flush=True)
    try_update()
    last_upd = time.time()
    if st.get("schema") != E.SCHEMA:
        print("계산 방식이 바뀌어 과거 1년 표본을 다시 만들고 학습해요. 몇 분 걸려요...", flush=True)
        try:
            cmd_bootstrap(cfg, st)
        except Exception as ex:  # noqa
            print(f"[다시 학습 실패] {str(ex)[:150]} — 다음에 켤 때 다시 시도해요.", flush=True)
    if st.current_model() is None:
        print("※ 아직 학습 전이에요. 먼저 judge.py bootstrap 을 한 번 돌리면 판단이 훨씬 나아져요.", flush=True)
    print("15분봉 마감마다 판단합니다. 주문은 내지 않아요. (중지: Ctrl+C)", flush=True)
    last_week = st.get("last_weekly")
    while True:
        try:
            E.cycle(st, cfg, notify)
        except Exception as ex:  # noqa
            msg = f"{datetime.now(E.KST):%m/%d %H:%M} 데이터를 받지 못했어요: {str(ex)[:160]}"
            print(msg, flush=True)
            st.put("latest_error", msg + " (인터넷 연결을 확인해 주세요. 다음 15분봉에 다시 시도해요.)")
        try:
            E.maybe_retrain(st, cfg, notify)
        except Exception as ex:  # noqa
            print(f"[재학습 오류] {ex}", flush=True)
        now = datetime.now(E.KST)
        wk = now.strftime("%G-%V")
        if mail_on and cfg["weekly_report"] and now.weekday() == 6 and now.hour >= 21 and last_week != wk:
            from btcjudge.explain import report_text
            notify("[BTC 판단] 주간 성적표", report_text(st, cfg))
            st.put("last_weekly", wk)
            last_week = wk
        if time.time() - last_upd > 30 * 60:      # 30분마다 새 버전 확인
            last_upd = time.time()
            try_update()
        # 다음 15분봉 마감(+25초)까지 20초마다 현재가로 계획·확률만 다시 계산
        nxt = (int(time.time() * 1000) // M15 + 1) * M15 + 25000
        while True:
            wait = nxt / 1000 - time.time()
            if wait <= 0:
                break
            time.sleep(min(20, wait))
            if nxt / 1000 - time.time() > 20:
                try:
                    E.cycle(st, cfg, None, live=True)
                except Exception as ex:  # noqa
                    print(f"{datetime.now(E.KST):%H:%M:%S} [현재가 갱신 실패] {str(ex)[:120]}", flush=True)


def cmd_stop():
    pidf = os.path.join(E.HERE, "run.pid")
    if not os.path.exists(pidf):
        print("켜져 있는 기록이 없어요.")
        return
    pid = int(open(pidf).read().strip() or 0)
    if os.name == "nt":
        os.system(f"taskkill /PID {pid} /F >nul 2>nul")
    else:
        import signal
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    os.remove(pidf)
    print("멈췄어요.")


def cmd_web(cfg):
    from btcjudge import web
    if "--open" in sys.argv:
        open_browser(cfg)
    web.start(db_path(cfg), cfg, block=True)


def cmd_once(cfg, st, force):
    dry = force or "--dry" in sys.argv
    notify = make_notifier(print_too=False, send=bool(cfg.get("email_alerts")))
    out = E.cycle(st, cfg, notify, dry=dry, force_explain=force)
    if out.get("body"):
        print("\n" + out["body"])
        if force and "--email" in sys.argv:
            send_mail(out["subject"], out["body"])
            print("[메일 보냄]")
    elif not out.get("res"):
        print("지금은 구조상 계획을 세울 수 없는 자리예요 (손절 거리가 너무 멀거나 가까움).")


def cmd_mark(st):
    if len(sys.argv) < 4:
        print("사용법: python3 judge.py mark ID took|skip  또는  mark ID r 1.2")
        return
    sid = int(sys.argv[2])
    what = sys.argv[3]
    if what in ("took", "skip"):
        st.mark(sid, took=what)
    elif what == "r" and len(sys.argv) > 4:
        st.mark(sid, took="took", my_r=float(sys.argv[4]))
    else:
        print("took, skip, r 중 하나를 써 주세요.")
        return
    print(f"기록 {sid}번에 남겼어요.")


def setup_log():
    """--log 파일 (또는 창 없이 pythonw로 실행될 때) 출력 기록"""
    path = opt("--log")
    if path is None and sys.stdout is None:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "btc_judge.log")
    if path:
        f = open(path, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = f


def main():
    setup_log()
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cfg = E.load_cfg()
    st = open_store(cfg)
    c = sys.argv[1]
    if c == "bootstrap":
        cmd_bootstrap(cfg, st)
    elif c == "run":
        cmd_run(cfg, st)
    elif c == "web":
        cmd_web(cfg)
    elif c == "stop":
        cmd_stop()
    elif c == "update":
        from btcjudge import update
        v = update.check(cfg, verbose=False)
        print(f"새 버전 {v}을(를) 받았어요. 켜져 있는 프로그램은 30분 안에 스스로 바꿔요." if v
              else f"이미 최신이에요 ({update.local_version() or '?'}).")
    elif c == "once":
        cmd_once(cfg, st, force=False)
    elif c == "now":
        cmd_once(cfg, st, force=True)
    elif c == "retrain":
        E.retrain(st, cfg, first=st.current_model() is None)
    elif c == "report":
        from btcjudge.explain import report_text
        body = report_text(st, cfg)
        print(body)
        if "--email" in sys.argv:
            send_mail("[BTC 판단] 성적표", body)
            print("[메일 보냄]")
    elif c == "mark":
        cmd_mark(st)
    elif c == "test-mail":
        send_mail("[BTC 판단] 메일 테스트", "메일 설정이 잘 됐어요.")
        print("보냈어요. 받은편지함을 확인해 주세요.")
    else:
        print(__doc__)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n멈췄어요.")
    except (OSError, RuntimeError) as e:
        print(f"데이터나 메일 서버에 연결하지 못했어요: {e}")
        sys.exit(1)
