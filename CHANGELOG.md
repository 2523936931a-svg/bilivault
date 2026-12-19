# 更新日志

## v1.1.0 — 2026-12-19

### 新增

- **浏览器抓取助手** `tools/browser-crawl.js`：粘贴到 B 站视频页控制台即可抓取全部一级评论
  （热门 + 时间两轮去重）并自动补齐楼中楼，导出 `bilivault-<BV号>-comments.json`；
  用于绕过 Python 直连接口被 412 风控截断的问题。
- **CLI 新子命令** `import-browser <file.json>`：把上面导出的 JSON 落盘为
  `comments_raw.jsonl`、`sub_cache/*.json`、`crawl_comments.json`，`add` 会直接复用，不再重复翻页。
- **离线冒烟测试** `tests/test_smoke.py`（`unittest`，不联网）：覆盖弹幕 XML 解析、
  评论字段归一化、`import-browser`、SQLite 存取与 gone 标记、查看器渲染、`list` / `export`。
- **GitHub Actions CI**（`.github/workflows/ci.yml`）：Python 3.10 / 3.12 / 3.13 下编译检查 + 跑测试。
- 文档 `docs/browser-crawl.md`：浏览器抓取助手的分步用法、导出 JSON 结构与常见问题。

### 修复

- `export --format md` 导出的 Markdown 里评论正文、楼中楼正文与 IP 属地为空
  （字段名 `msg` / `loc` 与内部结构 `message` / `location` 不一致）。
- `_download_video` 合并临时视频文件时对不存在文件的 `getsize("")` 边界写法。
- `render.py` 中若干未关闭文件句柄（改为 `with open(...)`）。

## v1.0.0 — 2026-12-19

- 首个正式版：打包为独立开源项目（MIT `LICENSE`、`pyproject.toml`、`docs/` 截图、README 安装说明）。
- 功能：抓取 B 站视频元数据 / 弹幕（`seg.so` protobuf + XML 弹幕池）/ 一级评论 / 楼中楼，
  SQLite 存储并支持断点续抓与增量同步（gone 标记，永不删除）；生成高还原 B 站桌面视频页的
  纯静态离线站点（弹幕引擎、评论区、楼中楼、用户名片、存档库首页）；CLI 提供
  `add / build / list / sync / export / serve / deploy`。
- 仓库话题、简介、GitHub Pages 演示站与 `v1.0.0` Release。