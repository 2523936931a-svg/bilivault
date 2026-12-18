# -*- coding: utf-8 -*-
"""BiliVault 命令行入口。

用法：
    python -m bilivault add <BV号|链接>     抓取并生成离线查看器（可重复执行做增量同步）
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
import random
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

from . import render
from .api import BiliClient, BiliError, UA, norm_comment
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


def _crawl_comment_pages(client: BiliClient, aid: int, bvid: str, data_dir: str, max_pages: int = 0) -> dict:
    """把所有一级评论分页写入 data/<bvid>/comments_raw.jsonl，支持断点续抓。

    返回 state：{next_offset, page, done, all_count, seen_offsets, pinned_written, got}
    """
    state_file = os.path.join(data_dir, "crawl_comments.json")
    jsonl_file = os.path.join(data_dir, "comments_raw.jsonl")
    fresh = {"next_offset": "", "page": 0, "done": False, "all_count": 0,
             "seen_offsets": [], "pinned_written": False}
    state = dict(fresh)
    if os.path.exists(state_file) and os.path.exists(jsonl_file):
        try:
            loaded = json.load(open(state_file, "r", encoding="utf-8"))
            if isinstance(loaded, dict) and "next_offset" in loaded:
                state = {**fresh, **loaded}
        except Exception:
            pass
    if state.get("done") and state.get("source") == "browser":
        # 由浏览器端（真实浏览器指纹）抓取完成的 raw 数据，直接进入后续流程
        got = sum(1 for line in open(jsonl_file, encoding="utf-8") if line.strip())
        state["got"] = got
        return state
    if state.get("done"):
        # 上一次全量抓取已结束：这次开始一轮新的同步
        state = dict(fresh)
        open(jsonl_file, "w", encoding="utf-8").close()
    elif not os.path.exists(jsonl_file):
        open(jsonl_file, "w", encoding="utf-8").close()

    if state["page"] > 0:
        log(f"  发现未完成进度：已到第 {state['page']} 页，继续往后抓…"
            f"（想从头重抓请删除 data/{bvid}/crawl_comments.json 与 comments_raw.jsonl）")

    got = 0
    with open(jsonl_file, "r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                got += 1

    pages_this_run = 0
    with open(jsonl_file, "a", encoding="utf-8") as fh:
        while not state["done"]:
            if max_pages and pages_this_run >= max_pages:
                break
            d = client.comments_page(aid, bvid, state["next_offset"])
            replies = d.get("replies") or []
            cursor = d.get("cursor") or {}
            all_count = int(cursor.get("all_count") or state.get("all_count") or 0)
            # 风控识别：被限流时接口会退化成「只给 2~3 条 + is_end=true」的假末页
            if state["page"] == 0 and len(replies) < 10 and all_count > len(replies) + 10:
                raise BiliError("STUB", f"评论接口返回被风控截断（首页仅 {len(replies)} 条 / 共 {all_count} 条），请稍后再试")
            if not state.get("pinned_written"):
                top = d.get("top") or {}
                if isinstance(top, dict) and top.get("upper"):
                    fh.write(json.dumps({"pinned": True, "rank_hot": -2, "r": top["upper"]}, ensure_ascii=False) + "\n")
                trs = d.get("top_replies") or []
                for i, tr in enumerate(trs):
                    fh.write(json.dumps({"pinned": True, "rank_hot": -(len(trs) - i), "r": tr}, ensure_ascii=False) + "\n")
                state["pinned_written"] = True
            base_rank = state["page"] * 20
            for i, r in enumerate(replies):
                fh.write(json.dumps({"pinned": False, "rank_hot": base_rank + i + 1, "r": r}, ensure_ascii=False) + "\n")
            fh.flush()
            state["page"] += 1
            pages_this_run += 1
            got += len(replies)
            state["all_count"] = int(cursor.get("all_count") or state.get("all_count") or 0)
            nxt = ((cursor.get("pagination_reply") or {}).get("next_offset")) or ""
            seen_off = state.setdefault("seen_offsets", [])
            if cursor.get("is_end") or not nxt or nxt in seen_off or state["page"] >= 2500 or not replies:
                state["done"] = True
            else:
                seen_off.append(nxt)
                state["next_offset"] = nxt
            with open(state_file, "w", encoding="utf-8") as sf:
                json.dump(state, sf, ensure_ascii=False)
            if state["page"] % 15 == 0 and not state["done"]:
                time.sleep(random.uniform(4, 9))
            if state["page"] % 5 == 0 or state["done"] or pages_this_run == 1:
                sys.stdout.write(f"\r  第 {state['page']} 页 · 已抓约 {got} 条 / 共约 {state['all_count']} 条")
                sys.stdout.flush()
    sys.stdout.write("\n")
    state["got"] = got
    return state


def cmd_add(args):
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    client = BiliClient(cookie=load_cookie(root), min_interval=args.interval)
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
    log("[1/6] 保存视频元数据、封面、标签…")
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

    # 2) 弹幕：seg.so（protobuf）+ XML 弹幕池（两边取并集）
    log("[2/6] 抓取弹幕（protobuf 分段接口 + XML 弹幕池）…")
    dm_seg = client.danmaku(cid, duration)
    dm_xml = client.danmaku_xml(cid)
    dm_all: dict[str, dict] = {str(d["dmid"]): d for d in dm_seg}
    added_xml = 0
    for d in dm_xml:
        if str(d["dmid"]) not in dm_all:
            dm_all[str(d["dmid"])] = d
            added_xml += 1
    dm_raw = list(dm_all.values())
    new_d, seen_d = store.save_danmaku(bvid, cid, dm_raw)
    log(f"  弹幕 {len(dm_raw)} 条（seg {len(dm_seg)} + XML 补充 {added_xml}；新增 {new_d}）")

    # 3) 一级评论（断点续抓）
    log("[3/6] 抓取全部一级评论（热门排序游标翻页，支持断点续抓）…")
    state = _crawl_comment_pages(client, aid, bvid, data_dir, max_pages=args.max_pages)
    if not state["done"]:
        log(f"  本轮未抓完（进度已保存到第 {state['page']} 页）。再次运行同一条 add 命令即可从断点继续。")
        return

    gone_d = store.finalize_danmaku(bvid, seen_d)
    log(f"  一级评论抓取完成：{state['page']} 页，约 {state['got']} 条（含置顶）；弹幕本轮不可见 {gone_d} 条")

    # 4) 归一化 + 楼中楼（每条主评论的楼中楼结果缓存在 data/<bvid>/sub_cache/<rpid>.json）
    log("[4/6] 解析评论并抓取楼中楼回复…")
    tops: list[dict] = []
    with open(os.path.join(data_dir, "comments_raw.jsonl"), "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                tops.append(json.loads(line))
            except Exception:
                continue

    sub_dir = os.path.join(data_dir, "sub_cache")
    os.makedirs(sub_dir, exist_ok=True)
    emote_urls: dict[str, str] = {}
    all_comments: list[dict] = []
    sub_total = 0

    def _collect_emotes(raw: dict):
        for name, em in ((raw.get("content") or {}).get("emotes") or {}).items():
            u = (em or {}).get("url")
            if u:
                emote_urls[name] = u

    seen_top: set[str] = set()
    for i, ent in enumerate(tops):
        raw = ent.get("r") or {}
        rp = str(raw.get("rpid_str") or raw.get("rpid") or "")
        if rp in seen_top:
            continue  # 同一 rpid 只保留第一条（热门排序优先于后补的时间序）
        seen_top.add(rp)
        nt = norm_comment(raw, is_top=True, rank_hot=ent.get("rank_hot"), pinned=bool(ent.get("pinned")))
        all_comments.append(nt)
        _collect_emotes(raw)
        need = int(nt.get("rcount") or 0)
        if need > 0:
            rpid = nt["rpid"]
            cache_file = os.path.join(sub_dir, f"{rpid}.json")
            subs_raw = None
            if os.path.exists(cache_file):
                try:
                    subs_raw = json.load(open(cache_file, "r", encoding="utf-8"))
                except Exception:
                    subs_raw = None
            if subs_raw is None:
                preview = raw.get("replies") or []
                if len(preview) >= need:
                    subs_raw = preview
                else:
                    subs_raw = client.sub_replies(aid, bvid, rpid, need)
                    seen_sub = {str(x.get("rpid_str") or x.get("rpid")) for x in subs_raw}
                    for p in preview:
                        pid = str(p.get("rpid_str") or p.get("rpid"))
                        if pid not in seen_sub:
                            subs_raw.append(p)
                try:
                    with open(cache_file, "w", encoding="utf-8") as cf:
                        json.dump(subs_raw, cf, ensure_ascii=False)
                except Exception:
                    pass
            for sr in subs_raw:
                sc = norm_comment(sr, is_top=False, root_override=rpid)
                all_comments.append(sc)
                sub_total += 1
                _collect_emotes(sr)
        if (i + 1) % 25 == 0 or i + 1 == len(tops):
            sys.stdout.write(f"\r  已处理主评论 {i + 1}/{len(tops)} · 楼中楼 {sub_total} 条")
            sys.stdout.flush()
    sys.stdout.write("\n")

    # 5) 入库
    log("[5/6] 写入 SQLite 并做快照比对…")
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
    gone_c = store.finalize_comments(bvid, seen_c)
    log(f"  评论总计 {len(all_comments)} 条（新增 {new_c}，本轮不可见 {gone_c}） · 用户 {len(users)} 个")

    # 6) 头像、表情、视频 + 构建查看器
    log("[6/6] 下载头像 / 表情 / 视频并生成离线查看器…")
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

    finished = now_iso()
    store.add_run(bvid, started, finished, new_c, gone_c, new_d, gone_d, note="full")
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
        log(f"{r['bvid']}  {r['status'] or 'normal':8s}  {(r['title'] or '')[:40]:40s}  播放 {stat.get('view', 0)} · 弹幕 {stat.get('danmaku', 0)} · 评论 {stat.get('reply', 0)}  [{r['first_seen']}]")


def cmd_serve(args):
    import functools
    import http.server
    import socketserver
    root = os.path.abspath(args.root)
    directory = os.path.join(root, "viewer")
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=directory)
    socketserver.TCPServer.allow_reuse_address = True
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
    p_add.add_argument("--max-pages", type=int, default=0, help="本次最多再抓 N 页一级评论（可断点续抓）")
    p_add.add_argument("--interval", type=float, default=0.6, help="请求间隔秒数（默认 0.6，遇到 412 会自动冷却重试）")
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