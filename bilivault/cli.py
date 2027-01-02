# -*- coding: utf-8 -*-
"""BiliVault 命令行入口。

用法：
    python -m bilivault add <BV号|链接>     抓取并生成离线查看器（可重复执行做增量同步）
    python -m bilivault build [BV号]        用已有数据重建查看器
    python -m bilivault list                列出所有存档
    python -m bilivault search <关键词>     在所有存档的评论和弹幕里搜索
    python -m bilivault doctor              体检：数据库 / 存档文件 / 查看器完整性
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

from . import __version__, fsutil, render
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


PAGES_FILE_LIMIT = 100 * 1048576  # GitHub Pages / git 单文件上限 100 MB（超过会被拒收）


def _warn_if_oversize(path: str):
    try:
        size = os.path.getsize(path)
    except OSError:
        return
    if size > PAGES_FILE_LIMIT:
        log(f"  ! 视频 {size / 1048576:.1f} MB 超过 GitHub Pages 单文件 100 MB 上限，deploy 会被拒收；"
            "可删除该视频后重新 add 并加 --max-height 720（或更小）")


def _download_video(root: str, bvid: str, page: int = 1, max_height: int = 1080) -> bool:
    data_dir = fsutil.ensure_video_data_dir(root, bvid)
    out_mp4 = os.path.join(data_dir, "video.mp4" if page <= 1 else f"video_p{page}.mp4")
    if os.path.exists(out_mp4) and os.path.getsize(out_mp4) > 10000:
        log(f"  视频已存在，跳过下载（{os.path.getsize(out_mp4) / 1048576:.1f} MB）")
        _warn_if_oversize(out_mp4)
        return True
    yt = shutil.which("yt-dlp") or shutil.which("yt-dlp.exe")
    if not yt:
        log("  ! 没有找到 yt-dlp，跳过视频下载（稍后可重新 add 或手动放入 data/<视频标题_BV号>/video.mp4）")
        return False
    url = f"https://www.bilibili.com/video/{bvid}" + (f"?p={page}" if page > 1 else "")
    cmd = [
        yt, "--no-warnings", "--no-playlist", "--newline",
        "-f", f"bv*[height<={max_height}][ext=mp4]+ba[ext=m4a]/bv*[height<={max_height}]+ba/b[height<={max_height}]",
        "--merge-output-format", "mp4",
        "--remux-video", "mp4",
        "-o", os.path.join(data_dir, f"video{'' if page <= 1 else '_p' + str(page)}.%(ext)s"),
        url,
    ]
    log(f"  yt-dlp 下载视频中（≤{max_height}P）…")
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
                cand = os.path.join(data_dir, fn)
                cur_size = os.path.getsize(out_mp4) if os.path.exists(out_mp4) else -1
                if os.path.getsize(cand) > cur_size:
                    os.replace(cand, out_mp4)
            except Exception:
                pass
    if os.path.exists(out_mp4):
        log(f"  视频就绪：{os.path.getsize(out_mp4) / 1048576:.1f} MB")
        _warn_if_oversize(out_mp4)
        return True
    log("  ! yt-dlp 没有产出视频文件，继续生成纯文字查看器")
    return False


def _crawl_comment_pages(client: BiliClient, aid: int, bvid: str, data_dir: str, max_pages: int = 0) -> dict:
    """把所有一级评论分页写入 data/<视频标题>_<BV号>/comments_raw.jsonl，支持断点续抓。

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
    targets = args.target if isinstance(args.target, (list, tuple)) else [args.target]
    ok = 0
    for t in targets:
        try:
            _add_one(args, root, store, t)
            ok += 1
        except BiliError as e:
            log(f"[{t}] 接口错误：{e}")
        except Exception as e:
            log(f"[{t}] 失败：{e}")
    if len(targets) > 1:
        log(f"全部完成：{ok}/{len(targets)} 个成功")


