# -*- coding: utf-8 -*-
"""BiliVault 命令行入口。

用法：
    python -m bilivault add <BV号|链接>     抓取并生成离线查看器
    python -m bilivault build [BV号]        用已有数据重建查看器
    python -m bilivault list                列出所有存档
    python -m bilivault serve [--port N]    本地静态服务器预览
"""
from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from . import render
from .api import BiliClient, BiliError, UA, norm_comment, norm_user
from .store import Store

BJ_TZ = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(BJ_TZ).strftime("%Y-%m-%dT%H:%M:%S%z")


def log(msg: str = ""):
    print(msg, flush=True)


def load_cookie(root: str) -> str:
    env = os.environ.get("BILIVAULT_COOKIE", "").strip()
    if env:
        return env
    p = os.path.join(root, "config", "cookies.txt")
    if os.path.exists(p):
        try:
            txt = open(p, "r", encoding="utf-8").read().strip()
            if txt:
                return txt if "=" in txt else txt
        except Exception:
            pass
    return ""


def _download_raw(url: str, dest: str, referer: str = "https://www.bilibili.com/", retries: int = 2) -> bool:
    if os.path.exists(dest) and os.path.getsize(dest) > 0:
        return True
    headers = {"User-Agent": UA, "Referer": referer}
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=15) as r:
                data = r.read()
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
            return True
        except Exception:
            if attempt < retries:
                time.sleep(0.6 + attempt)
    return False


def _fetch_tags(client: BiliClient, bvid: str) -> list[str]:
    try:
        data = client.get_json("https://api.bilibili.com/x/tag/archive/tags", params={"bvid": bvid})
        tags = []
        for t in data.get("data") or []:
            name = t.get("tag_name")
            if name:
                tags.append(name)
        return tags
    except Exception:
        return []


def _download_video(root: str, bvid: str) -> bool:
    data_dir = os.path.join(root, "data", bvid)
    os.makedirs(data_dir, exist_ok=True)
    out_mp4 = os.path.join(data_dir, "video.mp4")
    if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 10000:
        log(f"  视频已存在，跳过下载（{os.path.getsize(out_mp4) / 1048576:.1f} MB）")
        return True
    yt = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
    if not yt:
        log("  ! 没有找到 yt-dlp，跳过视频下载（稍后可重新 add 或手动放入 data/<bvid>/video.mp4）")
        return False
    cmd = [
        yt, "--no-warnings", "--no-playlist", "--newline",
        "-f", "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/bv*[height<=1080]+ba/b[height<=1080]",
        "--merge-output-format", "mp4",
        "--remux-video", "mp4",
        "-o", os.path.join(data_dir, "video.%(ext)s"),
        f"https://www.bilibili.com/video/{bvid}",
    ]
    log("  yt-dlp 下载视频中（≤1080P）…")
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800,
                              encoding="utf-8", errors="replace")
        tail = (proc.stdout or "").strip().splitlines()[-3:] + (proc.stderr or "").strip().splitlines()[-3:]
        log("  " + " | ".join(t.strip() for t in tail if t.strip())[:300])
    except Exception as e:
        log(f"  ! yt-dlp 执行失败：{e}")
        return False
    # 找到下载好的文件并统一成 video.mp4
    for fn in os.listdir(data_dir):
        if fn.startswith("video.") and fn != "video.mp4" and fn.rsplit(".", 1)[-1] in ("mp4", "mkv", "flv", "webm"):
            try:
                if os.path.getsize(os.path.join(data_dir, fn)) > os.path.getsize(out_mp4 if os.path.exists(out_mp4) else ""):
                    os.replace(os.path.join(data_dir, fn), out_mp4)
            except Exception:
                pass
    if os.path.exists(out_mp4):
        log(f"  视频就绪：{os.path.getsize(out_mp4) / 1048576:.1f} MB")
        return True
    log("  ! yt-dlp 没有产出视频文件，继续生成纯文字查看器")
    return False


