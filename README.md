# BiliVault · B 站视频「弹幕 + 评论区」离线存档

把哔哩哔哩的视频、弹幕、评论区（含楼中楼、发言者昵称/头像/等级/IP 属地/点赞）完整抓下来，
在本地生成一个**高还原 B 站桌面视频页**的纯静态网页。原视频下架后，这个存档依然可以离线打开、正常浏览。

- 纯 Python 标准库抓取（无需 `requests` / `protobuf`），数据存 SQLite
- 生成纯静态 `viewer/` 目录，可直接双击 `index.html` 打开，也可整包丢到 GitHub Pages / Cloudflare Pages
- 反复 `add` 同一个视频即为**增量同步**：新评论/弹幕入库，消失的评论/弹幕标记为「已消失（gone）」但**永不删除**
- 视频本体用本机 `yt-dlp` 下载（可选 `--no-video`）

![离线视频页](docs/screenshot-video.png)

![存档库首页](docs/screenshot-library.png)

> 在线演示（GitHub Pages）：<http://bili.wcjjws7699.cv/>

## 一、快速开始

环境：Python 3.10+（仅标准库，无需 pip 安装第三方包），可选 `yt-dlp` + `ffmpeg`（用于下载视频，需自行安装并在 PATH 中）。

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
python -m bilivault add "https://www.bilibili.com/video/BV1oxmZz4EPL" --no-video   # 只存弹幕评论
python -m bilivault add BV1oxmZz4EPL --max-pages 2   # 调试：只抓前 2 页评论（不会标记 gone）
python -m bilivault build [BV号]                  # 用数据库重建查看器（不联网）
python -m bilivault list                          # 列出所有存档（含本地已存弹幕/评论条数）
python -m bilivault sync [--limit N]              # 刷新所有存档的播放/点赞等元数据，并检测原视频是否已下架
python -m bilivault export <BV号> [--format md|json] [--top 100] [--with-danmaku]   # 导出 Markdown / JSON
python -m bilivault serve --port 8000             # 本地起 http 服务预览 http://127.0.0.1:8000/
python -m bilivault deploy                        # 把 viewer/ 同步到 _pages 并推送 gh-pages（上线）
```

打开 `viewer/index.html` 是存档库首页；`viewer/v/<BV号>/index.html` 是单个视频页。

### 登录 Cookie（可选）

匿名即可抓 view / 弹幕 / 评论 / 楼中楼；带上自己浏览器（已登录）的 Cookie 可以提高限额、看到部分登录后内容：

- 环境变量 `BILIVAULT_COOKIE="SESSDATA=...; bili_jct=...; buvid3=..."`，或
- 写到 `config/cookies.txt`（整行 Cookie 字符串）

## 二、查看器还原了哪些东西

**视频页（`viewer/v/<BV号>/index.html`）**

- 顶栏、标题、播放/弹幕/发布时间、UP 主卡片、三连数据、简介折叠、标签
- 自定义播放器：本地 `video.mp4` + Canvas 弹幕引擎（滚动/顶部/底部、颜色字号、透明度、速度、开关、倍速、音量、全屏）；没下载视频时用封面图占位
- **弹幕设置**（保存在浏览器 localStorage）：不透明度 / 字号 / 速度、滚动/顶部/底部/彩色开关、**屏蔽词**（逗号或空格分隔）
- **高能进度条**（进度条上方按弹幕密度画的小柱状图）、hover 显示时间气泡
- **快捷键**：空格 播放/暂停、← / → 快退/快进 5s、↑ / ↓ 音量、M 静音、D 弹幕开关、F 全屏
- **工具箱**：截取当前画面（视频帧 + 弹幕层 PNG，需 http(s) 下打开）、画中画、宽屏模式（隐藏右栏放大播放器）、循环播放
- **播放进度记忆**：离开后再打开会提示「上次看到 mm:ss，继续播放 / 从头开始」
- 右栏弹幕列表：搜索框（按内容或发送者哈希过滤）、类型统计（滚/顶/底）、点击跳转到进度、已消失弹幕置灰
- 评论区：置顶 / 最热 / 最新 / 按点赞 切换、「只看 UP 相关」、搜索主评论+楼中楼并**高亮关键词**、分页加载更多、表情图片、LV 等级、大会员、UP 主点赞/回复标记、IP 属地
- 楼中楼：默认折叠 3 条 → 20 条 → 全部；**显示「回复 @某人」**；被删除的足迹标记「已不可见」
- **用户名片**：点任意头像/昵称，弹出 TA 在本视频的发言数、累计获赞、IP 属地、最早发言时间
- 「接下来播放」其他存档、「关于这个存档」（采集时间、条数、**历次同步记录**）、**导出评论 JSON / 弹幕 CSV** 按钮、回到顶部

**存档库首页（`viewer/index.html`）**：卡片网格列出所有视频；顶部汇总（存档数 / 已存弹幕 / 已存评论 / UP 主数）、实时搜索（标题 / UP 主 / BV 号 / 标签）、排序（采集时间 / 播放 / 评论 / 弹幕）、状态筛选（全部 / 正常 / 已下架）；顶部搜索框带 `?q=` 参数可直接跳转过滤。

## 三、目录结构

```
bilivault/                 # Python 包（抓取/存储/渲染）
  api.py                   # B 站接口客户端：view、弹幕 protobuf、评论游标翻页、楼中楼
  store.py                 # SQLite：videos / users / comments / danmaku / sync_runs
  render.py                # 生成 viewer/ 静态站点
  cli.py                   # 命令行入口（add / build / list / serve / deploy / sync / export）
  viewer_assets/           # 查看器模板（html/css/js）