def _add_one(args, root, store, target):
    client = BiliClient(cookie=load_cookie(root), min_interval=args.interval)
    parsed = BiliClient.parse_input(target)
    started = now_iso()
    view = client.view(bvid=parsed.get("bvid"), aid=parsed.get("aid"))
    bvid, aid = view["bvid"], view["aid"]
    pages = view.get("pages") or []
    cid = view.get("cid") or (pages[0]["cid"] if pages else 0)
    duration = view.get("duration") or 0
    page_no = max(1, int(getattr(args, "page", 1) or 1))
    if page_no > 1 and len(pages) >= page_no:
        cid = pages[page_no - 1].get("cid") or cid
        duration = pages[page_no - 1].get("duration") or duration
        log(f"  多 P 视频：弹幕 / 视频按第 {page_no} P（cid {cid}）抓取")
    data_dir = fsutil.ensure_video_data_dir(root, bvid, view.get("title") or "")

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

    # 4) 归一化 + 楼中楼（每条主评论的楼中楼结果缓存在 data/<视频标题_BV号>/sub_cache/<rpid>.json）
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
        _download_video(root, bvid, page_no, getattr(args, "max_height", 1080))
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
        cnt = store.counts_for(r["bvid"])
        log(f"{r['bvid']}  {r['status'] or 'normal':8s}  {(r['title'] or '')[:40]:40s}  "
            f"播放 {stat.get('view', 0)} · 弹幕 {stat.get('danmaku', 0)} · 评论 {stat.get('reply', 0)}  "
            f"| 已存 弹幕 {cnt['danmaku']} / 评论 {cnt['comments_all']}  [{r['first_seen']}]")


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


def find_git():
    g = shutil.which("git")
    if g:
        return g
    for p in (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files\Git\bin\git.exe",
              r"E:\Openclaw\Git\cmd\git.exe", r"E:\Openclaw\Git\bin\git.exe",
              "/usr/bin/git", "/usr/local/bin/git"):
        if os.path.exists(p):
            return p
    return None


def _sync_tree(src: str, dst: str, keep: set) -> tuple[int, int, int]:
    """把 src 目录树同步到 dst：复制新增/变化的文件，清理 dst 里多余的文件。

    同一磁盘分区优先用硬链接（os.link）指向 src 中的文件，不占额外空间；
    跨分区或不支持硬链接时自动回退为复制。dst 里已存在且内容一致的独立副本也会原地换成硬链接。
    keep 中的顶层名字（如 CNAME / .nojekyll）与 .git 目录会保留。
    返回 (更新数, 硬链接数, 清理数)。
    """
    os.makedirs(dst, exist_ok=True)
    src_set = set()
    copied = 0
    linked = 0
    for dirpath, dirnames, filenames in os.walk(src):
        rel = os.path.relpath(dirpath, src)
        rel = "" if rel == "." else rel
        for d in dirnames:
            os.makedirs(os.path.join(dst, rel, d), exist_ok=True)
        for fn in filenames:
            s = os.path.join(dirpath, fn)
            relf = os.path.normpath(os.path.join(rel, fn))
            src_set.add(relf)
            dpath = os.path.join(dst, relf)
            try:
                if os.path.exists(dpath) and os.path.samefile(s, dpath):
                    continue  # 已经是同一份文件（硬链接）
            except OSError:
                pass
            try:
                same = (os.path.exists(dpath) and os.path.getsize(dpath) == os.path.getsize(s)
                        and int(os.path.getmtime(dpath)) == int(os.path.getmtime(s)))
            except OSError:
                same = False
            if same:
                # 内容一致但仍是独立副本：原地换成硬链接去重，跨盘失败则保持原样
                if fsutil.try_hardlink(s, dpath):
                    linked += 1
                continue
            copied += 1
            if fsutil.link_or_copy(s, dpath) == "link":
                linked += 1
    removed = 0
    for dirpath, dirnames, filenames in os.walk(dst):
        rel = os.path.relpath(dirpath, dst)
        rel = "" if rel == "." else rel
        if rel == "":
            dirnames[:] = [d for d in dirnames if d != ".git" and d not in keep]
        for fn in filenames:
            if rel == "" and fn in keep:
                continue
            relf = os.path.normpath(os.path.join(rel, fn))
            if relf not in src_set:
                try:
                    os.remove(os.path.join(dirpath, fn))
                    removed += 1
                except OSError:
                    pass
    return copied, linked, removed