def cmd_add(args):
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    client = BiliClient(cookie=load_cookie(root))
    parsed = BiliClient.parse_input(args.target)
    started = now_iso()
    view = client.view(bvid=parsed.get("bvid"), aid=parsed.get("aid"))
    bvid, aid = view["bvid"], view["aid"]
    pages = view.get("pages") or []
    cid = view.get("cid") or (pages[0]["cid"] if pages else 0)
    duration = view.get("duration") or 0
    data_dir = os.path.join(root, "data", bvid)
    os.makedirs(data_dir, exist_ok=True)

    log("=" * 64)
    log(f"BiliVault · {bvid}  《{view.get('title')}》")
    log(f"UP：{view.get('owner', {}).get('name')}   时长：{duration}s   CID：{cid}")
    log("=" * 64)

    # 1) 元数据 + 封面 + 标签
    log("[1/7] 保存视频元数据、封面、标签…")
    store.save_video(view, video_local=None)
    owner = view.get("owner") or {}
    if view.get("pic"):
        _download_raw(view["pic"], os.path.join(data_dir, "cover.jpg"))
    if owner.get("face"):
        _download_raw(owner["face"], os.path.join(data_dir, "up.jpg"))
    tags = _fetch_tags(client, bvid)
    store.set_tags(bvid, tags)
    log(f"  标题：{view.get('title')}")
    log(f"  播放 {view.get('stat', {}).get('view')} · 弹幕 {view.get('stat', {}).get('danmaku')} · 评论 {view.get('stat', {}).get('reply')} · 标签 {len(tags)} 个")

    # 2) 弹幕
    log("[2/7] 抓取弹幕（protobuf 分段接口）…")
    dm_raw = client.danmaku(cid, duration)
    new_d, seen_d = store.save_danmaku(bvid, cid, dm_raw)
    gone_d = store.finalize_danmaku(bvid, seen_d) if not args.max_pages else 0
    log(f"  弹幕 {len(dm_raw)} 条（新增 {new_d}，本轮不可见 {gone_d}）")

    # 3) 一级评论
    log("[3/7] 抓取全部一级评论（热门排序游标翻页）…")

    def _cb(page_no, got, total):
        if page_no % 5 == 0 or page_no == 1:
            sys.stdout.write(f"\r  第 {page_no} 页 · 已抓 {got} 条 / 共约 {total} 条")
            sys.stdout.flush()

    tops_raw = client.comments_all(aid, bvid, progress=_cb, max_pages=args.max_pages)
    sys.stdout.write("\n")
    norm_tops = []
    emote_urls: dict[str, str] = {}
    for r in tops_raw:
        nt = norm_comment(r, is_top=True, rank_hot=r.get("_rank_hot"), pinned=bool(r.get("_pinned")))
        norm_tops.append(nt)
        for name, em in ((r.get("content") or {}).get("emotes") or {}).items():
            u = (em or {}).get("url")
            if u:
                emote_urls[name] = u
    log(f"  一级评论 {len(norm_tops)} 条")

    # 4) 楼中楼
    log("[4/7] 抓取楼中楼回复…")
    all_comments = list(norm_tops)
    sub_total = 0
    for i, (raw, nt) in enumerate(zip(tops_raw, norm_tops)):
        need = int(nt.get("rcount") or 0)
        if need > 0:
            preview = raw.get("replies") or []
            if len(preview) >= need:
                subs_raw = preview
            else:
                subs_raw = client.sub_replies(aid, bvid, nt["rpid"], need)
                seen_sub = {str(x.get("rpid_str") or x.get("rpid")) for x in subs_raw}
                for p in preview:
                    pid = str(p.get("rpid_str") or p.get("rpid"))
                    if pid not in seen_sub:
                        subs_raw.append(p)
            for sr in subs_raw:
                sc = norm_comment(sr, is_top=False, root_override=nt["rpid"])
                all_comments.append(sc)
                sub_total += 1
                for name, em in ((sr.get("content") or {}).get("emotes") or {}).items():
                    u = (em or {}).get("url")
                    if u:
                        emote_urls[name] = u
        if (i + 1) % 25 == 0 or i + 1 == len(norm_tops):
            sys.stdout.write(f"\r  已处理主评论 {i + 1}/{len(norm_tops)} · 楼中楼 {sub_total} 条")
            sys.stdout.flush()
    sys.stdout.write("\n")

    # 5) 入库
    log("[5/7] 写入 SQLite 并做快照比对…")
    """去重：以 rpid 为准"""
    uniq: dict[str, dict] = {}
    for c in all_comments:
        uniq[c["rpid"]] = c
    all_comments = list(uniq.values())
    users = {}
    for c in all_comments:
        if c["mid"]:
            users[c["mid"]] = {"mid": c["mid"], "uname": c["uname"], "avatar": c["avatar"],
                               "level": c["level"], "sex": c["sex"], "vip_status": c["vip_status"]}
    store.save_users(list(users.values()))
    new_c, seen_c = store.save_comments(bvid, all_comments)
    gone_c = store.finalize_comments(bvid, seen_c) if not args.max_pages else 0
    log(f"  评论总计 {len(all_comments)} 条（新增 {new_c}，本轮不可见 {gone_c}） · 用户 {len(users)} 个")

    # 6) 头像、表情、视频
    log("[6/7] 下载头像 / 表情 / 视频…")
    av_cache = os.path.join(root, "data", "avatars")
    os.makedirs(av_cache, exist_ok=True)
    todo = [(m, u["avatar"]) for m, u in users.items() if u.get("avatar")]
    missing = [(m, a) for m, a in todo if not os.path.exists(os.path.join(av_cache, f"{m}.webp"))]

    def _dl_avatar(pair):
        mid, url = pair
        ok = _download_raw(url + "@48w_48h.webp", os.path.join(av_cache, f"{mid}.webp"))
        if not ok:
            ok = _download_raw(url, os.path.join(av_cache, f"{mid}.webp"), retries=1)
        return ok

    ok_n = 0
    if missing:
        with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
            for r in pool.map(_dl_avatar, missing):
                ok_n += 1 if r else 0
    log(f"  头像：共需 {len(todo)} 个，新下载 {ok_n} 个，已有 {len(todo) - len(missing)} 个")

    emote_cache = os.path.join(root, "data", "emotes")
    os.makedirs(emote_cache, exist_ok=True)
    emote_map = {}
    for name, url in emote_urls.items():
        ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or ".png"
        if ext not in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
            ext = ".png"
        fn = hashlib.sha1(url.encode()).hexdigest()[:12] + ext
        if _download_raw(url, os.path.join(emote_cache, fn), retries=1):
            emote_map[name] = {"file": fn, "url": url}
    if emote_map:
        with open(os.path.join(data_dir, "emotes.json"), "w", encoding="utf-8") as f:
            json.dump(emote_map, f, ensure_ascii=False, indent=1)
    log(f"  表情：{len(emote_map)} 个")

    if not args.no_video:
        _download_video(root, bvid)
    else:
        log("  已跳过视频下载（--no-video）")

    # 7) 构建查看器
    log("[7/7] 生成离线查看器…")
    finished = now_iso()
    store.add_run(bvid, started, finished, new_c, gone_c, new_d, gone_d,
                  note="full" if not args.max_pages else "partial")
    info = render.build_video(store, root, bvid)
    render.build_library(store, root)
    log("完成：" + info)
    log(f"打开方式：  {os.path.join(root, 'viewer', 'v', bvid, 'index.html')}")
    log(f"            或 python -m bilivault serve 后访问 /v/{bvid}/")


