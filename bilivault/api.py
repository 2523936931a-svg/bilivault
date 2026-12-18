# -*- coding: utf-8 -*-
"""B 站公开 Web 接口的最小抓取客户端（仅标准库）。

只做个人离线备份用途：单账号、低频率、失败退避。
"""
from __future__ import annotations

import gzip
import json
import math
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone

BJ_TZ = timezone(timedelta(hours=8))
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

CHECK_BV = re.compile(r"(BV[1-9A-HJ-NP-Za-km-z]{10})")
CHECK_AV = re.compile(r"av(\d+)", re.I)


def now_iso() -> str:
    return datetime.now(BJ_TZ).strftime("%Y-%m-%dT%H:%M:%S%z")


class BiliError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(f"[{code}] {message}")
        self.code = code
        self.message = message


class BiliClient:
    """带节流和退避的 B 站接口客户端。"""

    def __init__(self, cookie: str = "", min_interval: float = 0.6, timeout: int = 20):
        self.cookie = (cookie or "").strip()
        self.min_interval = min_interval
        self.timeout = timeout
        self._last = 0.0
        self.request_count = 0
        self._cooldown_until = 0.0
        self._seeded = False

    # ---------- low level ----------
    def _throttle(self):
        now = time.time()
        if self._cooldown_until > now:
            wait_c = self._cooldown_until - now
            print(f"\n  [冷却] 触发风控，等待 {wait_c:.0f}s 后继续…", flush=True)
            time.sleep(wait_c)
        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait + random.uniform(0, 0.12))
        self._last = time.monotonic()

    def seed_cookie(self) -> None:
        """匿名用户也先领一个 buvid3/buvid4（finger/spi），可明显降低 412 风控概率。"""
        if self._seeded:
            return
        self._seeded = True
        if "buvid3=" in self.cookie:
            return
        try:
            data = self.get_json("https://api.bilibili.com/x/frontend/finger/spi", retries=2)
            d = data.get("data") or {}
            if d.get("b_3"):
                extra = f"buvid3={d.get('b_3', '')}; buvid4={d.get('b_4', '')}"
                self.cookie = (self.cookie + "; " + extra) if self.cookie else extra
        except Exception:
            pass

    def _cool_down(self, seconds: float):
        self._cooldown_until = max(self._cooldown_until, time.time() + seconds)

    def get_bytes(self, url: str, referer: str = "https://www.bilibili.com/",
                  params: dict | None = None, retries: int = 4) -> bytes:
        if params:
            sep = "&" if "?" in url else "?"
            url = url + sep + urllib.parse.urlencode(params)
        self.seed_cookie()
        last_err = None
        for attempt in range(retries + 1):
            headers = {
                "User-Agent": UA,
                "Referer": referer,
                "Accept": "*/*",
                "Accept-Language": "zh-CN,zh;q=0.9",
                "Accept-Encoding": "gzip, deflate",
                "Origin": "https://www.bilibili.com",
            }
            if self.cookie:
                headers["Cookie"] = self.cookie
            self._throttle()
            self.request_count += 1
            req = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    body = resp.read()
                    enc = (resp.headers.get("Content-Encoding") or "").lower()
                    if enc == "gzip":
                        body = gzip.decompress(body)
                    elif enc == "deflate":
                        try:
                            body = zlib.decompress(body)
                        except zlib.error:
                            body = zlib.decompress(body, -zlib.MAX_WBITS)
                    return body
            except urllib.error.HTTPError as e:
                last_err = e
                if e.code == 304:
                    # B 站 CDN 偶尔对重复请求回 304：加随机参数破缓存后重试
                    sep = "&" if "?" in url else "?"
                    base = url.split("&_r=")[0]
                    url = f"{base}{sep}_r={random.randint(100000, 999999)}"
                    time.sleep(0.5 + random.uniform(0, 0.8))
                    continue
                if e.code == 412:
                    # 风控：全局冷却时间逐步拉长（60s → 120s → 180s …）
                    self._cool_down(min(240, 60 * (attempt + 1)))
                    continue
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(min(30, 2.2 * (2 ** attempt)) + random.uniform(0, 1))
                    continue
                raise
            except Exception as e:  # timeout / connection reset ...
                last_err = e
                time.sleep(min(20, 1.5 * (2 ** attempt)) + random.uniform(0, 0.8))
        raise BiliError("NET", f"请求失败: {last_err}")

    def get_json(self, url: str, referer: str = "https://www.bilibili.com/",
                 params: dict | None = None, retries: int = 4) -> dict:
        for attempt in range(6):
            data = json.loads(self.get_bytes(url, referer, params, retries).decode("utf-8", "replace"))
            code = data.get("code")
            if code in (0, None):
                return data
            if code in (-412, -799, -509):
                self._cool_down(min(240, 60 * (attempt + 1)))
                continue
            raise BiliError(code, str(data.get("message") or data.get("msg") or ""))
        raise BiliError(-412, "接口持续风控（code -412）")

    # ---------- helpers ----------
    @staticmethod
    def parse_input(text: str) -> dict:
        """把 BV 号 / av 号 / 链接 / 短链解析成 {bvid} 或 {aid}。"""
        text = (text or "").strip()
        m = CHECK_BV.search(text)
        if m:
            return {"bvid": m.group(1)}
        m = CHECK_AV.search(text)
        if m:
            return {"aid": int(m.group(1))}
        raise ValueError("没有在输入里找到 BV 号或 av 号")

    # ---------- APIs ----------
    def view(self, bvid: str | None = None, aid: int | None = None) -> dict:
        params = {"bvid": bvid} if bvid else {"aid": aid}
        data = self.get_json("https://api.bilibili.com/x/web-interface/view", params=params)
        return data["data"]

    def danmaku(self, cid: int, duration: int) -> list[dict]:
        """拉取某个 cid 的全部弹幕（protobuf 分段接口，每段 6 分钟）。"""
        total = int(duration or 0)
        max_seg = max(1, math.ceil(total / 360) + 1)
        out: dict[str, dict] = {}
        empty_streak = 0
        for seg in range(1, max_seg + 3):
            try:
                raw = self.get_bytes(
                    "https://api.bilibili.com/x/v2/dm/web/seg.so",
                    params={"type": 1, "oid": cid, "segment_index": seg},
                    retries=2,
                )
            except BiliError as e:
                # 分段无弹幕（或超出范围）时，B 站会返回 HTTP 304 / Bili-Status-Code -304
                if "304" in str(e):
                    break
                raise
            if not raw:
                empty_streak += 1
                if empty_streak >= 2 or seg > max_seg:
                    break
                continue
            items = parse_danmaku_seg(raw)
            if not items:
                empty_streak += 1
                if empty_streak >= 2 or seg > max_seg:
                    break
                continue
            empty_streak = 0
            for it in items:
                out[it["dmid"]] = it
            if seg > max_seg:
                break
        return list(out.values())

    def danmaku_xml(self, cid: int) -> list[dict]:
        """旧版 XML 弹幕池（x/v1/dm/list.so），作为 seg.so 的补充（单段池上限更高）。"""
        try:
            raw = self.get_bytes(f"https://api.bilibili.com/x/v1/dm/list.so?oid={cid}", retries=2)
        except Exception:
            return []
        return parse_danmaku_xml(raw)

    def comments_page(self, aid: int, bvid: str, offset: str = "") -> dict:
        """评论主列表的一页（「热门」排序，游标分页）。返回 data 字段。"""
        referer = f"https://www.bilibili.com/video/{bvid}/"
        params = {"oid": aid, "type": 1, "mode": 3, "plat": 1, "web_location": 1315875}
        if offset:
            params["pagination_str"] = json.dumps({"offset": offset}, separators=(",", ":"))
        data = self.get_json("https://api.bilibili.com/x/v2/reply/main", referer=referer, params=params)
        return data.get("data") or {}

    def comments_all(self, aid: int, bvid: str, progress=None, max_pages: int = 0) -> list[dict]:
        """按「热门」游标翻页抓取全部一级评论，并合并置顶评论。"""
        referer = f"https://www.bilibili.com/video/{bvid}/"
        offset = ""
        seen_offsets = set()
        tops: list[dict] = []
        pinned: list[dict] = []
        page_no = 0
        while True:
            page_no += 1
            if max_pages and page_no > max_pages:
                break
            params = {"oid": aid, "type": 1, "mode": 3, "plat": 1, "web_location": 1315875}
            if offset:
                params["pagination_str"] = json.dumps({"offset": offset}, separators=(",", ":"))
            data = self.get_json("https://api.bilibili.com/x/v2/reply/main", referer=referer, params=params)
            d = data.get("data") or {}
            replies = d.get("replies") or []
            cursor = d.get("cursor") or {}
            if page_no == 1:
                if isinstance(d.get("top"), dict) and d["top"].get("upper"):
                    pinned.append(d["top"]["upper"])
                for tr in d.get("top_replies") or []:
                    pinned.append(tr)
            for i, r in enumerate(replies):
                r["_rank_hot"] = (page_no - 1) * 20 + i + 1
                tops.append(r)
            if progress:
                progress(page_no, len(tops), cursor.get("all_count") or 0)
            if cursor.get("is_end"):
                break
            nxt = ((cursor.get("pagination_reply") or {}).get("next_offset")) or ""
            if not nxt or nxt in seen_offsets:
                break
            seen_offsets.add(nxt)
            offset = nxt
            if page_no >= 2500:
                break
        # 置顶评论：排到最前并去重
        seen = {str(r.get("rpid_str") or r.get("rpid")) for r in pinned}
        tops = pinned + [r for r in tops if str(r.get("rpid_str") or r.get("rpid")) not in seen]
        for i, r in enumerate(tops):
            if i < len(pinned):
                r["_rank_hot"] = -(len(pinned) - i)
                r["_pinned"] = True
        return tops

    def sub_replies(self, aid: int, bvid: str, root: str, count: int) -> list[dict]:
        """抓取某条主评论下的全部楼中楼。"""
        if count <= 0:
            return []
        referer = f"https://www.bilibili.com/video/{bvid}/"
        out: list[dict] = []
        pn = 1
        while len(out) < count and pn <= 300:
            data = self.get_json(
                "https://api.bilibili.com/x/v2/reply/reply",
                referer=referer,
                params={"oid": aid, "type": 1, "root": root, "pn": pn, "ps": 20, "web_location": 333.788},
            )
            d = data.get("data") or {}
            reps = d.get("replies") or []
            if not reps:
                break
            for r in reps:
                if str(r.get("rpid_str") or r.get("rpid")) not in {str(x.get("rpid_str") or x.get("rpid")) for x in out}:
                    out.append(r)
            page = d.get("page") or {}
            total = int(page.get("count") or count)
            if len(out) >= total or len(out) >= count:
                break
            pn += 1
            time.sleep(random.uniform(0.3, 0.8))
        return out


