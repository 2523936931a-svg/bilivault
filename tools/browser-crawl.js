/*!
 * BiliVault 浏览器端评论抓取助手（v1.1）
 * ---------------------------------------------------------------
 * 用途：当 Python 直连接口被 B 站 412 风控截断（首页只返回 2~3 条评论）时，
 *       改用真实浏览器页面上下文（自带登录 Cookie 与浏览器指纹）翻页抓取
 *       全部一级评论 + 楼中楼，并导出为 bilivault-<BV号>-comments.json。
 *
 * 用法：
 *   1. 用 Chrome / Edge 打开视频页  https://www.bilibili.com/video/BVxxxxxxxxxx/
 *      （停在该页面即可，不用手动滚到评论区）
 *   2. F12 打开开发者工具 → Console（控制台），把本文件全部代码粘贴进去，回车
 *   3. 等待控制台滚完进度，浏览器会自动下载 bilivault-BVxxxxxxxxxx-comments.json
 *   4. 回到命令行执行：
 *          bilivault import-browser bilivault-BVxxxxxxxxxx-comments.json
 *          bilivault add BVxxxxxxxxxx
 *      add 会自动复用刚导入的评论，继续下载头像 / 弹幕 / 视频并生成离线查看器。
 *
 * 抓取策略：
 *   - 一级评论：热门排序（mode=3）与时间排序（mode=2）各翻一轮并去重取并集；
 *   - 楼中楼：只对「接口内嵌预览不足 rcount」的主评论调用 reply/reply 分页补齐；
 *   - 每页间隔约 220ms，遇到接口非 0 返回会打印原因并停止。
 *   - 想脚本化调用可设置 window.__BILIVAULT_NO_DOWNLOAD__ = true 跳过自动下载，
 *     结果对象同时挂在 window.__BILIVAULT_EXPORT__ 上。
 */
