# -*- coding: utf-8 -*-
"""자동 업데이트: btc-chart 저장소(github.com/9ggo/btc-chart)의 judge/manifest.json을 보고
새 버전이면 파일을 받아 바꾼 뒤 프로그램을 다시 켬.

- 받는 곳은 정해진 저장소 한 곳뿐 (config.json의 update_url로만 바꿀 수 있음)
- 파일마다 sha256을 확인하고, 하나라도 틀리면 아무것도 바꾸지 않음
- config.json, judge.db(기록), 로그는 절대 건드리지 않음
"""
import hashlib
import json
import os
import subprocess
import sys
import time

from . import data as D

RAW = "https://raw.githubusercontent.com/9ggo/btc-chart/main/"
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = {"config.json", "judge.db", "btc_judge.log", "run.pid", "VERSION"}


def local_version():
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _safe(path):
    p = path.replace("\\", "/")
    return (p and not p.startswith("/") and ".." not in p.split("/") and ":" not in p
            and p not in KEEP and not p.endswith((".db", ".log")))


def check(cfg, verbose=True):
    """새 버전을 받아 적용했으면 새 버전 문자열, 아니면 None"""
    if not cfg.get("auto_update", True):
        return None
    base = (cfg.get("update_url") or RAW).rstrip("/") + "/"
    man = D.http(base + "judge/manifest.json", timeout=20, retries=2)
    ver = str(man.get("version", ""))
    if not ver or ver == local_version():
        return None
    got = {}
    for f in man.get("files", []):
        path, src, sha = f["path"], f["src"], f["sha256"]
        if not _safe(path) or not _safe(src):
            raise RuntimeError(f"허용되지 않는 경로: {path}")
        b = D.http(base + src, timeout=30, retries=2, raw=True)
        if hashlib.sha256(b).hexdigest() != sha:
            raise RuntimeError(f"내려받은 파일이 목록과 달라요: {src}")
        got[path] = b
    for path, b in got.items():
        full = os.path.join(HERE, *path.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        tmp = full + ".new"
        with open(tmp, "wb") as fh:
            fh.write(b)
        os.replace(tmp, full)
    with open(os.path.join(HERE, "VERSION"), "w", encoding="utf-8") as fh:
        fh.write(ver)
    if verbose:
        print(f"[업데이트] {local_version() or '?'} 받음 ({len(got)}개 파일). 다시 켭니다.", flush=True)
    return ver


def restart():
    """같은 명령으로 새 프로세스를 띄우고 지금 것은 끝냄"""
    args = [a for a in sys.argv if a != "--restarted"]
    cmd = [sys.executable, os.path.abspath(args[0])] + args[1:] + ["--restarted"]
    kw = {"cwd": HERE, "close_fds": True}
    if os.name == "nt":
        kw["creationflags"] = 0x00000008 | 0x00000200   # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw["start_new_session"] = True
    subprocess.Popen(cmd, **kw)
    time.sleep(0.5)
    os._exit(0)
