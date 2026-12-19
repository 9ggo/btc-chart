# -*- coding: utf-8 -*-
"""judge/ 파일을 고친 뒤 실행: manifest.json(버전·파일 목록·sha256)을 다시 만듦.
PC의 btc_judge(judge.py run)가 30분마다 이 목록을 보고 스스로 업데이트함.
  python3 judge/make_manifest.py            (버전은 오늘 날짜.번호로 자동)
"""
import datetime
import hashlib
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = os.path.join(ROOT, "judge")
SKIP = {"manifest.json", "make_manifest.py", "config.json", "VERSION"}
files = []
for base, dirs, names in os.walk(J):
    dirs[:] = sorted(d for d in dirs if d != "__pycache__")
    for n in sorted(names):
        if n in SKIP or n.endswith((".db", ".log", ".pyc", ".pid")):
            continue
        full = os.path.join(base, n)
        rel = os.path.relpath(full, J).replace(os.sep, "/")
        files.append((rel, "judge/" + rel, full))
files.append(("collector/journal-collector.js", "collector/journal-collector.js",
              os.path.join(ROOT, "collector", "journal-collector.js")))
out = []
for path, src, full in files:
    with open(full, "rb") as f:
        out.append({"path": path, "src": src, "sha256": hashlib.sha256(f.read()).hexdigest()})
mp = os.path.join(J, "manifest.json")
old = {}
if os.path.exists(mp):
    with open(mp, encoding="utf-8") as f:
        old = json.load(f)
if old.get("files") == out:
    print("바뀐 파일이 없어 버전을 그대로 둬요:", old.get("version"))
else:
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime("%Y.%m.%d")
    ov = str(old.get("version", ""))
    n = int(ov.rsplit(".", 1)[1]) + 1 if ov.startswith(today + ".") else 1
    ver = f"{today}.{n}"
    with open(mp, "w", encoding="utf-8") as f:
        json.dump({"version": ver, "files": out}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(J, "VERSION"), "w", encoding="utf-8") as f:
        f.write(ver)
    print("새 버전:", ver, f"({len(out)}개 파일)")