data/
  <BV号>/                  # cover.jpg、up.jpg、video.mp4、emotes.json
  avatars/<mid>.webp       # 全局头像缓存（48px webp）
  emotes/                  # 表情图片缓存
archive.db                 # SQLite 主库（评论永不删除，只标 gone）
viewer/                    # 生成的静态站点（可直接部署）
config/cookies.txt         # 可选
```

## 四、数据说明与边界

- **评论**：一级评论按「热门」游标全量翻页；楼中楼按 `rcount` 全量抓取（主评论里内嵌的预览不足时才请求 `reply/reply`）。每条评论保存：rpid、发送者 mid、昵称、头像、等级、性别、大会员状态、正文（含表情占位 `[表情名]`）、时间、点赞、回复数、IP 属地、UP 是否点赞/回复。
- **弹幕**：`x/v2/dm/web/seg.so` protobuf 分段（每段 6 分钟）。保存：progress、mode、fontsize、color、ctime、正文、dmid、`mid_hash`。B 站弹幕接口**只返回发送者 UID 的 CRC32 哈希（8 位十六进制）**，不提供昵称——所以弹幕列表里的「发送者」只能显示这串哈希，无法还原成用户名。
- **多 P 视频**：默认抓第一 P 的弹幕与视频（`view.cid`）；`add --page N` 可指定第 N P 的弹幕（视频另存为 `data/<bvid>/video_pN.mp4`，查看器只内嵌 `video.mp4`）。评论是视频维度的，不分 P。
- **下架检测**：`python -m bilivault sync` 会刷新全部存档的元数据；若 `view` 接口返回不可访问（-404 / -403 等），自动把 `videos.status` 标为 `notfound` 并重建查看器，页面和存档库卡片会显示「已下架 · 本地快照」，已有数据不受影响。
- **合规提醒**：评论区含其他用户的公开信息（昵称、头像、IP 属地），弹幕/视频有版权。自用离线备份没问题；**公开部署到公网前请自行评估**，且不要用于商业用途、不要提供视频下载。

## 五、常见问题：412 风控与断点续抓

匿名高频请求评论接口时，B 站会依次触发：`HTTP 412` → 冷却 → 之后一段时间内返回「首页只有 2~3 条评论且 `is_end=true`」的截断假数据。

- 代码已内置防护：`api.py` 遇到 412 会全局冷却（60s → 120s → …）后重试；`cli.py` 识别到「首页不足 10 条但 total 很大」的截断响应时直接报错退出，**不会**把截断数据当成完整快照去误标 `gone`。
- 一级评论每抓完一页都会落盘到 `data/<bvid>/comments_raw.jsonl` 并更新 `data/<bvid>/crawl_comments.json`；中途失败后再次执行同一条 `add` 命令即可从断点继续。
- 楼中楼每条主评论的结果缓存在 `data/<bvid>/sub_cache/<rpid>.json`，重跑不会重复请求。
- 如果 Python 端持续被截断，可以把 `data/<bvid>/crawl_comments.json` 写成 `{"next_offset":"","page":0,"done":true,"all_count":0,"seen_offsets":[],"pinned_written":true,"source":"browser"}` 并自行准备好 `comments_raw.jsonl`（每行 `{"pinned":bool,"rank_hot":int,"r":<接口原始 reply 对象>}`），`add` 会直接跳过翻页、使用这份 raw 数据继续后续流程。
- 想彻底避免 412：在 `config/cookies.txt` 里写上自己浏览器已登录 B 站的 Cookie（至少 `SESSDATA`），或适当调大 `--interval`（如 1.5~2 秒）。

## 六、部署到 GitHub Pages（已部署）

当前仓库：<https://github.com/2523936931a-svg/bilivault>

- `main` 分支：BiliVault 源代码（不含数据与站点）。
- `gh-pages` 分支：`viewer/` 生成的静态站点（根目录带 `.nojekyll` 与 `CNAME`）。
- 临时地址：<https://2523936931a-svg.github.io/bilivault/>
- 自定义域名：<https://bili.wcjjws7699.cv/>（ola.cv DNS：`CNAME bili → 2523936931a-svg.github.io`）

更新站点只需一条命令（把新的 `viewer/` 同步进 `_pages/`，保留 `.git` / `CNAME` / `.nojekyll`，自动 `git add` / `commit` / `push origin gh-pages`）：

```powershell
python -m bilivault build      # 1) 重建 viewer/
python -m bilivault deploy     # 2) 同步到 _pages 并推送上线（--no-push 只提交，--no-git 只同步文件）
```

手动做法等价于：`robocopy viewer _pages /MIR /XD .git /XF CNAME .nojekyll` 后在 `_pages/` 里 `git add -A && git commit -m deploy && git push origin gh-pages`。

## 七、许可证

[MIT License](LICENSE)。仅用于个人学习与离线备份，请遵守 B 站用户协议并尊重原作者版权；公开部署前请自行评估评论区个人信息与视频版权风险。