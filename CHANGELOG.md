# 更新日志

## v1.2.0 — 2026-12-21

### 新增

- **深色模式**：视频页与存档库右上角新增主题切换按钮（☀/☾），选择保存在 `localStorage`，
  也可用 `?theme=dark` / `?theme=light` 强制指定；全部界面颜色改为 CSS 变量，深色下对比度完整适配。
- **弹幕搜索增强**：搜索结果在弹幕列表中高亮显示；搜索框下方新增「播放器仅显示匹配弹幕」开关；
  顺带修复清空搜索后顶部统计（滚/顶/底）不恢复的问题。
- **评论时间筛选**：评论排序栏新增「全部时间 / 近 7 天 / 近 30 天 / 近一年」（相对存档采集时间）。
- **存档库功能增强**：卡片标签可点击直接按标签筛选、搜索框增加一键清空按钮、新增「随机看一条」、
  搜索/筛选时显示「筛选到 X / Y 条」；**续播进度**——看过一部分的视频会在卡片缩略图上显示
  「上次看到 mm:ss」和粉色进度条（读取视频页写入的播放进度）。
- **`import-browser` 支持 `.zip`**：可把多份 `bilivault-<BV号>-comments.json` 打包成一个 zip 一次导入，
  自动跳过 `__MACOSX` 与非 JSON 文件，最后汇总「共导入 X/Y 个文件」。
- **`deploy --push-retries N`**：`git push` 遇到网络抖动时自动退避重试（默认 3 次），
  全部失败时提示提交已保存在本地、网络恢复后重推即可。
- 样式细节：全站键盘焦点可见描边、选区配色、弹幕表格细滚动条、存档库卡片 hover 缩放与标题高亮、
  无视频存档的播放器隐藏无效控件等。

### 修复

- 楼中楼若直接回复的是主评论，之前会显示「回复 @UP主」（因为只有楼中楼作者在映射表里），
  现在正确显示「回复 @主评论作者」。
- 没有本地视频的存档，播放器不再显示无效的播放/全屏按钮和弹幕提示。
- 空格键在用户名片弹窗打开时不再误触发播放/暂停。
- 窗口宽度 ≤1120px 时右栏不再直接消失，而是改为堆叠到主栏下方；≤760px 评论栏按钮自动换行。

### 测试

- `tests/test_smoke.py` 增至 16 个用例：新增 zip 批量/空 zip 导入测试，
  渲染测试额外校验 `library.js` 的 `duration` 字段与 `theme.js` 静态资源复制。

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