"""本機 SQLite 資料庫：病例、檢體管、影像、包埋盒、包埋盒事件紀錄、外觀報告範本。"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS cases (
    pathology_no TEXT PRIMARY KEY,
    chart_no     TEXT NOT NULL,
    name         TEXT, sex TEXT, age TEXT, dept TEXT, doctor TEXT, site TEXT,
    tube_total   INTEGER DEFAULT 1,
    signed_in    INTEGER DEFAULT 0,
    review_status TEXT DEFAULT '未審核',
    residual     TEXT DEFAULT '',          -- '全包' | '有剩餘檢體' | ''
    gross_text   TEXT DEFAULT '',
    sent_at      TEXT,
    created_at   TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS specimens (
    barcode      TEXT PRIMARY KEY,
    pathology_no TEXT NOT NULL,
    tube_no      INTEGER,
    site         TEXT,
    bound_at     TEXT
);
CREATE TABLE IF NOT EXISTS images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pathology_no TEXT NOT NULL,
    kind TEXT DEFAULT 'specimen',     -- specimen 檢體照片 | cassette 包埋盒照片 | drawing 器官範本繪圖
    original_path TEXT NOT NULL,      -- 原始高畫質影像（永不覆寫）
    annotation_path TEXT,             -- 標註圖層（向量 JSON）
    rendered_path TEXT,               -- 合成後報告用影像
    note TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS cassettes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    pathology_no TEXT NOT NULL,
    code TEXT NOT NULL,               -- 例如 A1
    pieces INTEGER DEFAULT 1,
    description TEXT DEFAULT '',
    decal INTEGER DEFAULT 0,          -- 脫鈣
    deleted INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS cassette_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cassette_id INTEGER, pathology_no TEXT, code TEXT,
    event TEXT,                       -- 建立 | 刪除 | 脫鈣 | 重脫鈣 | 重脫水
    note TEXT DEFAULT '', operator TEXT DEFAULT '', at TEXT
);
CREATE TABLE IF NOT EXISTS templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    keywords TEXT DEFAULT ''          -- 逗號分隔
);
"""

