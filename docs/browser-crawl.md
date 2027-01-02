# 浏览器抓取助手（应对 412 风控）

B 站评论接口对“非浏览器”的匿名请求风控很严：先是 `HTTP 412`，接着一段时间内
`/x/v2/reply/main` 首页只返回 2~3 条评论且 `cursor.is_end=true`（假末页）。
`bilivault add` 会识别这种截断并报 `[STUB]` 退出，不会把截断数据当成完整快照。

遇到这种情况，用真实浏览器（自带登录 Cookie 与浏览器指纹）在视频页里翻页抓取，
再把结果交给 BiliVault 继续后面的入库、下载与渲染流程。

## 三步搞定

### 1. 在浏览器里运行抓取脚本

1. 用 Chrome / Edge 打开视频页，例如 `https://www.bilibili.com/video/BV1xxxxxxxxx/`
   （停在能正常播放的页面即可，不需要滚到评论区；登录 B 站账号效果更好）。
2. `F12` 打开开发者工具 → 切到 **Console（控制台）**。
3. 打开仓库里的 [`tools/browser-crawl.js`](../tools/browser-crawl.js)，全选复制，
   粘贴进控制台回车。

控制台会滚动打印进度：

```
[BiliVault] 开始抓取 BV1xxxxxxxxx（aid=123456789）…
[BiliVault] 一级评论 mode=3 第 1 页 · 本页 20 条 · 已去重 22 / 共约 27422
...
[BiliVault] 有楼中楼的主评论 1917 条，其中 666 条需要分页补齐…
[BiliVault] 完成：一级评论 10816 条（去重后），楼中楼 666 组。
```

跑完后浏览器会自动下载 `bilivault-<BV号>-comments.json`（放到「下载」目录）。

> 如果视频评论很多，需要跑几分钟，期间**不要关闭或刷新这个标签页**；
> 脚本每页间隔约 220ms，本身已经限速，一般不会触发风控。

### 2. 导入抓取结果

```bash
bilivault import-browser Downloads/bilivault-BV1xxxxxxxxx-comments.json
# 或者： python -m bilivault import-browser ...
```

它会在 `data/<视频标题_BV号>/` 下生成 `add` 能直接复用的三样东西：

| 文件 | 说明 |
|---|---|
| `comments_raw.jsonl` | 一级评论原始数据（每行 `{"pinned","rank_hot","r"}`，`r` 为接口原始 reply 对象） |
| `sub_cache/<rpid>.json` | 需要翻页补齐的楼中楼回复原始对象数组 |
| `crawl_comments.json` | 标记 `{"done": true, "source": "browser", ...}`，`add` 看到它就会跳过 Python 翻页 |

### 3. 继续正常的 add 流程

```bash
bilivault add BV1xxxxxxxxx
```

- [2/6] 弹幕（Python 直连 seg.so + XML 弹幕池，这一步一般不会被风控）
- [3/6] 检测到已导入的 browser raw → 跳过翻页
- [4/6] 复用 `sub_cache/`，只对没缓存的才请求接口
- [5/6] 入库；[6/6] 下载头像 / 视频并生成查看器

之后照常 `bilivault deploy` 上线即可。

## 导出 JSON 的结构

```jsonc
{
  "generator": "BiliVault browser-crawl.js v1.1",
  "bvid": "BV1xxxxxxxxx",
  "aid": 123456789,
  "exported_at": "2026-12-19T08:00:00.000Z",
  "all_count": 27422,          // 接口给的评论总数（含楼中楼）
  "tops": [                    // 一级评论（热门 + 时间两轮去重后的并集）
    {"pinned": false, "rank_hot": 1, "r": { /* 接口原始 reply 对象 */ }}
  ],
  "subs": {                    // 仅包含「内嵌预览条数 < rcount」、需要分页补齐的主评论
    "309495043473": [ /* 接口原始 reply 对象 */ ]
  }
}
```

`r` 保持接口原样，方便以后重新归一化；`import-browser` 不需要联网。

## 常见问题

**Q：粘贴后没反应 / 提示不是视频页？**
确认地址是 `https://www.bilibili.com/video/BV.../`，而不是 `b23.tv` 短链跳转前的页面。

**Q：控制台报 412 或 `code=-352`？**
说明当前浏览器也被风控了。先手动打开评论区刷一下、或登录后重试；
必要时把 `tools/browser-crawl.js` 里的 `await sleep(220)` 调大（如 500~800ms）。

**Q：没有弹出下载？**
检查浏览器是否拦截了自动下载（地址栏右侧图标），或手动在控制台执行：
`copy(JSON.stringify(window.__BILIVAULT_EXPORT__))` 再粘贴保存为 `.json`。

**Q：能抓评论，但 Python 端后面 `add` 还是卡在接口上？**
`add` 还会请求视频元数据、弹幕、以及没有 `sub_cache` 的主评论楼中楼。
如果这几步也被风控：把 `config/cookies.txt` 填上登录 Cookie（见主 README「登录 Cookie」），
并适当调大 `--interval`。