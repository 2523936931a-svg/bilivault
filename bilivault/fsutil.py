# -*- coding: utf-8 -*-
"""文件放置小工具：同一分区优先用硬链接去重，跨分区/不支持时回退为复制。

BiliVault 的同一份媒体文件会出现在三个位置：
  data/<BV号>/...      原始下载（唯一真实存储）
  viewer/v/<BV号>/...  本地离线站点
  _pages/v/<BV号>/...  推送到 GitHub Pages 的工作副本
三者若各自复制一份会三倍占用磁盘。硬链接（os.link）让三处路径共用同一份数据，
不占额外空间；当源和目标不在同一分区（或文件系统不支持硬链接）时自动回退成复制。
"""
from __future__ import annotations

import os
import shutil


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