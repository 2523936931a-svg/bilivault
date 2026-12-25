# -*- coding: utf-8 -*-
"""SQLite 存储层：视频、用户、评论（含楼中楼）、弹幕与同步记录。"""
from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

BJ_TZ = timezone(timedelta(hours=8))

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos(
    bvid TEXT PRIMARY KEY,
    aid INTEGER,
    cid INTEGER,
    title TEXT,
    description TEXT,
    pic_url TEXT,
    pubdate INTEGER,
    duration INTEGER,
    tname TEXT,
    owner_mid TEXT,
    owner_name TEXT,
    owner_face TEXT,
    owner_sign TEXT,
    stat_json TEXT,
    pages_json TEXT,
    first_seen TEXT,
    last_seen TEXT,
    status TEXT DEFAULT 'normal',
    video_local TEXT,
    tags_json TEXT
);
CREATE TABLE IF NOT EXISTS users(
    mid TEXT PRIMARY KEY,
    uname TEXT,
    avatar_url TEXT,
    avatar_local TEXT,
    level INTEGER,
    sex TEXT,
    vip_status INTEGER,
    first_seen TEXT,
    last_seen TEXT
);
CREATE TABLE IF NOT EXISTS comments(
    rpid TEXT PRIMARY KEY,
    bvid TEXT,
    root TEXT,
    parent TEXT,
    mid TEXT,
    message TEXT,
    ctime INTEGER,
    like_count INTEGER,
    rcount INTEGER,
    ip_location TEXT,
    up_liked INTEGER DEFAULT 0,
    up_replied INTEGER DEFAULT 0,
    pinned INTEGER DEFAULT 0,
    is_top INTEGER DEFAULT 0,
    rank_hot INTEGER,
    first_seen TEXT,
    last_seen TEXT,
    gone_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_comments_bvid ON comments(bvid, is_top, rank_hot);
CREATE INDEX IF NOT EXISTS idx_comments_root ON comments(bvid, root);
CREATE TABLE IF NOT EXISTS danmaku(
    dmid TEXT PRIMARY KEY,
    bvid TEXT,
    cid TEXT,
    progress_ms INTEGER,
    mode INTEGER,
    fontsize INTEGER,
    color INTEGER,
    ctime INTEGER,
    pool INTEGER,
    mid_hash TEXT,
    content TEXT,
    first_seen TEXT,
    last_seen TEXT,
    gone_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_danmaku_bvid ON danmaku(bvid);
CREATE TABLE IF NOT EXISTS sync_runs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bvid TEXT,
    started_at TEXT,
    finished_at TEXT,
    new_comments INTEGER DEFAULT 0,
    gone_comments INTEGER DEFAULT 0,
    new_danmaku INTEGER DEFAULT 0,
    gone_danmaku INTEGER DEFAULT 0,
    note TEXT
);
"""


def now_iso() -> str:
    return datetime.now(BJ_TZ).strftime("%Y-%m-%dT%H:%M:%S%z")


class Store:
    def __init__(self, db_path: str):
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.db.commit()

    # ---------- 视频 ----------
    def save_video(self, view: dict, video_local: str | None = None):
        ts = now_iso()
        owner = view.get("owner") or {}
        pages = [{"cid": p.get("cid"), "page": p.get("page"), "part": p.get("part"),
                  "duration": p.get("duration"), "dimension": p.get("dimension")}
                 for p in (view.get("pages") or [])]
        old = self.db.execute("SELECT first_seen, status FROM videos WHERE bvid=?", (view.get("bvid"),)).fetchone()
        first_seen = old["first_seen"] if old else ts
        self.db.execute(
            """INSERT INTO videos(bvid,aid,cid,title,description,pic_url,pubdate,duration,tname,
                   owner_mid,owner_name,owner_face,owner_sign,stat_json,pages_json,first_seen,last_seen,status,video_local)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(bvid) DO UPDATE SET
                 aid=excluded.aid, cid=excluded.cid, title=excluded.title, description=excluded.description,
                 pic_url=excluded.pic_url, pubdate=excluded.pubdate, duration=excluded.duration, tname=excluded.tname,
                 owner_mid=excluded.owner_mid, owner_name=excluded.owner_name, owner_face=excluded.owner_face,
                 owner_sign=excluded.owner_sign, stat_json=excluded.stat_json, pages_json=excluded.pages_json,
                 last_seen=excluded.last_seen, status='normal',
                 video_local=COALESCE(excluded.video_local, videos.video_local)""",
            (view.get("bvid"), view.get("aid"), view.get("cid"), view.get("title"),
             view.get("desc") or "", view.get("pic") or "", view.get("pubdate") or 0,
             view.get("duration") or 0, view.get("tname") or "",
             str(owner.get("mid") or ""), owner.get("name") or "", owner.get("face") or "",
             owner.get("sign") or "", json.dumps(view.get("stat") or {}, ensure_ascii=False),
             json.dumps(pages, ensure_ascii=False), first_seen, ts, "normal", video_local),
        )
        self.db.commit()

    def mark_video_status(self, bvid: str, status: str):
        self.db.execute("UPDATE videos SET status=? WHERE bvid=?", (status, bvid))
        self.db.commit()

    def set_tags(self, bvid: str, tags: list[str]):
        self.db.execute("UPDATE videos SET tags_json=? WHERE bvid=?", (json.dumps(tags, ensure_ascii=False), bvid))
        self.db.commit()

    def list_videos(self) -> list[sqlite3.Row]:
        return self.db.execute("SELECT * FROM videos ORDER BY first_seen DESC").fetchall()

    def get_video(self, bvid: str):
        return self.db.execute("SELECT * FROM videos WHERE bvid=?", (bvid,)).fetchone()

    def counts_for(self, bvid: str) -> dict:
        """某个存档在本地实际保存了多少弹幕 / 评论。"""
        one = lambda sql: int(self.db.execute(sql, (bvid,)).fetchone()[0] or 0)
        top = one("SELECT COUNT(*) FROM comments WHERE bvid=? AND is_top=1")
        sub = one("SELECT COUNT(*) FROM comments WHERE bvid=? AND is_top=0")
        dm = one("SELECT COUNT(*) FROM danmaku WHERE bvid=?")
        dm_gone = one("SELECT COUNT(*) FROM danmaku WHERE bvid=? AND gone_at IS NOT NULL")
        c_gone = one("SELECT COUNT(*) FROM comments WHERE bvid=? AND gone_at IS NOT NULL")
        users = one("SELECT COUNT(DISTINCT mid) FROM comments WHERE bvid=? AND mid<>''")
        return {"comments_top": top, "comments_sub": sub, "comments_all": top + sub,
                "comments_gone": c_gone, "danmaku": dm, "danmaku_gone": dm_gone, "users": users}

    # ---------- 用户 ----------
    def save_users(self, users: list[dict]):
        ts = now_iso()
        rows = []
        for u in users:
            if not u.get("mid"):
                continue
            rows.append((u["mid"], u.get("uname") or "", u.get("avatar") or "", None,
                         int(u.get("level") or 0), u.get("sex") or "", int(u.get("vip_status") or 0), ts, ts))
        self.db.executemany(
            """INSERT INTO users(mid,uname,avatar_url,avatar_local,level,sex,vip_status,first_seen,last_seen)
               VALUES(?,?,?,?,?,?,?,?,?)
               ON CONFLICT(mid) DO UPDATE SET uname=excluded.uname, avatar_url=excluded.avatar_url,
                 level=excluded.level, sex=excluded.sex, vip_status=excluded.vip_status, last_seen=excluded.last_seen""",
            rows)
        self.db.commit()

    def set_avatar_local(self, mid: str, path: str | None):
        self.db.execute("UPDATE users SET avatar_local=? WHERE mid=?", (path, mid))
        self.db.commit()

    # ---------- 评论 ----------
    def save_comments(self, bvid: str, comments: list[dict]) -> tuple[int, set]:
        ts = now_iso()
        existing = {r[0] for r in self.db.execute("SELECT rpid FROM comments WHERE bvid=?", (bvid,))}
        seen = set()
        rows = []
        for c in comments:
            rpid = c["rpid"]
            if not rpid:
                continue
            seen.add(rpid)
            first_seen = ts if rpid not in existing else None
            rows.append((rpid, bvid, c.get("root") or "0", c.get("parent") or "0", c.get("mid") or "",
                         c.get("message") or "", int(c.get("ctime") or 0), int(c.get("like") or 0),
                         int(c.get("rcount") or 0), c.get("location") or "",
                         int(c.get("up_liked") or 0), int(c.get("up_replied") or 0),
                         int(c.get("pinned") or 0), int(c.get("is_top") or 0), c.get("rank_hot"),
                         first_seen, ts, None))
        self.db.executemany(
            """INSERT INTO comments(rpid,bvid,root,parent,mid,message,ctime,like_count,rcount,ip_location,
                   up_liked,up_replied,pinned,is_top,rank_hot,first_seen,last_seen,gone_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(rpid) DO UPDATE SET
                 root=excluded.root, parent=excluded.parent, mid=excluded.mid, message=excluded.message,
                 like_count=excluded.like_count, rcount=excluded.rcount, ip_location=excluded.ip_location,
                 up_liked=excluded.up_liked, up_replied=excluded.up_replied, pinned=excluded.pinned,
                 is_top=excluded.is_top, rank_hot=excluded.rank_hot, last_seen=excluded.last_seen, gone_at=NULL""",
            rows)
        self.db.commit()
        return len(seen - existing), seen

    def finalize_comments(self, bvid: str, seen: set[str]) -> int:
        """把本轮全量抓取里没再出现的评论标记为 gone。"""
        rows = self.db.execute("SELECT rpid FROM comments WHERE bvid=? AND gone_at IS NULL", (bvid,)).fetchall()
        gone = [r["rpid"] for r in rows if r["rpid"] not in seen]
        if gone:
            ts = now_iso()
            self.db.executemany("UPDATE comments SET gone_at=? WHERE rpid=?", [(ts, r) for r in gone])
            self.db.commit()
        return len(gone)

    # ---------- 弹幕 ----------
    def save_danmaku(self, bvid: str, cid: int, items: list[dict]) -> tuple[int, set]:
        ts = now_iso()
        existing = {r[0] for r in self.db.execute("SELECT dmid FROM danmaku WHERE bvid=?", (bvid,))}
        seen = set()
        rows = []
        for d in items:
            dmid = str(d.get("dmid") or "")
            if not dmid:
                continue
            seen.add(dmid)
            rows.append((dmid, bvid, str(cid), int(d.get("progress") or 0), int(d.get("mode") or 1),
                         int(d.get("fontsize") or 25), int(d.get("color") or 16777215),
                         int(d.get("ctime") or 0), int(d.get("pool") or 0), d.get("mid_hash") or "",
                         d.get("content") or "", ts if dmid not in existing else None, ts, None))
        self.db.executemany(
            """INSERT INTO danmaku(dmid,bvid,cid,progress_ms,mode,fontsize,color,ctime,pool,mid_hash,content,first_seen,last_seen,gone_at)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(dmid) DO UPDATE SET progress_ms=excluded.progress_ms, mode=excluded.mode,
                 fontsize=excluded.fontsize, color=excluded.color, content=excluded.content,
                 last_seen=excluded.last_seen, gone_at=NULL""",
            rows)
        self.db.commit()
        return len(seen - existing), seen

    def finalize_danmaku(self, bvid: str, seen: set[str]) -> int:
        rows = self.db.execute("SELECT dmid FROM danmaku WHERE bvid=? AND gone_at IS NULL", (bvid,)).fetchall()
        gone = [r["dmid"] for r in rows if r["dmid"] not in seen]
        if gone:
            ts = now_iso()
            self.db.executemany("UPDATE danmaku SET gone_at=? WHERE dmid=?", [(ts, g) for g in gone])
            self.db.commit()
        return len(gone)

    # ---------- 全文搜索（跨存档搜索评论 + 弹幕） ----------
    def search(self, keyword: str, bvid: str = "", scope: str = "all", limit: int = 20) -> dict:
        """在所有存档的评论正文与弹幕内容里做子串搜索，返回匹配结果与总数。"""
        kw = (keyword or "").strip()
        out = {"keyword": kw, "comments": [], "danmaku": [], "comment_total": 0, "danmaku_total": 0}
        if not kw:
            return out
        like = "%" + kw.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        lim = max(1, min(int(limit or 20), 500))
        if scope in ("all", "comment"):
            where = "c.message LIKE ? ESCAPE '\\'"
            params: list = [like]
            if bvid:
                where += " AND c.bvid=?"
                params.append(bvid)
            base = ("FROM comments c JOIN videos v ON v.bvid=c.bvid "
                    "LEFT JOIN users u ON u.mid=c.mid WHERE " + where)
            out["comment_total"] = int(self.db.execute("SELECT COUNT(*) " + base, params).fetchone()[0] or 0)
            rows = self.db.execute(
                "SELECT c.rpid, c.bvid, c.mid, c.message, c.ctime, c.like_count, c.is_top, c.ip_location, "
                "c.gone_at, v.title, COALESCE(u.uname, '') AS uname " + base +
                " ORDER BY (c.gone_at IS NOT NULL) ASC, c.like_count DESC, c.ctime DESC LIMIT ?",
                params + [lim]).fetchall()
            out["comments"] = [dict(r) for r in rows]
        if scope in ("all", "danmaku"):
            where = "d.content LIKE ? ESCAPE '\\'"
            params = [like]
            if bvid:
                where += " AND d.bvid=?"
                params.append(bvid)
            base = "FROM danmaku d JOIN videos v ON v.bvid=d.bvid WHERE " + where
            out["danmaku_total"] = int(self.db.execute("SELECT COUNT(*) " + base, params).fetchone()[0] or 0)
            rows = self.db.execute(
                "SELECT d.dmid, d.bvid, d.progress_ms, d.content, d.ctime, d.mid_hash, d.gone_at, v.title " + base +
                " ORDER BY d.progress_ms ASC, d.dmid ASC LIMIT ?", params + [lim]).fetchall()
            out["danmaku"] = [dict(r) for r in rows]
        return out

    # ---------- 同步记录 ----------
    def add_run(self, bvid, started, finished, new_c, gone_c, new_d, gone_d, note=""):
        self.db.execute(
            """INSERT INTO sync_runs(bvid,started_at,finished_at,new_comments,gone_comments,new_danmaku,gone_danmaku,note)
               VALUES(?,?,?,?,?,?,?,?)""",
            (bvid, started, finished, new_c, gone_c, new_d, gone_d, note))
        self.db.commit()

    # ---------- 读取（给查看器） ----------
    def load_viewer_data(self, bvid: str) -> dict | None:
        v = self.get_video(bvid)
        if not v:
            return None
        video = dict(v)
        for k in ("stat_json", "pages_json"):
            try:
                video[k.replace("_json", "")] = json.loads(video.get(k) or "{}")
            except Exception:
                video[k.replace("_json", "")] = {}
        comment_rows = self.db.execute(
            "SELECT * FROM comments WHERE bvid=? AND is_top=1 ORDER BY pinned DESC, (rank_hot IS NULL) ASC, rank_hot ASC",
            (bvid,)).fetchall()
        reply_rows = self.db.execute(
            "SELECT * FROM comments WHERE bvid=? AND is_top=0 ORDER BY ctime ASC", (bvid,)).fetchall()
        users = {}
        for u in self.db.execute("SELECT * FROM users").fetchall():
            users[u["mid"]] = dict(u)
        replies_by_root: dict[str, list] = {}
        for r in reply_rows:
            replies_by_root.setdefault(r["root"], []).append(self._comment_to_view(r, users))
        comments = []
        for r in comment_rows:
            c = self._comment_to_view(r, users)
            c["replies"] = replies_by_root.get(r["rpid"], [])
            comments.append(c)
        dm = self.db.execute(
            "SELECT progress_ms, mode, color, fontsize, ctime, content, dmid, mid_hash, gone_at FROM danmaku WHERE bvid=? ORDER BY progress_ms ASC",
            (bvid,)).fetchall()
        danmaku = [[d["progress_ms"], d["mode"], d["color"], d["fontsize"], d["ctime"], d["content"], d["dmid"], d["mid_hash"], d["gone_at"]]
                   for d in dm]
        runs = [dict(r) for r in self.db.execute("SELECT * FROM sync_runs WHERE bvid=? ORDER BY id DESC LIMIT 20", (bvid,)).fetchall()]
        return {"video": video, "comments": comments, "danmaku": danmaku, "runs": runs,
                "counts": {"comments_top": len(comments), "comments_all": len(comment_rows) + len(reply_rows),
                           "danmaku": len(danmaku)}}

    @staticmethod
    def _comment_to_view(r, users: dict) -> dict:
        u = users.get(r["mid"], {})
        return {
            "rpid": r["rpid"], "mid": r["mid"], "name": u.get("uname") or "",
            "avatar_url": u.get("avatar_url") or "", "level": u.get("level") or 0,
            "vip": u.get("vip_status") or 0,
            "ctime": r["ctime"], "like": r["like_count"], "rcount": r["rcount"],
            "location": r["ip_location"] or "", "up_liked": r["up_liked"], "up_replied": r["up_replied"],
            "pinned": r["pinned"], "parent": r["parent"] or "0", "message": r["message"], "gone": r["gone_at"],
        }