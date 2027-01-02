# -*- coding: utf-8 -*-
"""把 SQLite 里的存档渲染为可离线打开的静态站点（viewer/）。"""
from __future__ import annotations

import json
import math
import os
import shutil
from datetime import datetime, timedelta, timezone

from . import fsutil

ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "viewer_assets")
BJ_TZ = timezone(timedelta(hours=8))


def _ensure_dir(path: str):
    os.makedirs(path, exist_ok=True)


def _clean_json_js(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def _fmt_duration(sec) -> str:
    sec = int(sec or 0)
    return f"{sec // 60}:{sec % 60:02d}"


def copy_static_assets(root: str) -> str:
    viewer = os.path.join(root, "viewer")
    assets = os.path.join(viewer, "assets")
    _ensure_dir(assets)
    for fn in os.listdir(ASSETS_DIR):
        src = os.path.join(ASSETS_DIR, fn)
        if fn in ("video.html", "library.html"):
            continue
        shutil.copyfile(src, os.path.join(assets, fn))
    return viewer


def _archived_ms(ts_iso: str | None) -> int:
    if not ts_iso:
        return int(datetime.now(BJ_TZ).timestamp() * 1000)
    try:
        # store 里存的是 %Y-%m-%dT%H:%M:%S%z
        dt = datetime.strptime(ts_iso, "%Y-%m-%dT%H:%M:%S%z")
        return int(dt.timestamp() * 1000)
    except Exception:
        try:
            dt = datetime.fromisoformat(ts_iso)
            return int(dt.timestamp() * 1000)
        except Exception:
            return int(datetime.now(BJ_TZ).timestamp() * 1000)


def _archived_text(ts_iso: str | None) -> str:
    if not ts_iso:
        return datetime.now(BJ_TZ).strftime("%Y-%m-%d %H:%M")
    try:
        dt = datetime.strptime(ts_iso, "%Y-%m-%dT%H:%M:%S%z")
    except Exception:
        try:
            dt = datetime.fromisoformat(ts_iso)
        except Exception:
            dt = datetime.now(BJ_TZ)
    return dt.astimezone(BJ_TZ).strftime("%Y-%m-%d %H:%M")


def build_video(store, root: str, bvid: str) -> str:
    data = store.load_viewer_data(bvid)
    if not data:
        raise RuntimeError(f"数据库里没有 {bvid} 的存档")
    v = data["video"]
    viewer = copy_static_assets(root)
    vdir = os.path.join(viewer, "v", bvid)
    avatars_dir = os.path.join(vdir, "avatars")
    emotes_dir = os.path.join(vdir, "emotes")
    _ensure_dir(avatars_dir)
    _ensure_dir(emotes_dir)

    data_dir = fsutil.find_video_data_dir(root, bvid, v.get("title") or "") or os.path.join(root, "data", fsutil.data_dir_name(bvid, v.get("title") or ""))
    avatar_cache = os.path.join(root, "data", "avatars")
    emote_cache = os.path.join(root, "data", "emotes")

    # ---- cover / up face ----
    cover_src = os.path.join(data_dir, "cover.jpg")
    cover_ok = os.path.exists(cover_src)
    if cover_ok:
        fsutil.link_or_copy(cover_src, os.path.join(vdir, "cover.jpg"))
    up_src = os.path.join(data_dir, "up.jpg")
    up_ok = os.path.exists(up_src)
    if up_ok:
        fsutil.link_or_copy(up_src, os.path.join(vdir, "up.jpg"))

    # ---- avatars ----
    avatar_done: set[str] = set()

    def avatar_for(mid: str) -> tuple[str, bool]:
        src = os.path.join(avatar_cache, f"{mid}.webp")
        if mid and os.path.exists(src):
            if mid not in avatar_done:
                avatar_done.add(mid)
                fsutil.link_or_copy(src, os.path.join(avatars_dir, f"{mid}.webp"))
            return f"avatars/{mid}.webp", True
        return "../../assets/avatar-default.svg", False

    # ---- emotes ----
    emote_map: dict[str, str] = {}
    emote_json = os.path.join(data_dir, "emotes.json")
    if os.path.exists(emote_json):
        try:
            with open(emote_json, "r", encoding="utf-8") as ef:
                raw_emotes = json.load(ef)
        except Exception:
            raw_emotes = {}
        for name, info in raw_emotes.items():
            fn = (info or {}).get("file")
            if not fn:
                continue
            src = os.path.join(emote_cache, fn)
            if os.path.exists(src):
                fsutil.link_or_copy(src, os.path.join(emotes_dir, fn))
                emote_map[name] = f"emotes/{fn}"

    # ---- comments ----
    def reply_to_view(c: dict) -> dict:
        av, _ = avatar_for(c["mid"])
        return {
            "rpid": c["rpid"], "mid": c["mid"], "name": c["name"] or "匿名用户", "avatar": av,
            "level": c["level"], "vip": 1 if c["vip"] else 0, "ctime": c["ctime"], "like": c["like"],
            "rcount": c["rcount"], "loc": c["location"] or "", "upLiked": c["up_liked"],
            "upReplied": c["up_replied"], "parent": c.get("parent") or "0",
            "msg": c["message"], "gone": bool(c["gone"]),
        }

    comments_out = []
    for c in data["comments"]:
        item = reply_to_view(c)
        item["pinned"] = c["pinned"]
        item["replies"] = [reply_to_view(r) for r in c["replies"]]
        comments_out.append(item)

    # ---- other archives for "接下来播放" ----
    more = []
    for row in store.list_videos():
        if row["bvid"] == bvid:
            continue
        more.append({
            "bvid": row["bvid"], "title": row["title"], "owner": row["owner_name"] or "",
            "view": (json.loads(row["stat_json"] or "{}") or {}).get("view", 0),
            "cover": f"../{row['bvid']}/cover.jpg",
        })

    # ---- tags ----
    tags = []
    try:
        tags = json.loads(v.get("tags_json") or "[]")
    except Exception:
        tags = []

    video_file = os.path.join(data_dir, "video.mp4")
    has_video = os.path.exists(video_file)
    if has_video:
        fsutil.link_or_copy(video_file, os.path.join(vdir, "video.mp4"))

    archived_iso = v.get("last_seen")
    meta = {
        "bvid": v["bvid"], "aid": v["aid"], "cid": v["cid"], "title": v["title"],
        "desc": v["description"] or "", "pubdate": v["pubdate"] or 0, "duration": v["duration"] or 0,
        "tname": v["tname"] or "", "owner": {"mid": v["owner_mid"] or "", "name": v["owner_name"] or ""},
        "up_face": "up.jpg" if up_ok else None,
        "stat": v["stat"], "pages": v["pages"], "tags": tags,
        "status": v.get("status") or "normal",
        "archived_at": _archived_text(archived_iso), "archived_ms": _archived_ms(archived_iso),
        "video": "video.mp4" if has_video else None,
        "cover": "cover.jpg" if cover_ok else None,
        "more": more[:6],
    }
    payload = {
        "meta": meta, "emotes": emote_map, "danmaku": data["danmaku"],
        "comments": comments_out, "counts": data["counts"], "runs": data["runs"],
    }
    with open(os.path.join(vdir, "data.js"), "w", encoding="utf-8") as f:
        f.write("window.__BILI_DATA__ = " + _clean_json_js(payload) + ";\n")

    # ---- index.html ----
    with open(os.path.join(ASSETS_DIR, "video.html"), "r", encoding="utf-8") as tf:
        tpl = tf.read()
    html = tpl.replace("{{TITLE}}", _html_escape(v["title"] or bvid))
    with open(os.path.join(vdir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    data_js_kb = os.path.getsize(os.path.join(vdir, "data.js")) / 1024
    return f"{vdir}  (data.js {data_js_kb:.0f} KB, 评论 {len(comments_out)} 条一级 / {data['counts']['comments_all']} 条总计, 弹幕 {data['counts']['danmaku']} 条)"


def _html_escape(s: str) -> str:
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def build_library(store, root: str) -> str:
    viewer = copy_static_assets(root)
    rows = store.list_videos()
    items = []
    for r in rows:
        try:
            stat = json.loads(r["stat_json"] or "{}")
        except Exception:
            stat = {}
        try:
            cnt = store.counts_for(r["bvid"])
        except Exception:
            cnt = {}
        try:
            tags = json.loads(r["tags_json"] or "[]")
        except Exception:
            tags = []
        items.append({
            "bvid": r["bvid"], "title": r["title"], "owner": r["owner_name"] or "",
            "cover": "cover.jpg", "status": r["status"] or "normal",
            "archived_at": _archived_text(r["first_seen"]),
            "updated_at": _archived_text(r["last_seen"]),
            "duration_text": _fmt_duration(r["duration"]),
            "duration": r["duration"] or 0,
            "view": stat.get("view", 0), "danmaku": stat.get("danmaku", 0), "reply": stat.get("reply", 0),
            "dm_saved": cnt.get("danmaku", 0), "c_saved": cnt.get("comments_all", 0),
            "c_top": cnt.get("comments_top", 0), "users": cnt.get("users", 0),
            "pubdate": r["pubdate"] or 0, "tags": tags,
        })
    with open(os.path.join(viewer, "library.js"), "w", encoding="utf-8") as f:
        f.write("window.__LIBRARY__ = " + _clean_json_js(items) + ";\n")
    with open(os.path.join(ASSETS_DIR, "library.html"), "r", encoding="utf-8") as tf:
        tpl = tf.read()
    with open(os.path.join(viewer, "index.html"), "w", encoding="utf-8") as f:
        f.write(tpl)
    return os.path.join(viewer, "index.html")