def cmd_deploy(args):
    root = os.path.abspath(args.root)
    viewer = os.path.join(root, "viewer")
    if not os.path.exists(os.path.join(viewer, "index.html")):
        log("viewer/ 尚未生成，请先运行 build")
        return
    pages = args.dir if os.path.isabs(args.dir) else os.path.join(root, args.dir)
    copied, linked, removed = _sync_tree(viewer, pages, {".git", "CNAME", ".nojekyll"})
    log(f"已同步 viewer/ → {pages}（更新 {copied} 个文件，硬链接 {linked} 个，清理 {removed} 个多余文件）")
    if args.no_git:
        return
    git = find_git()
    if not git:
        log("! 没有找到 git，跳过提交与推送（文件已同步）")
        return
    if not os.path.exists(os.path.join(pages, ".git")):
        log("! 目标目录不是 git 仓库（缺少 .git），仅完成文件同步")
        return
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"

    def run(*a):
        return subprocess.run([git, "-C", pages, *a], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env)

    run("add", "-A")
    st = run("status", "--porcelain")
    if not (st.stdout or "").strip():
        log("没有文件变化，无需提交")
        return
    msg = args.message or f"deploy: update viewer ({datetime.now(BJ_TZ).strftime('%Y-%m-%d %H:%M')})"
    cm = run("commit", "-m", msg)
    if cm.returncode != 0:
        cm = run("-c", "user.name=bilivault", "-c", "user.email=bilivault@users.noreply.github.com", "commit", "-m", msg)
    if cm.returncode != 0:
        log("! git commit 失败：" + ((cm.stderr or cm.stdout or "").strip()[-300:]))
        return
    log("已提交：" + msg)
    if args.no_push:
        return
    tries = max(1, int(getattr(args, "push_retries", 3) or 1))
    push = None
    for attempt in range(1, tries + 1):
        push = run("push", "origin", args.branch)
        if push.returncode == 0:
            break
        err = (push.stderr or push.stdout or "").strip()
        if attempt < tries:
            wait = 3 * attempt
            log(f"! git push 第 {attempt}/{tries} 次失败（网络抖动？），{wait} 秒后重试：{err[-160:]}")
            time.sleep(wait)
    if push.returncode != 0:
        log("! git push 失败：" + ((push.stderr or push.stdout or "").strip()[-400:]))
        log("  提交已在本地 _pages 里，网络恢复后重新 deploy 或手动 git push 即可")
        return
    log(f"已推送到 origin/{args.branch}，稍等片刻 GitHub Pages 会自动更新")


def cmd_sync(args):
    """刷新所有存档的元数据（播放/点赞等），并检测原视频是否已下架。"""
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    client = BiliClient(cookie=load_cookie(root), min_interval=args.interval)
    rows = store.list_videos()
    if args.limit:
        rows = rows[:args.limit]
    if not rows:
        log("还没有存档。")
        return
    down = 0
    for r in rows:
        bvid = r["bvid"]
        try:
            view = client.view(bvid=bvid)
        except BiliError as e:
            msg = str(e)
            if str(e.code) in ("-404", "-403", "-400", "62002", "62004") or "404" in msg or "下架" in msg or "不存在" in msg:
                if (r["status"] or "normal") != "notfound":
                    store.mark_video_status(bvid, "notfound")
                    log(f"{bvid}  已无法访问 → 标记为「已下架」，本地快照保留")
                else:
                    log(f"{bvid}  仍不可访问（已下架）")
                down += 1
            else:
                log(f"{bvid}  刷新失败（{e}），保持原状态")
            continue
        store.save_video(view)
        tags = _fetch_tags(client, bvid)
        if tags:
            store.set_tags(bvid, tags)
        stat = view.get("stat") or {}
        log(f"{bvid}  元数据已刷新：播放 {stat.get('view')} · 弹幕 {stat.get('danmaku')} · 评论 {stat.get('reply')}")
    for r in store.list_videos():
        render.build_video(store, root, r["bvid"])
    render.build_library(store, root)
    log(f"同步完成：{len(rows)} 个存档（其中不可访问 {down} 个），已重建查看器")