def cmd_build(args):
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    if args.bvid:
        log(render.build_video(store, root, args.bvid))
    else:
        for r in store.list_videos():
            log(render.build_video(store, root, r["bvid"]))
    log(render.build_library(store, root))


def cmd_list(args):
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    rows = store.list_videos()
    if not rows:
        log("还没有存档。")
        return
    for r in rows:
        stat = json.loads(r["stat_json"] or "{}")
        log(f"{r['bvid']}  {r['status'] or 'normal':8s}  {r['title'][:40]:40s}  播放 {stat.get('view', 0)} · 弹幕 {stat.get('danmaku', 0)} · 评论 {stat.get('reply', 0)}  [{r['first_seen']}]")


def cmd_serve(args):
    import functools
    import http.server
    import socketserver
    root = os.path.abspath(args.root)
    directory = os.path.join(root, "viewer")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    with socketserver.TCPServer(("127.0.0.1", args.port), handler) as httpd:
        log(f"服务已启动： http://127.0.0.1:{args.port}/")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


def main(argv=None):
    p = argparse.ArgumentParser(prog="bilivault", description="BiliVault — B 站视频弹幕与评论区离线存档")
    p.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="抓取视频并生成离线查看器")
    p_add.add_argument("target", help="BV 号 / av 号 / 视频链接")
    p_add.add_argument("--no-video", action="store_true", help="不下载视频本体")
    p_add.add_argument("--max-pages", type=int, default=0, help="只抓前 N 页评论（调试用）")
    p_add.set_defaults(func=cmd_add)

    p_b = sub.add_parser("build", help="用数据库重建查看器")
    p_b.add_argument("bvid", nargs="?")
    p_b.set_defaults(func=cmd_build)

    p_l = sub.add_parser("list", help="列出所有存档")
    p_l.set_defaults(func=cmd_list)

    p_s = sub.add_parser("serve", help="本地预览（http.server）")
    p_s.add_argument("--port", type=int, default=8000)
    p_s.set_defaults(func=cmd_serve)

    args = p.parse_args(argv)
    try:
        args.func(args)
    except BrokenPipeError:
        pass
    except BiliError as e:
        log(f"接口错误：{e}")
        sys.exit(2)


if __name__ == "__main__":
    main()