# ---------- protobuf (DanmakuElem) ----------

def _varint(buf: bytes, i: int):
    result = 0
    shift = 0
    while True:
        b = buf[i]
        i += 1
        result |= (b & 0x7F) << shift
        if not (b & 0x80):
            return result, i
        shift += 7


def _parse_msg(buf: bytes) -> list[tuple[int, int, object]]:
    i, n, out = 0, len(buf), []
    while i < n:
        tag, i = _varint(buf, i)
        field, wire = tag >> 3, tag & 7
        if wire == 0:
            v, i = _varint(buf, i)
            out.append((field, wire, v))
        elif wire == 2:
            ln, i = _varint(buf, i)
            out.append((field, wire, buf[i:i + ln]))
            i += ln
        elif wire == 1:
            out.append((field, wire, buf[i:i + 8]))
            i += 8
        elif wire == 5:
            out.append((field, wire, buf[i:i + 4]))
            i += 4
        else:
            raise ValueError(f"bad wire type {wire}")
    return out


def parse_danmaku_seg(raw: bytes) -> list[dict]:
    """解析 DmSegMobileReply（repeated DanmakuElem elems = 1）。"""
    items: list[dict] = []
    for field, wire, payload in _parse_msg(raw):
        if field != 1 or wire != 2:
            continue
        e = {"dmid": "", "progress": 0, "mode": 1, "fontsize": 25, "color": 16777215,
             "mid_hash": "", "content": "", "ctime": 0, "weight": 0, "pool": 0}
        for f, w, v in _parse_msg(payload):
            if f == 1:
                e["dmid"] = str(v)
            elif f == 2:
                e["progress"] = int(v)
            elif f == 3:
                e["mode"] = int(v)
            elif f == 4:
                e["fontsize"] = int(v)
            elif f == 5:
                e["color"] = int(v)
            elif f == 6:
                e["mid_hash"] = v.decode("ascii", "ignore")
            elif f == 7:
                e["content"] = v.decode("utf-8", "replace")
            elif f == 8:
                e["ctime"] = int(v)
            elif f == 9:
                e["weight"] = int(v)
            elif f == 11:
                e["pool"] = int(v)
            elif f == 12 and v:
                e["dmid"] = v.decode("ascii", "ignore") or e["dmid"]
        if e["dmid"] and e["content"]:
            items.append(e)
    return items


