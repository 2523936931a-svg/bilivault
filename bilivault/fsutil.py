# -*- coding: utf-8 -*-
"""文件放置小工具：同一分区优先用硬链接去重，跨分区/不支持时回退为复制。

BiliVault 的同一份媒体文件会出现在三个位置：
  data/<视频标题>_<BV号>/...      原始下载（唯一真实存储）
  viewer/v/<BV号>/...  本地离线站点
  _pages/v/<BV号>/...  推送到 GitHub Pages 的工作副本
三者若各自复制一份会三倍占用磁盘。硬链接（os.link）让三处路径共用同一份数据，
不占额外空间；当源和目标不在同一分区（或文件系统不支持硬链接）时自动回退成复制。
"""
from __future__ import annotations

import os
import re
import shutil

_INVALID_NAME_CHARS = str.maketrans({
    "<": "＜", ">": "＞", ":": "：", '"': "＂", "/": "／",
    "\\": "＼", "|": "｜", "?": "？", "*": "＊",
})
_BVID_RE = re.compile(r"BV[0-9A-Za-z]{10}")


def safe_folder_title(title: str, limit: int = 80) -> str:
    """把视频标题清洗成可做 Windows/macOS/Linux 文件夹名的短标题。"""
    text = str(title or "")
    text = "".join(" " if ch in "\r\n\t" else ch for ch in text if ord(ch) >= 32)
    text = text.translate(_INVALID_NAME_CHARS)
    text = re.sub(r"\s+", " ", text).strip().rstrip(". ")
    if len(text) > limit:
        text = text[:limit].rstrip(" .")
    return text


def data_dir_name(bvid: str, title: str = "") -> str:
    """单个视频的 data 子目录名：`视频标题_BV号`（无标题时退回 BV 号）。"""
    clean = safe_folder_title(title)
    return f"{clean}_{bvid}" if clean else bvid


def bvid_from_dirname(name: str) -> str:
    """从 `标题_BV号` 或旧版 `BV号` 目录名里提取 BV 号。"""
    m = _BVID_RE.search(name or "")
    return m.group(0) if m else ""


def find_video_data_dir(root: str, bvid: str, title: str = "") -> str | None:
    """定位已有视频数据目录，兼容新版 `标题_BV号` 与旧版 `BV号`。"""
    data_root = os.path.join(root, "data")
    if title:
        cand = os.path.join(data_root, data_dir_name(bvid, title))
        if os.path.isdir(cand):
            return cand
    legacy = os.path.join(data_root, bvid)
    if os.path.isdir(legacy):
        return legacy
    if os.path.isdir(data_root):
        for name in sorted(os.listdir(data_root)):
            path = os.path.join(data_root, name)
            if os.path.isdir(path) and (name.endswith("_" + bvid) or bvid_from_dirname(name) == bvid):
                return path
    return None


def ensure_video_data_dir(root: str, bvid: str, title: str = "") -> str:
    """返回视频数据目录；旧目录会自动改成 `标题_BV号`，不存在则新建。"""
    data_root = os.path.join(root, "data")
    os.makedirs(data_root, exist_ok=True)
    existing = find_video_data_dir(root, bvid, title)
    desired = data_dir_name(bvid, title)
    desired_path = os.path.join(data_root, desired)
    if existing:
        if title and os.path.basename(existing) != desired and not os.path.exists(desired_path):
            try:
                os.rename(existing, desired_path)
                return desired_path
            except OSError:
                return existing
        return existing
    os.makedirs(desired_path, exist_ok=True)
    return desired_path


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.exists(b) and os.path.samefile(a, b)
    except OSError:
        return False


def try_hardlink(src: str, dst: str) -> bool:
    """尝试让 dst 成为 src 的硬链接（dst 已存在则原子替换）；失败时不动 dst，返回 False。"""
    if _same_file(src, dst):
        return True
    if not os.path.exists(src):
        return False
    parent = os.path.dirname(dst)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f"{dst}.{os.getpid()}.bilivault-link"
    try:
        if os.path.lexists(tmp):
            os.remove(tmp)
        os.link(src, tmp)
        os.replace(tmp, dst)
        return True
    except OSError:
        try:
            if os.path.lexists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def link_or_copy(src: str, dst: str) -> str:
    """把 src 放到 dst：优先硬链接，不行就复制。

    返回 "same"（本来已是同一份文件）/ "link"（已建硬链接）/ "copy"（已复制）。
    """
    if _same_file(src, dst):
        return "same"
    if try_hardlink(src, dst):
        return "link"
    shutil.copy2(src, dst)
    return "copy"