DEFAULT_TEMPLATES = [
    ("乳房", "Breast – 部分切除", "The specimen is received in formalin, labeled with the patient's name and \"{site}\", "
     "consisting of a partial mastectomy measuring __ x __ x __ cm. The surface is inked. Serial sectioning reveals a "
     "firm, white-tan, ill-defined mass measuring __ x __ x __ cm, located __ cm from the nearest margin.",
     "breast,乳房,lumpectomy,部分切除"),
    ("乳房", "Breast – 粗針切片", "Received in formalin are __ cores of tan-white tissue, measuring from __ to __ cm in length. "
     "All submitted in cassette A1.", "breast,core,粗針,乳房"),
    ("消化道", "Stomach – 胃次全切除", "The specimen consists of a subtotal gastrectomy, measuring __ cm along the greater "
     "curvature and __ cm along the lesser curvature. An ulcerated tumor measuring __ x __ cm is noted at __.",
     "stomach,胃,gastrectomy"),
    ("消化道", "Colon – 結腸切除", "Received is a segment of colon measuring __ cm in length and __ cm in circumference. "
     "A fungating mass measuring __ x __ x __ cm is located __ cm from the distal margin.",
     "colon,結腸,大腸,colectomy"),
    ("胸腔", "Lung – 肺葉切除", "The specimen is a lobectomy weighing __ g and measuring __ x __ x __ cm. The pleura is "
     "smooth/puckered. Sectioning reveals a gray-white mass measuring __ cm, __ cm from the bronchial margin.",
     "lung,肺,lobectomy"),
    ("小切片", "Small biopsy – 全包", "Received in formalin are __ fragments of tan soft tissue, measuring up to __ cm. "
     "Entirely submitted in cassette A1.", "biopsy,小切片,全包"),
]


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class Storage:
    def __init__(self, db_path: Path):
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        cols = [r[1] for r in self.db.execute("PRAGMA table_info(images)")]
        if "kind" not in cols:            # 舊版資料庫升級
            self.db.execute("ALTER TABLE images ADD COLUMN kind TEXT DEFAULT 'specimen'")
        if not self.db.execute("SELECT 1 FROM templates LIMIT 1").fetchone():
            self.db.executemany("INSERT INTO templates(category,title,body,keywords) VALUES (?,?,?,?)",
                                DEFAULT_TEMPLATES)
        self.db.commit()

    # ---------- 病例 / 檢體綁定 ----------
    def upsert_case(self, info: dict) -> None:
        row = self.get_case(info["pathology_no"])
        fields = ("chart_no", "name", "sex", "age", "dept", "doctor", "site", "tube_total", "signed_in")
        if row:
            self.db.execute(f"UPDATE cases SET {','.join(f + '=?' for f in fields)}, updated_at=? WHERE pathology_no=?",
                            [info.get(f, row[f]) for f in fields] + [now(), info["pathology_no"]])
        else:
            self.db.execute(f"INSERT INTO cases(pathology_no,{','.join(fields)},created_at,updated_at) "
                            f"VALUES (?,{','.join('?' * len(fields))},?,?)",
                            [info["pathology_no"]] + [info.get(f) for f in fields] + [now(), now()])
        self.db.commit()

    def bind_specimen(self, barcode: str, pathology_no: str, tube_no: int, site: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO specimens VALUES (?,?,?,?,?)",
                        (barcode, pathology_no, tube_no, site, now()))
        self.db.commit()

    def get_case(self, pathology_no: str):
        return self.db.execute("SELECT * FROM cases WHERE pathology_no=?", (pathology_no,)).fetchone()

    def update_case(self, pathology_no: str, **kw) -> None:
        sets = ",".join(f"{k}=?" for k in kw)
        self.db.execute(f"UPDATE cases SET {sets}, updated_at=? WHERE pathology_no=?",
                        list(kw.values()) + [now(), pathology_no])
        self.db.commit()

    def worklist(self, date_prefix: str | None = None):
        q = """SELECT c.*, (SELECT COUNT(*) FROM specimens s WHERE s.pathology_no=c.pathology_no) AS tube_bound,
                      (SELECT COUNT(*) FROM images i WHERE i.pathology_no=c.pathology_no) AS n_images,
                      (SELECT COUNT(*) FROM cassettes k WHERE k.pathology_no=c.pathology_no AND k.deleted=0) AS n_cass
               FROM cases c"""
        args = []
        if date_prefix:
            q += " WHERE c.created_at LIKE ?"
            args.append(date_prefix + "%")
        return self.db.execute(q + " ORDER BY c.updated_at DESC", args).fetchall()

    def specimens(self, pathology_no: str):
        return self.db.execute("SELECT * FROM specimens WHERE pathology_no=? ORDER BY tube_no",
                               (pathology_no,)).fetchall()

    # ---------- 影像 ----------
    def add_image(self, pathology_no: str, original: str, kind: str = "specimen") -> int:
        cur = self.db.execute("INSERT INTO images(pathology_no,kind,original_path,created_at) VALUES (?,?,?,?)",
                              (pathology_no, kind, original, now()))
        self.db.commit()
        return cur.lastrowid

    def update_image(self, image_id: int, **kw) -> None:
        self.db.execute(f"UPDATE images SET {','.join(k + '=?' for k in kw)} WHERE id=?",
                        list(kw.values()) + [image_id])
        self.db.commit()

    def images(self, pathology_no: str, kinds: tuple[str, ...] | None = None):
        rows = self.db.execute("SELECT * FROM images WHERE pathology_no=? ORDER BY id", (pathology_no,)).fetchall()
        return [r for r in rows if kinds is None or r["kind"] in kinds]

    def delete_image(self, image_id: int) -> None:
        self.db.execute("DELETE FROM images WHERE id=?", (image_id,))
        self.db.commit()

    # ---------- 包埋盒 ----------
    def cassettes(self, pathology_no: str, include_deleted=False):
        q = "SELECT * FROM cassettes WHERE pathology_no=?" + ("" if include_deleted else " AND deleted=0")
        return self.db.execute(q + " ORDER BY code", (pathology_no,)).fetchall()

    def add_cassette(self, pathology_no, code, pieces=1, description="", decal=0, operator="") -> int:
        cur = self.db.execute("INSERT INTO cassettes(pathology_no,code,pieces,description,decal,created_at) "
                              "VALUES (?,?,?,?,?,?)", (pathology_no, code, pieces, description, decal, now()))
        self.log_cassette(cur.lastrowid, pathology_no, code, "建立", operator=operator)
        if decal:
            self.log_cassette(cur.lastrowid, pathology_no, code, "脫鈣", operator=operator)
        return cur.lastrowid

    def update_cassette(self, cid: int, **kw) -> None:
        self.db.execute(f"UPDATE cassettes SET {','.join(k + '=?' for k in kw)} WHERE id=?", list(kw.values()) + [cid])
        self.db.commit()

    def log_cassette(self, cid, pathology_no, code, event, note="", operator="") -> None:
        self.db.execute("INSERT INTO cassette_events(cassette_id,pathology_no,code,event,note,operator,at) "
                        "VALUES (?,?,?,?,?,?,?)", (cid, pathology_no, code, event, note, operator, now()))
        self.db.commit()

    def cassette_events(self, pathology_no: str):
        return self.db.execute("SELECT * FROM cassette_events WHERE pathology_no=? ORDER BY id",
                               (pathology_no,)).fetchall()

    # ---------- 外觀報告範本 ----------
    def templates(self, keyword: str = "", category: str = ""):
        q, args = "SELECT * FROM templates WHERE 1=1", []
        if category:
            q += " AND category=?"
            args.append(category)
        if keyword:
            q += " AND (keywords LIKE ? OR title LIKE ? OR body LIKE ?)"
            args += [f"%{keyword}%"] * 3
        return self.db.execute(q + " ORDER BY category, title", args).fetchall()

    def template_categories(self):
        return [r[0] for r in self.db.execute("SELECT DISTINCT category FROM templates ORDER BY category")]

    def save_template(self, tid, category, title, body, keywords) -> None:
        if tid:
            self.db.execute("UPDATE templates SET category=?,title=?,body=?,keywords=? WHERE id=?",
                            (category, title, body, keywords, tid))
        else:
            self.db.execute("INSERT INTO templates(category,title,body,keywords) VALUES (?,?,?,?)",
                            (category, title, body, keywords))
        self.db.commit()

    def delete_template(self, tid) -> None:
        self.db.execute("DELETE FROM templates WHERE id=?", (tid,))
        self.db.commit()
