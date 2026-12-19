# -*- coding: utf-8 -*-
"""기록 저장소 (sqlite, 파일 하나: judge.db)"""
import json
import sqlite3
import time

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  t INTEGER NOT NULL,           -- 판단 시각(15분봉 마감, ms)
  side TEXT NOT NULL,
  src TEXT NOT NULL,            -- boot(과거 재현) / live(실시간)
  feats TEXT NOT NULL,
  plan TEXT NOT NULL,
  p REAL, ev REAL,
  model_ver INTEGER,
  alerted INTEGER DEFAULT 0,
  label INTEGER,                -- 1 익절1 먼저, 0 아님, -1 채점 불가
  r_net REAL, bars INTEGER,
  took TEXT,                    -- 사용자가 남긴 표시: took/skip
  my_r REAL,                    -- 사용자가 남긴 실제 결과(R)
  UNIQUE(t, side, src)
);
CREATE INDEX IF NOT EXISTS ix_samples_t ON samples(t);
CREATE TABLE IF NOT EXISTS models(
  ver INTEGER PRIMARY KEY AUTOINCREMENT,
  created INTEGER, weights TEXT, metrics TEXT, ev_min REAL,
  accepted INTEGER, note TEXT
);
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT);
"""


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path, timeout=30)
        self.db.executescript(SCHEMA)
        self.db.commit()

    # -------------------------------------------------------- kv
    def get(self, k, default=None):
        r = self.db.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()
        return json.loads(r[0]) if r else default

    def put(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO kv VALUES(?,?)", (k, json.dumps(v)))
        self.db.commit()

    # -------------------------------------------------------- samples
    def add_samples(self, rows):
        """rows: dict(t, side, src, feats, plan, p, ev, model_ver, alerted, label, r_net, bars)"""
        self.db.executemany(
            "INSERT OR IGNORE INTO samples(t,side,src,feats,plan,p,ev,model_ver,alerted,label,r_net,bars)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            [(r["t"], r["side"], r["src"], json.dumps(r["feats"]), json.dumps(r["plan"]),
              r.get("p"), r.get("ev"), r.get("model_ver"), r.get("alerted", 0),
              r.get("label"), r.get("r_net"), r.get("bars")) for r in rows])
        self.db.commit()

    def sample_id(self, t, side, src="live"):
        r = self.db.execute("SELECT id FROM samples WHERE t=? AND side=? AND src=?", (t, side, src)).fetchone()
        return r[0] if r else None

    def set_alerted(self, sid, level=1):
        """1 = 알림(기준 통과), 2 = 가벼운 진입 후보(크기 절반)"""
        self.db.execute("UPDATE samples SET alerted=? WHERE id=?", (level, sid))
        self.db.commit()

    def pending(self, src="live"):
        return [dict(id=r[0], t=r[1], side=r[2], plan=json.loads(r[3])) for r in self.db.execute(
            "SELECT id,t,side,plan FROM samples WHERE src LIKE ? AND label IS NULL ORDER BY t", (src + "%",))]

    def set_label(self, sid, label, r_net, bars):
        self.db.execute("UPDATE samples SET label=?, r_net=?, bars=? WHERE id=?", (label, r_net, bars, sid))

    def commit(self):
        self.db.commit()

    def labeled(self, since=None, hourly_only=True, limit=None):
        q = "SELECT t,side,src,feats,plan,label,r_net,alerted,p FROM samples WHERE label IN (0,1)"
        args = []
        if since:
            q += " AND t>=?"
            args.append(since)
        if hourly_only:
            q += " AND (t % 3600000)=0"
        if limit:
            q = f"SELECT * FROM ({q} ORDER BY t DESC LIMIT {int(limit)}) ORDER BY t"
        else:
            q += " ORDER BY t"
        out = []
        for t, side, src, fe, pl, lab, rn, al, p in self.db.execute(q, args):
            out.append({"t": t, "side": side, "src": src, "feats": json.loads(fe),
                        "plan": json.loads(pl), "label": lab, "r_net": rn, "alerted": al, "p": p})
        return out

    def alerts(self, since=None, level=1):
        """level=1: 알림만, level=0: 알림 + 가벼운 진입 후보"""
        q = ("SELECT id,t,side,p,ev,label,r_net,took,my_r,plan,alerted FROM samples WHERE "
             + ("alerted=1" if level == 1 else "alerted>=1") + " AND src='live'")
        args = []
        if since:
            q += " AND t>=?"
            args.append(since)
        q += " ORDER BY t"
        return [dict(id=r[0], t=r[1], side=r[2], p=r[3], ev=r[4], label=r[5], r_net=r[6],
                     took=r[7], my_r=r[8], plan=json.loads(r[9]), level=r[10]) for r in self.db.execute(q, args)]

    def delete_src(self, prefix):
        self.db.execute("DELETE FROM samples WHERE src LIKE ?", (prefix + "%",))
        self.db.commit()

    def recent(self, n=40):
        """최근 실시간 판단: 봉마다 기대값이 높은 쪽 하나씩"""
        rows = self.db.execute(
            "SELECT id,t,side,p,ev,label,r_net,alerted,took,my_r,plan FROM samples WHERE src='live'"
            " ORDER BY t DESC, ev DESC LIMIT ?", (n * 2,)).fetchall()
        out, seen = [], set()
        for r in rows:
            if r[1] in seen:
                continue
            seen.add(r[1])
            out.append(dict(id=r[0], t=r[1], side=r[2], p=r[3], ev=r[4], label=r[5], r_net=r[6],
                            alerted=r[7], took=r[8], my_r=r[9], plan=json.loads(r[10])))
        return out[:n]

    def mark(self, sid, took=None, my_r=None):
        if took is not None:
            self.db.execute("UPDATE samples SET took=? WHERE id=?", (took, sid))
        if my_r is not None:
            self.db.execute("UPDATE samples SET my_r=? WHERE id=?", (my_r, sid))
        self.db.commit()

    def count(self, src=None):
        q = "SELECT COUNT(*), SUM(label IN (0,1)) FROM samples"
        if src:
            q += " WHERE src=?"
            return self.db.execute(q, (src,)).fetchone()
        return self.db.execute(q).fetchone()

    # -------------------------------------------------------- models
    def save_model(self, weights, metrics, ev_min, accepted, note):
        cur = self.db.execute(
            "INSERT INTO models(created,weights,metrics,ev_min,accepted,note) VALUES(?,?,?,?,?,?)",
            (int(time.time() * 1000), json.dumps(weights), json.dumps(metrics), ev_min,
             1 if accepted else 0, note))
        self.db.commit()
        return cur.lastrowid

    def current_model(self):
        r = self.db.execute("SELECT ver,weights,metrics,ev_min,created FROM models WHERE accepted=1"
                            " ORDER BY ver DESC LIMIT 1").fetchone()
        if not r:
            return None
        return {"ver": r[0], "weights": json.loads(r[1]), "metrics": json.loads(r[2]),
                "ev_min": r[3], "created": r[4]}

    def model_history(self, n=10):
        return [dict(ver=r[0], created=r[1], metrics=json.loads(r[2]), ev_min=r[3], accepted=r[4], note=r[5])
                for r in self.db.execute("SELECT ver,created,metrics,ev_min,accepted,note FROM models"
                                         " ORDER BY ver DESC LIMIT ?", (n,))]
