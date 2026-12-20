# 更新日志

## v1.1.2 — 2026-12-20

### 新增

- `add --max-height N`：限制下载视频的最大高度（默认 1080；某条视频 1080P 超过 GitHub Pages
  单文件 100 MB 上限时，可用 `--max-height 720` 重新下载更小的流，例如 BV1uwkbzXEAa 选
  720P AV1 后仅约 57 MB）。
- 视频下载完成后（以及「已存在，跳过下载」时）若文件超过 100 MB，会打印明确警告：
  deploy 会被 GitHub 拒收以及如何重下。

## v1.1.1 — 2026-12-19

### 改动

- **同盘硬链接去重**：`viewer/` 与 `_pages/` 中的视频、封面、UP 头像、用户头像、表情图片
  改为硬链接（`os.link`）指向 `data/` 中的原件，三处路径共用同一份磁盘数据，不再各存一份
  （本项目 4 条存档实测节省约 287 MB）；`deploy` 同步时会把 `_pages/` 里已存在的同内容副本
  原地替换成硬链接。跨盘或不支持硬链接时自动回退为普通复制，功能不变。
- 新增 `bilivault/fsutil.py`（`link_or_copy` / `try_hardlink`），`render.py` 与 `cli.py:_sync_tree`
  改用它；`deploy` 日志新增「硬链接 N 个」计数。
- `tests/test_smoke.py` 新增 4 个用例：硬链接创建 / 已有副本原地替换 / 跨盘回退复制 /
  `_sync_tree` 联动，并在渲染测试中校验视频硬链接。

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