(async () => {
  'use strict';
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const log = (...a) => console.log('[BiliVault]', ...a);

  const mBv = location.pathname.match(/\/video\/(BV[0-9A-Za-z]+)/);
  if (!mBv) {
    console.error('[BiliVault] 当前页面不是 B 站视频页，请先打开 https://www.bilibili.com/video/BVxxxx/');
    return;
  }
  const bvid = mBv[1];

  // ---- 1. 取 aid ----
  let aid = 0;
  try {
    const st = window.__INITIAL_STATE__;
    if (st) {
      if (typeof st.aid === 'number') aid = st.aid;
      else if (st.videoData && st.videoData.aid) aid = st.videoData.aid;
    }
  } catch (e) { /* ignore */ }
  if (!aid) {
    const jr = await fetch('https://api.bilibili.com/x/web-interface/view?bvid=' + bvid, { credentials: 'include' });
    const j = await jr.json();
    aid = j && j.data && j.data.aid;
  }
  if (!aid) {
    console.error('[BiliVault] 拿不到 Video 的 aid，请确认视频页能正常打开');
    return;
  }
  log('开始抓取 ' + bvid + '（aid=' + aid + '）… 可以继续浏览其他页面，不要关闭或刷新本标签');

  // ---- 2. 一级评论 ----
  const tops = [];
  const seenTop = new Set();
  let allCount = 0;

  function pushTop(r, pinned, rankHot) {
    const id = String(r.rpid_str || r.rpid);
    if (seenTop.has(id)) return;
    seenTop.add(id);
    tops.push({ pinned: !!pinned, rank_hot: rankHot, r: r });
  }

  async function crawlMain(mode) {
    let offset = '';
    let page = 0;
    const seenOff = new Set();
    let guard = 0;
    while (guard++ < 4000) {
      const url = 'https://api.bilibili.com/x/v2/reply/main?oid=' + aid +
        '&type=1&mode=' + mode + '&plat=1&web_location=1315875' +
        (offset ? '&pagination_str=' + encodeURIComponent(JSON.stringify({ offset: offset })) : '');
      const res = await fetch(url, { credentials: 'include' });
      if (!res.ok) { console.warn('[BiliVault] HTTP ' + res.status + '，停止该轮'); break; }
      const j = await res.json();
      if (j.code !== 0) { console.warn('[BiliVault] 接口返回 code=' + j.code + ' ' + (j.message || '') + '，停止该轮'); break; }
      const d = j.data || {};
      const reps = d.replies || [];
      const cur = d.cursor || {};
      allCount = Math.max(allCount, cur.all_count || 0);
      if (page === 0 && mode === 3) {
        const top = d.top || {};
        if (top.upper) pushTop(top.upper, true, -2);
        const trs = d.top_replies || [];
        for (let i = 0; i < trs.length; i++) pushTop(trs[i], true, -(trs.length - i));
      }
      for (let i = 0; i < reps.length; i++) pushTop(reps[i], false, page * 20 + i + 1);
      page++;
      if (page % 10 === 0 || page <= 2) {
        log('一级评论 mode=' + mode + ' 第 ' + page + ' 页 · 本页 ' + reps.length + ' 条 · 已去重 ' + tops.length + ' / 共约 ' + allCount);
      }
      const nxt = (cur.pagination_reply && cur.pagination_reply.next_offset) || '';
      if (cur.is_end || !nxt || seenOff.has(nxt) || reps.length === 0) break;
      seenOff.add(nxt);
      offset = nxt;
      await sleep(220);
    }
    log('一级评论 mode=' + mode + ' 完成，累计去重 ' + tops.length + ' 条');
  }

  await crawlMain(3);
  await crawlMain(2);

  if (tops.length === 0) {
    console.error('[BiliVault] 一条一级评论都没抓到——可能未登录 / 触发风控 / 评论区已关闭');
    return;
  }

  // ---- 3. 楼中楼（只补预览不够的） ----
  const subs = {};
  const rootsWithSubs = tops.filter((t) => (t.r.rcount || 0) > 0);
  const todo = rootsWithSubs.filter((t) => ((t.r.replies || []).length < (t.r.rcount || 0)));
  log('有楼中楼的主评论 ' + rootsWithSubs.length + ' 条，其中 ' + todo.length + ' 条需要分页补齐…');

  for (let k = 0; k < todo.length; k++) {
    const t = todo[k];
    const rootId = String(t.r.rpid_str || t.r.rpid);
    const got = new Map();
    (t.r.replies || []).forEach((r) => got.set(String(r.rpid_str || r.rpid), r));
    const need = t.r.rcount || 0;
    let pn = 1;
    while (got.size < need && pn <= 80) {
      const url = 'https://api.bilibili.com/x/v2/reply/reply?oid=' + aid + '&type=1&root=' + rootId +
        '&pn=' + pn + '&ps=20&web_location=333.788';
      let ok = false;
      try {
        const res = await fetch(url, { credentials: 'include' });
        const j = await res.json();
        if (j.code !== 0) {
          console.warn('[BiliVault] 楼中楼 ' + rootId + ' code=' + j.code + ' ' + (j.message || ''));
          break;
        }
        const d = j.data || {};
        const reps = d.replies || [];
        const total = (d.page && d.page.count) || need;
        reps.forEach((r) => got.set(String(r.rpid_str || r.rpid), r));
        if (reps.length === 0 || got.size >= total) { ok = true; break; }
        ok = true;
      } catch (e) {
        console.warn('[BiliVault] 楼中楼 ' + rootId + ' 请求异常：' + e);
        await sleep(600);
        continue;
      }
      pn++;
      await sleep(200);
      if (ok && pn > 80) break;
    }
    subs[rootId] = Array.from(got.values());
    if ((k + 1) % 20 === 0 || k + 1 === todo.length) log('楼中楼进度 ' + (k + 1) + '/' + todo.length);
  }

  // ---- 4. 导出 ----
  const out = {
    generator: 'BiliVault browser-crawl.js v1.1',
    bvid: bvid,
    aid: aid,
    exported_at: new Date().toISOString(),
    all_count: allCount,
    tops: tops,
    subs: subs,
  };
  window.__BILIVAULT_EXPORT__ = out;
  const fileName = 'bilivault-' + bvid + '-comments.json';
  if (!window.__BILIVAULT_NO_DOWNLOAD__) {
    const blob = new Blob([JSON.stringify(out)], { type: 'application/json' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 10000);
  }
  log('完成：一级评论 ' + tops.length + ' 条（去重后），楼中楼 ' + Object.keys(subs).length + ' 组。');
  log('已导出 ' + fileName + '。接下来在命令行执行：');
  log('  bilivault import-browser ' + fileName);
  log('  bilivault add ' + bvid);
  return out;
})().catch((e) => console.error('[BiliVault] 运行出错：', e));