def parse_danmaku_xml(raw: bytes) -> list[dict]:
    """解析 XML 弹幕：<d p="progress秒,模式,字号,颜色,ctime,池,mid_hash,dmid,...">内容</d>"""
    import xml.etree.ElementTree as ET
    try:
        root = ET.fromstring(raw)
    except Exception:
        return []
    out: list[dict] = []
    for d in root.iter("d"):
        p = (d.get("p") or "").split(",")
        if len(p) < 8:
            continue
        try:
            out.append({
                "dmid": p[7].strip(),
                "progress": int(float(p[0]) * 1000),
                "mode": int(float(p[1])),
                "fontsize": int(float(p[2])),
                "color": int(p[3]),
                "ctime": int(float(p[4])),
                "pool": int(p[5]) if p[5].lstrip("-").isdigit() else 0,
                "mid_hash": p[6],
                "content": d.text or "",
                "weight": 0,
            })
        except Exception:
            continue
    return out


# ---------- 评论字段归一化 ----------

def norm_user(member: dict) -> dict:
    member = member or {}
    vip = member.get("vip") or {}
    level_info = member.get("level_info") or {}
    return {
        "mid": str(member.get("mid") or ""),
        "uname": member.get("uname") or "",
        "avatar": member.get("avatar") or "",
        "level": int(level_info.get("current_level") or 0),
        "sex": member.get("sex") or "",
        "vip_status": int(vip.get("vipStatus") or 0),
        "vip_type": int(vip.get("vipType") or 0),
    }


