# BiliVault · B 站视频「弹幕 + 评论区」离线存档

简体中文 | [English](README.en.md)

[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/2523936931a-svg/bilivault)](https://github.com/2523936931a-svg/bilivault/releases)
[![CI](https://github.com/2523936931a-svg/bilivault/actions/workflows/ci.yml/badge.svg)](https://github.com/2523936931a-svg/bilivault/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-bili.wcjjws7699.cv-ff6699)](http://bili.wcjjws7699.cv/)

把哔哩哔哩的视频、弹幕、评论区（含楼中楼、发言者昵称/头像/等级/IP 属地/点赞）完整抓下来，
在本地生成一个**高还原 B 站桌面视频页**的纯静态网页。原视频下架后，这个存档依然可以离线打开、正常浏览。

> **不想用 Git？** 直接下载 [分享包（推荐，含新手说明）](https://github.com/2523936931a-svg/bilivault/releases/latest)，或点页面右上角 **Code → Download ZIP**；解压后先看 [`START-HERE.txt`](START-HERE.txt)。也可以点 **Use this template** 复制成自己的仓库。

- 纯 Python 标准库抓取（无需 `requests` / `protobuf`），数据存 SQLite
- 生成纯静态 `viewer/` 目录，可直接双击 `index.html` 打开，也可整包丢到 GitHub Pages / Cloudflare Pages
- 反复 `add` 同一个视频即为**增量同步**：新评论/弹幕入库，消失的评论/弹幕标记为「已消失（gone）」但**永不删除**
- 视频本体用本机 `yt-dlp` 下载（可选 `--no-video`）
- 被 412 风控截断时有现成的**浏览器抓取助手**兜底（见下文）
- 支持 `search` 跨全库搜评论与弹幕、`doctor` 一键体检

![离线视频页](docs/screenshot-video.png)

![存档库首页](docs/screenshot-library.png)

![深色模式](docs/screenshot-dark.png)

> 在线演示（GitHub Pages）：<http://bili.wcjjws7699.cv/>

## 为什么是 BiliVault？

| 能力 | 普通下载器 | BiliVault |
|---|---|---|
| 视频本体 | ✅ | ✅ 本机 `yt-dlp` 下载，可限 720P/1080P，也可 `--no-video` |
| 弹幕 | 导出为 .xml / .ass 文件 | ✅ 原样渲染在播放器上：开关、字号/速度/屏蔽词、搜索高亮、高能进度条 |
| 评论区 | 通常不保存 | ✅ 保留主评论 + 楼中楼层级、昵称/头像/等级/大会员/IP 属地/UP 互动，可搜索/排序/时间筛选 |
| 原视频下架后 | 只剩一个文件 | ✅ `sync` 自动检测并标记「已下架」，页面与快照照常浏览 |
| 反复抓取 | 覆盖 | ✅ 增量快照：新内容入库，消失的标「已消失」但永不删除 |
| 浏览体验 | 文件夹 + 播放器 | ✅ 仿 B 站桌面视频页 + 存档库首页（搜索/标签/随机/续播/深色模式） |
| 跨库检索 | — | ✅ `bilivault search 关键词` 搜遍所有存档的评论与弹幕 |
| 分享部署 | — | ✅ `deploy` 一条命令推到 GitHub Pages，同盘硬链接去重不占双份空间 |

> 别人帮你把视频「下载下来」，BiliVault 帮你把整个视频页「留下来」。

## 目录

- [一、快速开始](#一快速开始)
- [二、查看器还原了哪些东西](#二查看器还原了哪些东西)
- [三、遇到 412 风控怎么办](#三遇到-412-风控怎么办)
- [四、目录结构与工作原理](#四目录结构与工作原理)
- [五、数据说明与边界](#五数据说明与边界)
- [六、开发与测试](#六开发与测试)
- [七、部署到 GitHub Pages](#七部署到-github-pages)
- [八、路线图](#八路线图)
- [九、参与贡献](#九参与贡献)
- [十、免责声明与许可](#十免责声明与许可)

## 一、快速开始

环境：Python 3.10+（开发用 3.13，仅标准库）；可选 `yt-dlp` + `ffmpeg`（用于下载视频，需自行安装并在 PATH 中）。

```bash
git clone https://github.com/2523936931a-svg/bilivault.git
cd bilivault
pip install -e .        # 可选：安装后可直接使用 `bilivault` 命令（等价于 python -m bilivault）
```

不安装也行，在项目根目录直接 `python -m bilivault ...` 即可。

```powershell
# 在项目根目录执行
python -m bilivault add BV1oxmZz4EPL              # 抓取（含视频下载、生成查看器）
python -m bilivault add BV1aaa BV1bbb --no-video  # 一次抓多个，只存弹幕评论
python -m bilivault add BV1xxx --page 2           # 多 P 视频：抓第 2 P 的弹幕（视频另存为 video_p2.mp4）
python -m bilivault add "https://www.bilibili.com/video/BV1oxmZz4EPL" --no-video   # 直接贴链接
python -m bilivault add BV1oxmZz4EPL --max-pages 2   # 调试：只抓前 2 页评论（不会标记 gone）
python -m bilivault add BV1xxx --max-height 720      # 视频超过 100MB（GitHub Pages 单文件上限）时降画质下载
python -m bilivault build [BV号]                  # 用数据库重建查看器（不联网）
python -m bilivault list                          # 列出所有存档（含本地已存弹幕/评论条数）
python -m bilivault search 伊朗                   # 跨全库搜索评论与弹幕（支持 --bvid / --scope / --json）
python -m bilivault doctor                        # 体检：数据库、存档文件、查看器是否完整
python -m bilivault sync [--limit N]              # 刷新所有存档的播放/点赞等元数据，并检测原视频是否已下架
python -m bilivault export <BV号> [--format md|json] [--top 100] [--with-danmaku]   # 导出 Markdown / JSON
python -m bilivault serve --port 8000             # 本地起 http 服务预览 http://127.0.0.1:8000/
python -m bilivault deploy                        # 把 viewer/ 同步到 _pages 并推送 gh-pages（上线）
python -m bilivault import-browser <file.json|zip>  # 导入浏览器抓取助手导出的评论 JSON / 打包 zip（见第三节）
```

打开 `viewer/index.html` 是存档库首页；`viewer/v/<BV号>/index.html` 是单个视频页。

### 命令速查

| 命令 | 作用 | 常用参数 |
|---|---|---|
| `add <BV号\|链接...>` | 抓取视频并生成离线查看器（可重复执行做增量同步） | `--no-video`、`--page N`、`--max-height N`、`--max-pages N`、`--interval 秒` |
| `build [BV号]` | 用数据库重建查看器（不联网） | 省略 BV 号 = 重建全部 |
| `list` | 列出所有存档与已存条数 | — |
| `search <关键词>` | 跨存档搜索评论与弹幕（子串匹配，不区分 ASCII 大小写） | `--bvid BV`、`--scope all\|comment\|danmaku`、`--limit N`、`--json` |
| `doctor` | 体检数据库完整性、存档文件、查看器是否齐全 | — |
| `sync` | 刷新元数据、检测原视频下架（标 `notfound`） | `--limit N`、`--interval 秒` |
| `export <BV号>` | 导出 Markdown / JSON | `--format md\|json`、`--top N`、`--with-danmaku`、`--out 路径` |
| `import-browser <json\|zip>` | 导入浏览器抓取助手导出的评论（支持多份 JSON 打包的 zip） | `--bvid`（JSON 缺 bvid 时） |
| `serve` | 本地 http 预览 | `--port N` |
| `deploy` | 同步 `viewer/` → `_pages/` 并推送到 GitHub Pages | `--dir`、`--branch`、`--message`、`--no-push`、`--no-git`、`--push-retries N` |

全局参数：`--root <目录>` 指定项目根目录（默认当前目录）。

### 搜索结果长什么样？

```text
$ python -m bilivault search 伊朗 --limit 3
搜索「伊朗」：匹配评论 172 条、弹幕 37 条（每类最多显示 3 条，可用 --limit 调整）

── 评论（共 172 条）──
 1. 《为什么伊朗会开历史倒车》 @菜飞驰造纸 · 赞 1185 · 2026-12-05 18:26 · IP 贵州 · 主评论
    伊朗很多高层的子女可不保守很美化
 2. 《为什么伊朗会开历史倒车》 @不迈怎谙路何艰 · 赞 527 · 2026-12-05 18:18 · IP 辽宁 · 主评论
    因为伊朗人不怕，伊朗人能吃苦

── 弹幕（共 37 条）──
 1. [00:03] 《为什么伊朗会开历史倒车》
    并非伊朗
```

### 登录 Cookie（可选）

匿名即可抓 view / 弹幕 / 评论 / 楼中楼；带上自己浏览器（已登录）的 Cookie 可以提高限额、看到部分登录后内容：

- 环境变量 `BILIVAULT_COOKIE="SESSDATA=...; bili_jct=...; buvid3=..."`，或
- 写到 `config/cookies.txt`（整行 Cookie 字符串）

## 二、查看器还原了哪些东西

**视频页（`viewer/v/<BV号>/index.html`）**

- 顶栏、标题、播放/弹幕/发布时间、UP 主卡片、三连数据、简介折叠、标签
- 自定义播放器：本地 `video.mp4` + Canvas 弹幕引擎（滚动/顶部/底部、颜色字号、透明度、速度、开关、倍速、音量、全屏）；没下载视频时用封面图占位并隐藏无效控件
- **弹幕开关**：播放器「弹 ✓」/ 弹幕列表右上角拨动开关 / 快捷键 D 三处同步；关闭后画面立即清空并弹提示，且**所有视频页都会记住这个选择**（localStorage），下次打开保持关闭，重新开启会回放当前时间附近的弹幕
- **弹幕设置**（保存在浏览器 localStorage）：不透明度 / 字号 / 速度、滚动/顶部/底部/彩色开关、**屏蔽词**（逗号或空格分隔）
- **高能进度条**（进度条上方按弹幕密度画的小柱状图）、hover 显示时间气泡
- **快捷键**：空格 播放/暂停、← / → 快退/快进 5s、↑ / ↓ 音量、M 静音、D 弹幕开关、F 全屏
- **工具箱**：截取当前画面（视频帧 + 弹幕层 PNG，需 http(s) 下打开）、画中画、宽屏模式（隐藏右栏放大播放器）、循环播放
- **播放进度记忆**：离开后再打开会提示「上次看到 mm:ss，继续播放 / 从头开始」
- 右栏弹幕列表：搜索框（按内容或发送者哈希过滤并**高亮**关键词，可勾选「播放器仅显示匹配弹幕」）、类型统计（滚/顶/底）、点击跳转到进度、已消失弹幕置灰
- 评论区：置顶 / 最热 / 最新 / 按点赞 切换、**时间范围筛选**（全部 / 近 7 天 / 近 30 天 / 近一年）、「只看 UP 相关」、搜索主评论+楼中楼并**高亮关键词**、分页加载更多、表情图片、LV 等级、大会员、UP 主点赞/回复标记、IP 属地
- 楼中楼：默认折叠 3 条 → 20 条 → 全部；**显示「回复 @某人」**；被删除的足迹标记「已不可见」
- **用户名片**：点任意头像/昵称，弹出 TA 在本视频的发言数、累计获赞、IP 属地、最早发言时间
- **深色模式**：右上角一键切换浅色/深色主题（记忆选择，也支持 `?theme=dark` / `?theme=light`）
- 「接下来播放」其他存档、「关于这个存档」（采集时间、条数、**历次同步记录**）、**导出评论 JSON / 弹幕 CSV** 按钮、回到顶部
- 响应式：≤1120px 右栏堆叠到主栏下方，≤480px 自动精简播放器按钮，手机也能看

**存档库首页（`viewer/index.html`）**：卡片网格列出所有视频；顶部汇总（存档数 / 已存弹幕 / 已存评论 / UP 主数）、实时搜索（标题 / UP 主 / BV 号 / 标签，带一键清空）、**点击卡片标签直接按标签筛选**、排序（采集时间 / 播放 / 评论 / 弹幕）、状态筛选（全部 / 正常 / 已下架）、**随机看一条**、筛选时显示「筛选到 X / Y 条」；看过的视频卡片上会显示「上次看到 mm:ss」与**续播进度条**；同样支持深色模式；顶部搜索框带 `?q=` 参数可直接跳转过滤。

## 三、遇到 412 风控怎么办

匿名高频请求评论接口时，B 站会依次触发：`HTTP 412` → 冷却 → 之后一段时间内返回「首页只有 2~3 条评论且 `is_end=true`」的截断假数据。

**Python 端已做的防护**

- `api.py` 遇到 412 会全局冷却（60s → 120s → …）后重试；`cli.py` 识别到「首页不足 10 条但 total 很大」的截断响应时直接报错退出，**不会**把截断数据当成完整快照去误标 `gone`。
- 一级评论每抓完一页都会落盘到 `data/<视频标题_BV号>/comments_raw.jsonl` 并更新 `data/<视频标题_BV号>/crawl_comments.json`；中途失败后再次执行同一条 `add` 命令即可从断点继续。
- 楼中楼每条主评论的结果缓存在 `data/<视频标题_BV号>/sub_cache/<rpid>.json`，重跑不会重复请求。

**兜底方案：浏览器抓取助手**（Python 直连持续被截断时用）

1. 浏览器打开视频页 → `F12` 控制台 → 粘贴 [`tools/browser-crawl.js`](tools/browser-crawl.js) 全部代码回车；
2. 脚本会用页面上下文自动翻完全部一级评论（热门 + 时间两轮去重）并补齐楼中楼，下载 `bilivault-<BV号>-comments.json`；
3. 命令行执行：

```bash
bilivault import-browser ~/Downloads/bilivault-BV1xxxxxxxxx-comments.json
bilivault add BV1xxxxxxxxx
```

`import-browser` 会把 JSON 落盘成 `comments_raw.jsonl` / `sub_cache/` / `crawl_comments.json`（`source=browser`），
`add` 看到后直接跳过 Python 翻页，继续入库、下载头像与视频并生成查看器。
多份导出 JSON 可以打包成一个 `.zip` 一次导入：`bilivault import-browser batch.zip`（自动跳过 `__MACOSX` 与非 JSON 文件）。

详细步骤、导出 JSON 结构与 FAQ 见 [`docs/browser-crawl.md`](docs/browser-crawl.md)。

手动格式（不用脚本时）：把 `data/<视频标题_BV号>/crawl_comments.json` 写成
`{"next_offset":"","page":0,"done":true,"all_count":0,"seen_offsets":[],"pinned_written":true,"source":"browser"}`
并自行准备 `comments_raw.jsonl`（每行 `{"pinned":bool,"rank_hot":int,"r":<接口原始 reply 对象>}`），`add` 会直接使用这份 raw 数据继续后续流程。

想从源头减少风控：在 `config/cookies.txt` 里写上自己浏览器已登录 B 站的 Cookie（至少 `SESSDATA`），或适当调大 `--interval`（如 1.5~2 秒）。

## 四、目录结构与工作原理

```mermaid
flowchart LR
    A["B 站接口<br/>view · seg.so · reply"] --> B["api.py<br/>抓取与归一化"]
    B --> C[("archive.db<br/>SQLite 增量快照")]
    B --> D["data/<br/>视频·封面·头像·表情"]
    C --> E["render.py<br/>生成静态站点"]
    D --> E
    E --> F["viewer/<br/>存档库 + 视频页"]
    F -->|deploy| G["GitHub Pages / 任意静态托管"]
```

```
bilivault/                 # Python 包（抓取/存储/渲染）
  api.py                   # B 站接口客户端：view、弹幕 protobuf、评论游标翻页、楼中楼
  store.py                 # SQLite：videos / users / comments / danmaku / sync_runs + 全文搜索
  fsutil.py                # 同盘硬链接去重（link_or_copy / try_hardlink），跨盘自动回退复制
  render.py                # 生成 viewer/ 静态站点
  cli.py                   # 命令行入口（add / build / list / search / doctor / serve / deploy / sync / export / import-browser）
  viewer_assets/           # 查看器模板（html/css/js）
tools/
  browser-crawl.js         # 浏览器端评论抓取助手（412 风控兜底）
tests/
  test_smoke.py            # 离线冒烟测试（unittest，不联网）
docs/
  browser-crawl.md         # 浏览器抓取助手使用说明
  screenshot-*.png         # README 截图
data/
  <BV号>/                  # cover.jpg、up.jpg、video.mp4、emotes.json、comments_raw.jsonl、sub_cache/
  avatars/<mid>.webp       # 全局头像缓存（48px webp）
  emotes/                  # 表情图片缓存
archive.db                 # SQLite 主库（评论永不删除，只标 gone）
viewer/                    # 生成的静态站点（可直接部署）
config/cookies.txt         # 可选
```

> **硬链接去重**：`viewer/` 和 `_pages/` 里的视频、封面、UP 头像、用户头像、表情图片，在**同一块磁盘**上都是指向 `data/` 原件的硬链接（`os.link`）——三处路径共用同一份磁盘数据，不重复占空间；`build` 与 `deploy` 会自动把旧的独立副本原地换成硬链接。如果 data 与输出目录不在同一分区（或文件系统不支持硬链接），自动回退为普通复制，功能不受影响。

## 五、数据说明与边界

- **评论**：一级评论按「热门」游标全量翻页；楼中楼按 `rcount` 全量抓取（主评论里内嵌的预览不足时才请求 `reply/reply`）。每条评论保存：rpid、发送者 mid、昵称、头像、等级、性别、大会员状态、正文（含表情占位 `[表情名]`）、时间、点赞、回复数、IP 属地、UP 是否点赞/回复。
- **弹幕**：`x/v2/dm/web/seg.so` protobuf 分段（每段 6 分钟）。保存：progress、mode、fontsize、color、ctime、正文、dmid、`mid_hash`。B 站弹幕接口**只返回发送者 UID 的 CRC32 哈希（8 位十六进制）**，不提供昵称——所以弹幕列表里的「发送者」只能显示这串哈希，无法还原成用户名。
- **多 P 视频**：默认抓第一 P 的弹幕与视频（`view.cid`）；`add --page N` 可指定第 N P 的弹幕（视频另存为 `data/<视频标题_BV号>/video_pN.mp4`，查看器只内嵌 `video.mp4`）。评论是视频维度的，不分 P。
- **下架检测**：`python -m bilivault sync` 会刷新全部存档的元数据；若 `view` 接口返回不可访问（-404 / -403 等），自动把 `videos.status` 标为 `notfound` 并重建查看器，页面和存档库卡片会显示「已下架 · 本地快照」，已有数据不受影响。
- **增量同步语义**：重复 `add` 时，新出现的评论/弹幕写入；旧快照里这轮没见到的标 `gone_at`（查看器里显示为「已消失」/「已不可见」）但不会删库。
- **合规提醒**：评论区含其他用户的公开信息（昵称、头像、IP 属地），弹幕/视频有版权。自用离线备份没问题；**公开部署到公网前请自行评估**，且不要用于商业用途、不要提供视频下载。

## 六、开发与测试

```bash
python -m unittest discover -s tests -v     # 离线冒烟测试（unittest，不联网）
python -m bilivault --help                  # CLI 帮助
python -m bilivault doctor                  # 项目体检（数据库 / 文件 / 查看器）
```

- `tests/test_smoke.py` 用合成数据覆盖：弹幕 XML 解析、评论字段归一化、`import-browser`（单文件 / zip / 异常输入）、SQLite 存取与 `gone` 标记、`build_video` / `build_library` 渲染、`list` / `export`（md+json）、`search` / `doctor`、硬链接去重（`fsutil.link_or_copy` / `try_hardlink` 跨盘回退、`_sync_tree` 原地转硬链接）。
- 仓库自带 GitHub Actions CI（`.github/workflows/ci.yml`）：Python 3.10 / 3.12 / 3.13 下编译检查 + 跑测试，并验证 `python -m build` 打包出的 wheel 能正常安装运行。
- 改动抓取/渲染逻辑后建议再跑一次真实 `add BV... --no-video` 做手工回归。

## 七、部署到 GitHub Pages

当前仓库：<https://github.com/2523936931a-svg/bilivault>

- `main` 分支：BiliVault 源代码（不含数据与站点）。
- `gh-pages` 分支：`viewer/` 生成的静态站点（根目录带 `.nojekyll` 与 `CNAME`）。
- 临时地址：<https://2523936931a-svg.github.io/bilivault/>
- 自定义域名：<http://bili.wcjjws7699.cv/>（ola.cv DNS：`CNAME bili → 2523936931a-svg.github.io`）

更新站点只需两条命令（把新的 `viewer/` 同步进 `_pages/`，保留 `.git` / `CNAME` / `.nojekyll`，自动 `git add` / `commit` / `push origin gh-pages`）：

```powershell
python -m bilivault build      # 1) 重建 viewer/
python -m bilivault deploy     # 2) 同步到 _pages 并推送上线（--no-push 只提交，--no-git 只同步文件）
```

手动做法等价于：`robocopy viewer _pages /MIR /XD .git /XF CNAME .nojekyll` 后在 `_pages/` 里 `git add -A && git commit -m deploy && git push origin gh-pages`。
`deploy --push-retries 5` 可在网络抖动时自动重试推送；`doctor` 会在视频超过 GitHub Pages 100 MB 单文件上限时给出提醒。

## 八、路线图

- [ ] 抓取侧：`--part all` 一次抓多 P 的弹幕与视频
- [ ] 数据：收藏夹 / UP 主投稿批量导入（需登录 Cookie）
- [ ] 数据：楼中楼增量同步
- [ ] 查看器：按关键词定位弹幕到进度、播放列表
- [ ] 发布：PyPI 自动发布工作流
- [x] 查看器：深色模式、评论区按时间范围过滤、弹幕搜索高亮与仅播匹配弹幕、弹幕开关记忆
- [x] 存档库：标签点击筛选、随机看一条、续播进度显示
- [x] 数据：`import-browser` 支持 zip 打包的多文件导入
- [x] 工具：跨存档全文搜索 `search`、项目体检 `doctor`
- [x] 文档：英文 README
- [x] 适配：移动端响应式布局

## 九、参与贡献

欢迎提 Issue、PR，或者只是点个 Star ⭐：

- 发现 Bug / 有功能建议：使用 [Issue 模板](https://github.com/2523936931a-svg/bilivault/issues/new/choose) 提交；
- 想改代码：先读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，跑 `python -m unittest discover -s tests -v` 确认测试通过；
- 想把 BiliVault 分享给别人：直接发仓库链接 <https://github.com/2523936931a-svg/bilivault> 或 [Releases](https://github.com/2523936931a-svg/bilivault/releases) 页即可，对方 `git clone` 后按「快速开始」使用（注意：仓库的 `gh-pages` 分支是演示站点，包含少量示例存档；只想拿工具可以只 clone `main` 分支或下载源码包）。

## 十、免责声明与许可

[MIT License](LICENSE)。仅用于个人学习与离线备份，请遵守 B 站用户协议并尊重原作者版权；
公开部署前请自行评估评论区个人信息与视频版权风险，请勿用于商业用途或提供视频下载。