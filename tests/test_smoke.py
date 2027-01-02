# -*- coding: utf-8 -*-
"""BiliVault 离线冒烟测试：不联网，只用合成数据验证解析 / 导入 / 存储 / 渲染链路。

运行：  python -m unittest discover -s tests -v
"""
from __future__ import annotations

import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from bilivault import cli, fsutil, render  # noqa: E402
from bilivault.api import norm_comment, parse_danmaku_xml  # noqa: E402
from bilivault.store import Store  # noqa: E402


def _read(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def make_reply(rpid, mid=1001, uname="测试用户", msg="hello", rcount=0, **extra):
    r = {
        "rpid": rpid,
        "rpid_str": str(rpid),
        "oid": 123,
        "type": 1,
        "root": 0,
        "parent": 0,
        "ctime": 1700000000,
        "like": 7,
        "rcount": rcount,
        "count": rcount,
        "content": {"message": msg},
        "member": {
            "mid": mid, "uname": uname, "avatar": "https://example.com/a.jpg", "sex": "保密",
            "level_info": {"current_level": 5},
            "vip": {"vipStatus": 1},
        },
        "reply_control": {"location": "IP属地：北京"},
        "up_action": {"like": True, "reply": False},
    }
    r.update(extra)
    return r


DANMAKU_XML = (
    b'<?xml version="1.0" encoding="UTF-8"?><i>'
    b'<chatserver>chat.bilibili.com</chatserver>'
    b'<d p="12.345,1,25,16777215,1700000000,0,abcd1234,111222333,0">hello &amp; hi</d>'
    b'<d p="3.5,5,18,16711680,1700000001,0,deadbeef,444555666,0">\xe9\xa1\xb6\xe9\x83\xa8\xe5\xbc\xb9\xe5\xb9\x95</d>'
    b"</i>"
)


class TestDanmaku(unittest.TestCase):
    def test_parse_xml(self):
        items = parse_danmaku_xml(DANMAKU_XML)
        self.assertEqual(len(items), 2)
        d = items[0]
        self.assertEqual(d["dmid"], "111222333")
        self.assertEqual(d["progress"], 12345)
        self.assertEqual(d["mode"], 1)
        self.assertEqual(d["fontsize"], 25)
        self.assertEqual(d["color"], 16777215)
        self.assertEqual(d["mid_hash"], "abcd1234")
        self.assertEqual(d["content"], "hello & hi")
        d2 = items[1]
        self.assertEqual(d2["progress"], 3500)
        self.assertEqual(d2["mode"], 5)
        self.assertEqual(d2["color"], 16711680)
        self.assertEqual(d2["content"], "顶部弹幕")

    def test_parse_xml_bad_input(self):
        self.assertEqual(parse_danmaku_xml(b"not xml at all"), [])


class TestNormComment(unittest.TestCase):
    def test_top_comment(self):
        c = norm_comment(make_reply(1001, rcount=3, msg="顶楼"), is_top=True, rank_hot=5, pinned=True)
        self.assertEqual(c["rpid"], "1001")
        self.assertEqual(c["mid"], "1001")
        self.assertEqual(c["root"], "0")
        self.assertEqual(c["message"], "顶楼")
        self.assertEqual(c["location"], "北京")
        self.assertEqual(c["up_liked"], 1)
        self.assertEqual(c["up_replied"], 0)
        self.assertEqual(c["pinned"], 1)
        self.assertEqual(c["is_top"], 1)
        self.assertEqual(c["rank_hot"], 5)
        self.assertEqual(c["uname"], "测试用户")
        self.assertEqual(c["level"], 5)
        self.assertEqual(c["vip_status"], 1)

    def test_sub_comment(self):
        sub = make_reply(2002, root=1001, parent=1001, msg="楼中楼")
        c = norm_comment(sub, is_top=False, root_override="1001")
        self.assertEqual(c["root"], "1001")
        self.assertEqual(c["parent"], "1001")
        self.assertEqual(c["is_top"], 0)
        self.assertEqual(c["pinned"], 0)

    def test_msg_without_ip_prefix(self):
        r = make_reply(3003)
        r["reply_control"] = {"location": "北京"}
        c = norm_comment(r, is_top=True)
        self.assertEqual(c["location"], "北京")


class TestFsUtil(unittest.TestCase):
    """硬链接去重工具：同盘硬链接、已有副本原地替换、跨盘回退复制、_sync_tree 联动。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bilivault_fs_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _write(self, path, data=b"payload" * 64):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_link_or_copy_creates_hardlink(self):
        src = self._write(os.path.join(self.tmp, "src.bin"))
        dst = os.path.join(self.tmp, "sub", "dst.bin")
        self.assertEqual(fsutil.link_or_copy(src, dst), "link")
        self.assertTrue(os.path.samefile(src, dst))
        self.assertEqual(fsutil.link_or_copy(src, dst), "same")

    def test_existing_copy_is_replaced_by_hardlink(self):
        src = self._write(os.path.join(self.tmp, "src.bin"))
        dst = os.path.join(self.tmp, "dst.bin")
        shutil.copy2(src, dst)
        self.assertFalse(os.path.samefile(src, dst))
        self.assertEqual(fsutil.link_or_copy(src, dst), "link")
        self.assertTrue(os.path.samefile(src, dst))

    def test_fallback_to_copy_when_hardlink_unavailable(self):
        src = self._write(os.path.join(self.tmp, "src.bin"))
        dst = os.path.join(self.tmp, "dst.bin")
        with mock.patch("bilivault.fsutil.os.link", side_effect=OSError(errno.EXDEV, "cross-device link")):
            self.assertEqual(fsutil.link_or_copy(src, dst), "copy")
            self.assertFalse(os.path.samefile(src, dst))
            self.assertFalse(fsutil.try_hardlink(src, os.path.join(self.tmp, "dst2.bin")))
        with open(dst, "rb") as f:
            self.assertEqual(f.read(), b"payload" * 64)

    def test_sync_tree_relinks_identical_copies(self):
        src = os.path.join(self.tmp, "viewer")
        dst = os.path.join(self.tmp, "_pages")
        os.makedirs(os.path.join(src, "v", "BV1"))
        os.makedirs(os.path.join(dst, "v", "BV1"))
        s = self._write(os.path.join(src, "v", "BV1", "video.mp4"), b"video" * 100)
        d = os.path.join(dst, "v", "BV1", "video.mp4")
        shutil.copy2(s, d)  # 旧版本留下的独立副本（size + mtime 与源一致）
        self.assertEqual(cli._sync_tree(src, dst, set()), (0, 1, 0))
        self.assertTrue(os.path.samefile(s, d))
        # 再同步一次：已是硬链接，不重复计数
        self.assertEqual(cli._sync_tree(src, dst, set()), (0, 0, 0))
        # 新增文件 → 硬链接；dst 多余文件 → 清理
        self._write(os.path.join(src, "index.html"), b"<html></html>")
        self._write(os.path.join(dst, "stale.txt"), b"old")
        self.assertEqual(cli._sync_tree(src, dst, set()), (1, 1, 1))
        self.assertTrue(os.path.samefile(os.path.join(src, "index.html"),
                                         os.path.join(dst, "index.html")))
        self.assertFalse(os.path.exists(os.path.join(dst, "stale.txt")))

    def test_video_data_dir_uses_title_and_renames_legacy(self):
        bv = "BV1AbCdEfGhJ"
        legacy = os.path.join(self.tmp, "data", bv)
        os.makedirs(legacy)
        title = "测试/标题:一"
        path = fsutil.ensure_video_data_dir(self.tmp, bv, title)
        self.assertEqual(os.path.basename(path), fsutil.data_dir_name(bv, title))
        self.assertTrue(os.path.isdir(path))
        self.assertFalse(os.path.exists(legacy))
        self.assertNotIn("/", os.path.basename(path))
        self.assertEqual(fsutil.find_video_data_dir(self.tmp, bv, title), path)

    def test_download_video_max_height_and_oversize_warning(self):
        data_dir = os.path.join(self.tmp, "data", "BV1DL0000001")
        os.makedirs(data_dir, exist_ok=True)

        def fake_run(cmd, **kw):
            with open(os.path.join(data_dir, "video.mp4"), "wb") as f:
                f.write(b"x" * 20000)
            return subprocess.CompletedProcess(cmd, 0, "[Merger] ok", "")

        buf = io.StringIO()
        with mock.patch.object(cli.shutil, "which", return_value="yt-dlp"), \
                mock.patch.object(cli.subprocess, "run", side_effect=fake_run) as m, \
                mock.patch.object(cli, "PAGES_FILE_LIMIT", 10000), \
                redirect_stdout(buf):
            ok = cli._download_video(self.tmp, "BV1DL0000001", 1, max_height=720)
        self.assertTrue(ok)
        fmt = m.call_args[0][0][m.call_args[0][0].index("-f") + 1]
        self.assertIn("height<=720", fmt)
        self.assertNotIn("1080", fmt)
        self.assertIn("≤720P", buf.getvalue())
        self.assertIn("100 MB", buf.getvalue())  # 超过上限时给出提示
        # 再次调用走「已存在，跳过下载」，但仍会检查体积
        buf2 = io.StringIO()
        with mock.patch.object(cli, "PAGES_FILE_LIMIT", 10000), redirect_stdout(buf2):
            self.assertTrue(cli._download_video(self.tmp, "BV1DL0000001", 1, max_height=720))
        self.assertIn("跳过下载", buf2.getvalue())
        self.assertIn("100 MB", buf2.getvalue())


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="bilivault_test_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.bvid = "BV1TEST00001"
        self.data_dir = os.path.join(self.tmp, "data", self.bvid)

    def _run_cli(self, *argv):
        buf = io.StringIO()
        with redirect_stdout(buf):
            cli.main(["--root", self.tmp, *argv])
        return buf.getvalue()

    def _make_export_json(self):
        top1 = make_reply(100, rcount=2, msg="顶楼带楼中楼",
                          replies=[make_reply(101, root=100, parent=100, msg="预览回复")])
        top2 = make_reply(200, mid=1002, uname="用户乙", msg="第二条", rcount=0)
        exported = {
            "generator": "BiliVault browser-crawl.js test",
            "bvid": self.bvid,
            "aid": 123456,
            "all_count": 4,
            "tops": [
                {"pinned": True, "rank_hot": -2, "r": top1},
                {"pinned": False, "rank_hot": 1, "r": top2},
            ],
            "subs": {
                "100": [
                    make_reply(101, root=100, parent=100, msg="预览回复"),
                    make_reply(102, mid=1003, uname="用户丙", root=100, parent=101, msg="补齐的回复"),
                ]
            },
        }
        path = os.path.join(self.tmp, f"bilivault-{self.bvid}-comments.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(exported, f, ensure_ascii=False)
        return path

    def _seed_store(self):
        store = Store(os.path.join(self.tmp, "archive.db"))
        view = {
            "bvid": self.bvid, "aid": 123456, "cid": 999, "title": "测试视频标题",
            "desc": "这是一个测试视频的简介", "pic": "", "pubdate": 1700000000, "duration": 75,
            "tname": "测试分区",
            "owner": {"mid": 9, "name": "UP主", "face": "", "sign": ""},
            "stat": {"view": 100, "danmaku": 2, "reply": 4, "like": 5, "coin": 1, "favorite": 2, "share": 0},
            "pages": [{"cid": 999, "page": 1, "part": "P1", "duration": 75}],
        }
        store.save_video(view)
        store.set_tags(self.bvid, ["测试", "单元测试"])

        rows = []
        with open(os.path.join(self.data_dir, "comments_raw.jsonl"), "r", encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    rows.append(json.loads(line))
        comments = []
        for ent in rows:
            nt = norm_comment(ent["r"], is_top=True, rank_hot=ent.get("rank_hot"), pinned=bool(ent.get("pinned")))
            comments.append(nt)
            cache = os.path.join(self.data_dir, "sub_cache", f"{nt['rpid']}.json")
            if os.path.exists(cache):
                with open(cache, "r", encoding="utf-8") as sf:
                    for sr in json.load(sf):
                        comments.append(norm_comment(sr, is_top=False, root_override=nt["rpid"]))
        users = {}
        for c in comments:
            if c["mid"]:
                users[c["mid"]] = {"mid": c["mid"], "uname": c["uname"], "avatar": c["avatar"],
                                   "level": c["level"], "sex": c["sex"], "vip_status": c["vip_status"]}
        store.save_users(list(users.values()))
        new_c, seen = store.save_comments(self.bvid, comments)
        gone_c = store.finalize_comments(self.bvid, seen)
        new_d, seen_d = store.save_danmaku(self.bvid, 999, parse_danmaku_xml(DANMAKU_XML))
        gone_d = store.finalize_danmaku(self.bvid, seen_d)
        store.add_run(self.bvid, "2026-01-01T00:00:00+0800", "2026-01-01T00:00:05+0800",
                      new_c, gone_c, new_d, gone_d, note="test")
        return store, new_c, gone_c, new_d, gone_d

    def test_import_browser_writes_raw_and_cache(self):
        src = self._make_export_json()
        out = self._run_cli("import-browser", src)
        self.assertIn("已导入", out)
        raw = os.path.join(self.data_dir, "comments_raw.jsonl")
        self.assertTrue(os.path.exists(raw))
        lines = [json.loads(l) for l in _read(raw).splitlines() if l.strip()]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0]["pinned"])
        self.assertEqual(lines[0]["rank_hot"], -2)
        state = _load_json(os.path.join(self.data_dir, "crawl_comments.json"))
        self.assertEqual(state["source"], "browser")
        self.assertTrue(state["done"])
        self.assertEqual(state["got"], 2)
        subs = _load_json(os.path.join(self.data_dir, "sub_cache", "100.json"))
        self.assertEqual(len(subs), 2)

    def test_import_browser_missing_file(self):
        out = self._run_cli("import-browser", os.path.join(self.tmp, "nope.json"))
        self.assertIn("找不到文件", out)

    def test_import_browser_zip_multiple(self):
        src = self._make_export_json()
        other_bvid = "BV1ZIP000002"
        with open(src, "r", encoding="utf-8") as f:
            data = json.load(f)
        data2 = dict(data, bvid=other_bvid)
        zpath = os.path.join(self.tmp, "batch.zip")
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.write(src, f"bilivault-{self.bvid}-comments.json")
            zf.writestr(f"nested/bilivault-{other_bvid}-comments.json",
                        json.dumps(data2, ensure_ascii=False))
            zf.writestr("__MACOSX/._junk.json", "not json")
            zf.writestr("readme.txt", "ignore me")
        out = self._run_cli("import-browser", zpath)
        self.assertIn("已导入", out)
        self.assertIn("共导入 2/2 个文件", out)
        for bv in (self.bvid, other_bvid):
            raw = os.path.join(self.tmp, "data", bv, "comments_raw.jsonl")
            self.assertTrue(os.path.exists(raw))
            lines = [l for l in _read(raw).splitlines() if l.strip()]
            self.assertEqual(len(lines), 2)
            self.assertTrue(os.path.exists(os.path.join(self.tmp, "data", bv, "sub_cache", "100.json")))
            state = _load_json(os.path.join(self.tmp, "data", bv, "crawl_comments.json"))
            self.assertEqual(state["source"], "browser")

    def test_import_browser_rejects_garbage_zip(self):
        zpath = os.path.join(self.tmp, "empty.zip")
        with zipfile.ZipFile(zpath, "w") as zf:
            zf.writestr("readme.txt", "no json here")
        out = self._run_cli("import-browser", zpath)
        self.assertIn("没有找到可导入的 JSON", out)

    def test_store_counts_and_gone(self):
        self._run_cli("import-browser", self._make_export_json())
        store, new_c, gone_c, new_d, gone_d = self._seed_store()
        self.assertEqual(new_c, 4)  # 2 主评论 + 2 楼中楼
        self.assertEqual(gone_c, 0)
        self.assertEqual(new_d, 2)
        self.assertEqual(gone_d, 0)
        cnt = store.counts_for(self.bvid)
        self.assertEqual(cnt["comments_top"], 2)
        self.assertEqual(cnt["comments_sub"], 2)
        self.assertEqual(cnt["comments_all"], 4)
        self.assertEqual(cnt["danmaku"], 2)
        self.assertEqual(cnt["users"], 3)
        # 第二轮：主评论 100 消失 → 应标记 gone，而不是删除
        gone2 = store.finalize_comments(self.bvid, {"200"})
        self.assertEqual(gone2, 3)
        cnt2 = store.counts_for(self.bvid)
        self.assertEqual(cnt2["comments_all"], 4)
        self.assertEqual(cnt2["comments_gone"], 3)

    def test_render_and_export(self):
        self._run_cli("import-browser", self._make_export_json())
        store, *_ = self._seed_store()
        os.makedirs(self.data_dir, exist_ok=True)
        video_src = os.path.join(self.data_dir, "video.mp4")
        with open(video_src, "wb") as f:
            f.write(b"fake-mp4-bytes" * 32)
        info = render.build_video(store, self.tmp, self.bvid)
        self.assertIn("data.js", info)
        render.build_library(store, self.tmp)

        vdir = os.path.join(self.tmp, "viewer", "v", self.bvid)
        self.assertTrue(os.path.exists(os.path.join(vdir, "index.html")))
        # 同盘：viewer 里的视频是 data 原件的硬链接，不占两份空间
        self.assertTrue(os.path.samefile(video_src, os.path.join(vdir, "video.mp4")))
        # 重复构建：不报错且仍然同一份文件
        render.build_video(store, self.tmp, self.bvid)
        self.assertTrue(os.path.samefile(video_src, os.path.join(vdir, "video.mp4")))
        data_js = _read(os.path.join(vdir, "data.js"))
        self.assertTrue(data_js.startswith("window.__BILI_DATA__ = "))
        payload = json.loads(data_js[len("window.__BILI_DATA__ = "):].rstrip().rstrip(";"))
        self.assertEqual(payload["meta"]["title"], "测试视频标题")
        self.assertEqual(len(payload["comments"]), 2)
        self.assertEqual(payload["counts"]["comments_all"], 4)
        self.assertEqual(len(payload["comments"][0]["replies"]), 2)
        self.assertEqual(len(payload["danmaku"]), 2)
        self.assertEqual(payload["meta"]["tags"], ["测试", "单元测试"])
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "viewer", "index.html")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "viewer", "assets", "style.css")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "viewer", "assets", "app.js")))
        self.assertTrue(os.path.exists(os.path.join(self.tmp, "viewer", "assets", "theme.js")))
        lib_js = _read(os.path.join(self.tmp, "viewer", "library.js"))
        self.assertIn(self.bvid, lib_js)
        lib_payload = json.loads(lib_js[len("window.__LIBRARY__ = "):].rstrip().rstrip(";"))
        self.assertEqual(lib_payload[0]["duration"], 75)
        self.assertEqual(lib_payload[0]["duration_text"], "1:15")

        # list / export 子命令
        listing = self._run_cli("list")
        self.assertIn(self.bvid, listing)
        out = self._run_cli("export", self.bvid, "--format", "json", "--out",
                            os.path.join(self.tmp, "export", "t.json"))
        self.assertIn("已导出", out)
        exp = _load_json(os.path.join(self.tmp, "export", "t.json"))
        self.assertEqual(exp["meta"]["bvid"], self.bvid)
        self.assertEqual(len(exp["comments"]), 2)
        md_out = self._run_cli("export", self.bvid, "--format", "md", "--out",
                               os.path.join(self.tmp, "export", "t.md"), "--with-danmaku")
        self.assertIn("已导出", md_out)
        md = _read(os.path.join(self.tmp, "export", "t.md"))
        self.assertIn("测试视频标题", md)
        self.assertIn("顶楼带楼中楼", md)
        self.assertIn("hello & hi", md)

    def test_search_and_doctor(self):
        self._run_cli("import-browser", self._make_export_json())
        store, *_ = self._seed_store()
        with open(os.path.join(self.data_dir, "video.mp4"), "wb") as f:
            f.write(b"fake-mp4-bytes" * 32)
        render.build_video(store, self.tmp, self.bvid)
        render.build_library(store, self.tmp)

        out = self._run_cli("search", "顶楼")
        self.assertIn("匹配评论", out)
        self.assertIn("顶楼带楼中楼", out)
        self.assertIn("主评论", out)

        out2 = self._run_cli("search", "hello", "--scope", "danmaku")
        self.assertIn("hello & hi", out2)
        self.assertIn("弹幕（共 1 条）", out2)

        out3 = self._run_cli("search", "百分之百不存在", "--json")
        payload = json.loads(out3)
        self.assertEqual(payload["comment_total"], 0)
        self.assertEqual(payload["danmaku_total"], 0)

        # LIKE 通配符应被转义：字面 "%" 不应匹配全部评论
        out4 = self._run_cli("search", "%", "--json")
        self.assertEqual(json.loads(out4)["comment_total"], 0)
        out5 = self._run_cli("search", "顶楼", "--bvid", "BV1OTHER0001", "--json")
        self.assertEqual(json.loads(out5)["comment_total"], 0)

        doc = self._run_cli("doctor")
        self.assertIn("integrity_check = ok", doc)
        self.assertIn("问题 0 个", doc)
        self.assertIn("《测试视频标题》", doc)


if __name__ == "__main__":
    unittest.main()