def norm_comment(r: dict, *, is_top: bool, rank_hot: int | None = None, pinned: bool = False,
                 root_override: str | None = None) -> dict:
    content = r.get("content") or {}
    member = r.get("member") or {}
    rc = r.get("reply_control") or {}
    ua = r.get("up_action") or {}
    loc = rc.get("location") or ""
    if loc.startswith("IP属地："):
        loc = loc[len("IP属地："):]
    rpid = str(r.get("rpid_str") or r.get("rpid") or "")
    root = str(root_override if root_override is not None else (r.get("root_str") or r.get("root") or 0))
    parent = str(r.get("parent_str") or r.get("parent") or 0)
    item = {
        "rpid": rpid,
        "root": "0" if is_top else (root if root != "0" else root_override or "0"),
        "parent": parent,
        "message": content.get("message") or "",
        "emotes": content.get("emotes") or None,
        "ctime": int(r.get("ctime") or 0),
        "like": int(r.get("like") or 0),
        "rcount": int(r.get("rcount") or 0),
        "count": int(r.get("count") or 0),
        "location": loc,
        "up_liked": 1 if ua.get("like") else 0,
        "up_replied": 1 if ua.get("reply") else 0,
        "pinned": 1 if pinned else 0,
        "is_top": 1 if is_top else 0,
        "rank_hot": rank_hot,
    }
    item.update(norm_user(member))
    return item