def _fmt_ts(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), BJ_TZ).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return "-"


def _fmt_duration(sec) -> str:
    sec = int(sec or 0)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _snippet(text: str, kw: str, width: int = 80) -> str:
    """把一段文本压成单行，并在关键词附近截取上下文。"""
    s = " ".join(str(text or "").split())
    if not s:
        return ""
    if len(s) <= width:
        return s
    pos = s.lower().find((kw or "").lower())
    if pos < 0:
        return s[:width] + "…"
    start = max(0, pos - max(0, width - len(kw)) // 2)
    end = min(len(s), start + width)
    start = max(0, end - width)
    return ("…" if start > 0 else "") + s[start:end] + ("…" if end < len(s) else "")


def cmd_search(args):
    """跨存档搜索评论与弹幕（子串匹配，不区分 ASCII 大小写）。"""
    root = os.path.abspath(args.root)
    kw = (args.keyword or "").strip()
    if not kw:
        log("请提供要搜索的关键词。")
        return
    store = Store(os.path.join(root, "archive.db"))
    res = store.search(kw, bvid=args.bvid, scope=args.scope, limit=args.limit)
    if args.json:
        log(json.dumps(res, ensure_ascii=False, indent=1))
        return
    if not res["comment_total"] and not res["danmaku_total"]:
        log(f"没有找到包含「{kw}」的评论或弹幕。")
        return
    truncated = res["comment_total"] > len(res["comments"]) or res["danmaku_total"] > len(res["danmaku"])
    log(f"搜索「{kw}」：匹配评论 {res['comment_total']} 条、弹幕 {res['danmaku_total']} 条"
        + (f"（每类最多显示 {args.limit} 条，可用 --limit 调整）" if truncated else ""))
    if res["comments"]:
        log("")
        log(f"── 评论（共 {res['comment_total']} 条）──")
        for i, c in enumerate(res["comments"], 1):
            badges = ["主评论" if c.get("is_top") else "楼中楼"]
            if c.get("gone_at"):
                badges.append("已消失")
            loc = f" · IP {c['ip_location']}" if c.get("ip_location") else ""
            log(f"{i:>2}. 《{_snippet(c.get('title'), kw, 34)}》 @{c.get('uname') or '匿名用户'}"
                f" · 赞 {c.get('like_count') or 0} · {_fmt_ts(c.get('ctime'))}{loc} · {'/'.join(badges)}")
            log(f"    {_snippet(c.get('message'), kw, 96)}")
    if res["danmaku"]:
        log("")
        log(f"── 弹幕（共 {res['danmaku_total']} 条）──")
        for i, d in enumerate(res["danmaku"], 1):
            t = max(0, int(d.get("progress_ms") or 0) // 1000)
            h, rem = divmod(t, 3600)
            m, s = divmod(rem, 60)
            stamp = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
            gone = " · 已消失" if d.get("gone_at") else ""
            log(f"{i:>2}. [{stamp}] 《{_snippet(d.get('title'), kw, 34)}》{gone}")
            log(f"    {_snippet(d.get('content'), kw, 96)}")


def cmd_doctor(args):
    """体检：检查数据库完整性、每条存档的数据文件与查看器是否齐全，并给出修复建议。"""
    root = os.path.abspath(args.root)
    db_path = os.path.join(root, "archive.db")
    if not os.path.exists(db_path):
        log(f"! 找不到数据库：{db_path}（还没有存档，先运行 python -m bilivault add <BV号>）")
        return
    store = Store(db_path)
    problems: list[str] = []
    warnings: list[str] = []
    try:
        integrity = store.db.execute("PRAGMA integrity_check").fetchone()[0]
    except Exception as e:
        integrity = str(e)
    log(f"数据库：{db_path}（{os.path.getsize(db_path) / 1048576:.1f} MB）· integrity_check = {integrity}")
    if integrity != "ok":
        problems.append(f"SQLite integrity_check 未通过：{integrity}")
    rows = store.list_videos()
    total_dm = total_c = 0
    for r in rows:
        bvid = r["bvid"]
        cnt = store.counts_for(bvid)
        total_dm += cnt["danmaku"]
        total_c += cnt["comments_all"]
        data_dir = fsutil.find_video_data_dir(root, bvid, r["title"] or "")
        if not data_dir:
            problems.append(f"{bvid}：缺少 data/<视频标题>_{bvid} 目录")
        else:
            if not os.path.exists(os.path.join(data_dir, "cover.jpg")):
                warnings.append(f"{bvid}：缺少封面 cover.jpg")
            vid = os.path.join(data_dir, "video.mp4")
            if not os.path.exists(vid) or os.path.getsize(vid) <= 10000:
                warnings.append(f"{bvid}：没有本地视频文件（纯文字存档）")
            elif os.path.getsize(vid) > PAGES_FILE_LIMIT:
                warnings.append(f"{bvid}：视频 {os.path.getsize(vid) / 1048576:.1f} MB 超过 GitHub Pages 100 MB 上限，"
                                "deploy 会被拒收，可用 --max-height 720 重新下载")
        vdir = os.path.join(root, "viewer", "v", bvid)
        if not os.path.exists(os.path.join(vdir, "index.html")):
            problems.append(f"{bvid}：查看器未构建（缺少 viewer/v/{bvid}/index.html），运行 build 可修复")
        elif not os.path.exists(os.path.join(vdir, "data.js")):
            problems.append(f"{bvid}：查看器缺少 data.js，运行 build 可修复")
        flag = "已下架" if (r["status"] or "normal") == "notfound" else "正常"
        log(f"  {bvid}  [{flag}]  《{(r['title'] or '')[:30]}》  弹幕 {cnt['danmaku']} · "
            f"评论 {cnt['comments_all']}（一级 {cnt['comments_top']} + 楼中楼 {cnt['comments_sub']}）· "
            f"已消失 {cnt['comments_gone'] + cnt['danmaku_gone']}")
    data_root = os.path.join(root, "data")
    if os.path.isdir(data_root):
        known = {r["bvid"] for r in rows}
        orphan_dirs = []
        for d in sorted(os.listdir(data_root)):
            path = os.path.join(data_root, d)
            if not os.path.isdir(path) or d in ("avatars", "emotes"):
                continue
            bv = fsutil.bvid_from_dirname(d)
            if not bv or bv not in known:
                orphan_dirs.append(d)
        if orphan_dirs:
            warnings.append("data/ 下有未入库的存档目录：" + "、".join(orphan_dirs))
    lib_js = os.path.join(root, "viewer", "library.js")
    if rows and not os.path.exists(lib_js):
        problems.append("viewer/library.js 不存在（存档库首页未构建），运行 build 可修复")
    elif rows:
        try:
            txt = open(lib_js, "r", encoding="utf-8").read()
        except Exception:
            txt = ""
        missing = [r["bvid"] for r in rows if r["bvid"] not in txt]
        if missing:
            problems.append("viewer/library.js 里缺少存档：" + "、".join(missing) + "（运行 build 可修复）")
    log("")
    log(f"汇总：{len(rows)} 条存档 · 弹幕 {total_dm} 条 · 评论 {total_c} 条 · 问题 {len(problems)} 个 · 提醒 {len(warnings)} 条")
    for p in problems:
        log("  [问题] " + p)
    for w in warnings:
        log("  [提醒] " + w)
    if not problems and not warnings:
        log("一切正常，项目很健康。")


def cmd_export(args):
    root = os.path.abspath(args.root)
    store = Store(os.path.join(root, "archive.db"))
    data = store.load_viewer_data(args.bvid)
    if not data:
        log(f"数据库里没有 {args.bvid} 的存档")
        return
    v = data["video"]
    stat = v.get("stat") or {}
    owner_name = v.get("owner_name") or ""
    owner_mid = v.get("owner_mid") or ""
    if args.format == "json":
        out_obj = {
            "meta": {k: v.get(k) for k in ("bvid", "aid", "cid", "title", "description", "pubdate", "duration",
                                           "tname", "owner_mid", "owner_name", "status", "first_seen", "last_seen")},
            "stat": stat, "counts": data["counts"], "comments": data["comments"],
            "danmaku": data["danmaku"], "runs": data["runs"],
        }
        text = json.dumps(out_obj, ensure_ascii=False, indent=1)
        default_out = os.path.join(root, "export", f"{v['bvid']}.json")
    else:
        L = []
        L.append(f"# {v.get('title') or v['bvid']}")
        L.append("")
        L.append(f"- BV：{v['bvid']} · AV {v.get('aid')} · UP：{owner_name}（UID {owner_mid}）")
        L.append(f"- 发布：{_fmt_ts(v.get('pubdate'))} · 时长 {_fmt_duration(v.get('duration'))} · 分区 {v.get('tname') or '-'}")
        L.append(f"- 原始数据：播放 {stat.get('view', 0)} · 弹幕 {stat.get('danmaku', 0)} · 评论 {stat.get('reply', 0)} · 点赞 {stat.get('like', 0)} · 投币 {stat.get('coin', 0)} · 收藏 {stat.get('favorite', 0)} · 分享 {stat.get('share', 0)}")
        c = data["counts"]
        L.append(f"- 离线存档：一级评论 {c['comments_top']} 条 · 含楼中楼共 {c['comments_all']} 条 · 弹幕 {c['danmaku']} 条 · 采集于 {str(v.get('last_seen') or '')[:16].replace('T', ' ')}")
        L.append("")
        L.append("## 简介")
        L.append("")
        L.append((v.get("description") or "（空）").strip())
        L.append("")
        tags = []
        try:
            tags = json.loads(v.get("tags_json") or "[]")
        except Exception:
            pass
        if tags:
            L.append("## 标签")
            L.append("")
            L.append(" · ".join(tags))
            L.append("")
        top = data["comments"][: args.top] if args.top else data["comments"]
        L.append(f"## 评论（前 {len(top)} 条主评论，共 {len(data['comments'])} 条）")
        L.append("")
        for i, cm in enumerate(top, 1):
            badges = []
            if str(cm.get("mid")) == str(owner_mid):
                badges.append("UP")
            if cm.get("level"):
                badges.append("LV%s" % cm["level"])
            if cm.get("vip"):
                badges.append("大会员")
            badges.append("赞 %s" % (cm.get("like") or 0))
            if cm.get("pinned"):
                badges.append("置顶")
            L.append(f"### {i}. {cm.get('name') or '匿名用户'}（{' · '.join(badges)}）")
            L.append("")
            cm_loc = cm.get("location") or cm.get("loc") or ""
            loc = (" · IP属地：" + cm_loc) if cm_loc else ""
            L.append(f"_{_fmt_ts(cm.get('ctime'))}{loc}_")
            L.append("")
            cm_msg = cm.get("message") if cm.get("message") is not None else cm.get("msg")
            for line in (str(cm_msg or "").splitlines() or [""]):
                L.append("> " + line)
            L.append("")
            for r in (cm.get("replies") or []):
                r_loc = r.get("location") or r.get("loc") or ""
                rloc = (" · IP属地：" + r_loc) if r_loc else ""
                r_msg = r.get("message") if r.get("message") is not None else r.get("msg")
                L.append(f"- **{r.get('name') or '匿名用户'}**（赞 {r.get('like') or 0} · {_fmt_ts(r.get('ctime'))}{rloc}）：{str(r_msg or '').replace(chr(10), ' ')}")
            if cm.get("replies"):
                L.append("")
        if args.with_danmaku:
            L.append(f"## 弹幕（{len(data['danmaku'])} 条）")
            L.append("")
            for d in data["danmaku"]:
                mm = int(d[0]) // 60000
                ss = (int(d[0]) // 1000) % 60
                L.append(f"- `{mm:02d}:{ss:02d}` {d[5]}")
            L.append("")
        text = "\n".join(L)
        default_out = os.path.join(root, "export", f"{v['bvid']}.md")
    out = args.out or default_out
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(text)
    log(f"已导出：{out}（{len(text):,} 字符）")


def _import_browser_one(root: str, data: dict, bvid_arg: str = "") -> str:
    """把一份 browser-crawl.js 导出的 dict 落盘成 add 可复用的 raw / sub_cache，返回日志文本。"""
    bvid = str(data.get("bvid") or bvid_arg or "").strip()
    if not bvid:
        raise ValueError("JSON 里没有 bvid，请用 --bvid 指定")
    tops = data.get("tops") or []
    subs = data.get("subs") or {}
    if not tops:
        raise ValueError("JSON 里没有 tops（一级评论），无法导入")
    data_dir = fsutil.ensure_video_data_dir(root, bvid)
    sub_dir = os.path.join(data_dir, "sub_cache")
    os.makedirs(sub_dir, exist_ok=True)
    jsonl_file = os.path.join(data_dir, "comments_raw.jsonl")
    got = 0
    with open(jsonl_file, "w", encoding="utf-8") as fh:
        for ent in tops:
            if not isinstance(ent, dict):
                continue
            raw = ent.get("r") if isinstance(ent.get("r"), dict) else ent
            if not isinstance(raw, dict) or not (raw.get("rpid") or raw.get("rpid_str")):
                continue
            fh.write(json.dumps({"pinned": bool(ent.get("pinned")),
                                 "rank_hot": ent.get("rank_hot"),
                                 "r": raw}, ensure_ascii=False) + "\n")
            got += 1
    sub_n = 0
    sub_total = 0
    for root_rpid, replies in (subs or {}).items():
        if not isinstance(replies, list):
            continue
        with open(os.path.join(sub_dir, f"{root_rpid}.json"), "w", encoding="utf-8") as f:
            json.dump(replies, f, ensure_ascii=False)
        sub_n += 1
        sub_total += len(replies)
    state = {
        "next_offset": "", "page": max(1, (got + 19) // 20), "done": True,
        "all_count": int(data.get("all_count") or 0), "seen_offsets": [],
        "pinned_written": True, "source": "browser", "got": got,
    }
    with open(os.path.join(data_dir, "crawl_comments.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    return (f"[{bvid}] 已导入浏览器抓取结果：一级评论 {got} 条，楼中楼 {sub_n} 组 / {sub_total} 条\n"
            f"  数据目录：{data_dir}\n"
            f"  下一步：  python -m bilivault add {bvid}")


def _read_import_file(src: str):
    """读取单个 JSON，或 zip（zip 里可放多份导出 JSON，便于一次导入多条存档）。返回 ([(名字, dict)], 错误)。"""
    if src.lower().endswith(".zip"):
        import zipfile
        try:
            out = []
            with zipfile.ZipFile(src) as zf:
                for name in zf.namelist():
                    base = os.path.basename(name)
                    if not base.lower().endswith(".json") or base.startswith(".") or "__MACOSX" in name:
                        continue
                    try:
                        out.append((name, json.loads(zf.read(name).decode("utf-8-sig"))))
                    except Exception as e:
                        log(f"跳过 {name}：读取失败（{e}）")
            return out, ("" if out else "zip 里没有找到可导入的 JSON 文件")
        except Exception as e:
            return [], f"读取 zip 失败：{e}"
    try:
        with open(src, "r", encoding="utf-8-sig") as f:
            return [("", json.load(f))], ""
    except Exception as e:
        return [], f"读取失败（不是合法 JSON？）：{e}"


def cmd_import_browser(args):
    """导入 tools/browser-crawl.js 在浏览器里导出的评论 JSON（或包含多份 JSON 的 zip）。"""
    root = os.path.abspath(args.root)
    src = os.path.abspath(args.file)
    if not os.path.exists(src):
        log(f"找不到文件：{src}")
        return
    items, err = _read_import_file(src)
    if err:
        log(err)
        return
    ok = 0
    for name, data in items:
        label = name or os.path.basename(src)
        if not isinstance(data, dict):
            log(f"[{label}] 不是有效的评论导出 JSON（顶层应为对象），已跳过")
            continue
        try:
            log(_import_browser_one(root, data, args.bvid if len(items) == 1 else ""))
            ok += 1
        except ValueError as e:
            log(f"[{label}] {e}")
    if len(items) > 1:
        log(f"共导入 {ok}/{len(items)} 个文件")


def main(argv=None):
    p = argparse.ArgumentParser(prog="bilivault", description="BiliVault — B 站视频弹幕与评论区离线存档")
    p.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    p.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="抓取视频并生成离线查看器（可一次给多个）")
    p_add.add_argument("target", nargs="+", help="BV 号 / av 号 / 视频链接（可一次多个）")
    p_add.add_argument("--no-video", action="store_true", help="不下载视频本体")
    p_add.add_argument("--page", type=int, default=1, help="多 P 视频抓第几 P 的弹幕/视频（默认 1）")
    p_add.add_argument("--max-height", type=int, default=1080,
                       help="视频最大高度（默认 1080；文件超过 GitHub Pages 100MB 上限时可用 720）")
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

    p_d = sub.add_parser("deploy", help="把 viewer/ 同步到 _pages 并推送到 GitHub Pages")
    p_d.add_argument("--dir", default="_pages", help="Pages 工作副本目录（默认 _pages）")
    p_d.add_argument("--branch", default="gh-pages", help="推送分支（默认 gh-pages）")
    p_d.add_argument("--message", default="", help="git commit 说明")
    p_d.add_argument("--no-push", action="store_true", help="只提交不推送")
    p_d.add_argument("--no-git", action="store_true", help="只同步文件，不操作 git")
    p_d.add_argument("--push-retries", type=int, default=3, help="git push 失败时自动重试次数（默认 3，应对网络抖动）")
    p_d.set_defaults(func=cmd_deploy)

    p_sy = sub.add_parser("sync", help="刷新所有存档的元数据并检测原视频是否已下架")
    p_sy.add_argument("--limit", type=int, default=0, help="只刷新最近 N 个存档")
    p_sy.add_argument("--interval", type=float, default=1.2, help="请求间隔秒数（默认 1.2）")
    p_sy.set_defaults(func=cmd_sync)

    p_e = sub.add_parser("export", help="把某个存档导出为 Markdown / JSON")
    p_e.add_argument("bvid")
    p_e.add_argument("--format", choices=["md", "json"], default="md")
    p_e.add_argument("--top", type=int, default=100, help="Markdown 里导出的主评论数（0 = 全部，默认 100）")
    p_e.add_argument("--with-danmaku", action="store_true", help="Markdown 里附带弹幕列表")
    p_e.add_argument("--out", default="", help="输出文件路径（默认 export/<bvid>.md|json）")
    p_e.set_defaults(func=cmd_export)

    p_se = sub.add_parser("search", help="在所有存档的评论和弹幕里搜索关键词")
    p_se.add_argument("keyword", help="要搜索的关键词（子串匹配，不区分 ASCII 大小写）")
    p_se.add_argument("--bvid", default="", help="只搜索某个 BV 号")
    p_se.add_argument("--scope", choices=["all", "comment", "danmaku"], default="all", help="搜索范围（默认全部）")
    p_se.add_argument("--limit", type=int, default=20, help="每类最多显示多少条（默认 20）")
    p_se.add_argument("--json", action="store_true", help="输出 JSON，便于脚本处理")
    p_se.set_defaults(func=cmd_search)

    p_doc = sub.add_parser("doctor", help="体检：检查数据库、存档文件与查看器是否完整")
    p_doc.set_defaults(func=cmd_doctor)

    p_ib = sub.add_parser("import-browser", help="导入 tools/browser-crawl.js 导出的评论 JSON / zip，供 add 直接复用")
    p_ib.add_argument("file", help="浏览器导出的 bilivault-<BV号>-comments.json，或包含多份导出 JSON 的 .zip")
    p_ib.add_argument("--bvid", default="", help="JSON 里缺 bvid 时手动指定")
    p_ib.set_defaults(func=cmd_import_browser)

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