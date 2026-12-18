# BiliVault · B 站视频「弹幕 + 评论区」离线存档

把哔哩哔哩的视频、弹幕、评论区（含楼中楼、发言者昵称/头像/等级/IP 属地/点赞）完整抓下来，
在本地生成一个**高还原 B 站桌面视频页**的纯静态网页。原视频下架后，这个存档依然可以离线打开、正常浏览。

- 纯 Python 标准库抓取（无需 `requests` / `protobuf`），数据存 SQLite
- 生成纯静态 `viewer/` 目录，可直接双击 `index.html` 打开，也可整包丢到 GitHub Pages / Cloudflare Pages
- 反复 `add` 同一个视频即为**增量同步**：新评论/弹幕入库，消失的评论/弹幕标记为「已消失（gone）」但**永不删除**
- 视频本体用本机 `yt-dlp` 下载（可选 `--no-video`）

## 一、快速开始

环境：Python 3.10+（开发用 3.13），可选 `yt-dlp` + `ffmpeg`（用于下载视频）。

```powershell
# 在项目根目录执行
python -m bilivault add BV1oxmZz4EPL              # 抓取（含视频下载、生成查看器）
python -m bilivault add "https://www.bilibili.com/video/BV1oxmZz4EPL" --no-video   # 只存弹幕评论
python -m bilivault add BV1oxmZz4EPL --max-pages 2   # 调试：只抓前 2 页评论（不会标记 gone）
python -m bilivault build [BV号]                  # 用数据库重建查看器（不联网）
python -m bilivault list                          # 列出所有存档
python -m bilivault serve --port 8000             # 本地起 http 服务预览 http://127.0.0.1:8000/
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
- 右栏弹幕列表（按时间排序、点击跳转进度、已消失弹幕置灰）
- 评论区：置顶 / 最热 / 最新切换、搜索过滤、分页加载更多、表情图片、LV 等级、大会员、UP 主点赞/回复标记、IP 属地、楼中楼展开（默认折叠 3 条）
- 「接下来播放」其他存档、「关于这个存档」信息（采集时间、条数、快照记录）

**存档库首页（`viewer/index.html`）**：卡片网格列出所有视频，可搜索。

## 三、目录结构

```
bilivault/                 # Python 包（抓取/存储/渲染）
  api.py                   # B 站接口客户端：view、弹幕 protobuf、评论游标翻页、楼中楼
  store.py                 # SQLite：videos / users / comments / danmaku / sync_runs
  render.py                # 生成 viewer/ 静态站点
  cli.py                   # 命令行入口（add / build / list / serve）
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
- **多 P 视频**：目前只抓主 cid（第一 P）。
- **下架后**：再次 `add` 已下架视频时 `view` 接口报错，程序会退出但已有存档不受影响；如需标注状态可手动在 `archive.db` 把 `videos.status` 改成 `notfound` 后执行 `build`。
- **合规提醒**：评论区含其他用户的公开信息（昵称、头像、IP 属地），弹幕/视频有版权。自用离线备份没问题；**公开部署到公网前请自行评估**，且不要用于商业用途、不要提供视频下载。

## 五、部署到 GitHub Pages（可选）

```powershell
# 在 viewer/ 目录内初始化一个 git 仓库，推到 gh-pages 分支即可（公开仓库首次推送 gh-pages 会自动启用 Pages）
git init
git remote add origin https://github.com/<用户名>/bilivault.git
git add -A
git commit -m "deploy"
git push -u origin gh-pages
```

自定义域名：在 `viewer/` 下放一个 `CNAME` 文件写子域名（如 `bili.example.com`），再到域名 DNS 面板添加
`CNAME  bili  ->  <用户名>.github.io`，等几分钟证书签发完成即可。