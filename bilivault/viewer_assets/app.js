/* BiliVault 离线视频页 — 原生 JS，无外部依赖 */
(function () {
  'use strict';
  var D = window.__BILI_DATA__;
  if (!D) { document.body.innerHTML = '<p style="padding:40px;text-align:center">缺少 data.js</p>'; return; }
  var meta = D.meta || {};
  var owner = meta.owner || {};
  var ownerMid = String(owner.mid || '');
  var BVID = meta.bvid || 'video';
  var stat = meta.stat || {};

  // ---------------- helpers ----------------
  function $(s, r) { return (r || document).querySelector(s); }
  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }
  function pad2(n) { return String(n).padStart(2, '0'); }
  function fmtNum(n) {
    n = Number(n) || 0;
    if (n >= 100000000) return (n / 100000000).toFixed(1).replace(/\.0$/, '') + '亿';
    if (n >= 10000) return (n / 10000).toFixed(1).replace(/\.0$/, '') + '万';
    return String(n);
  }
  function fmtDur(sec) {
    sec = Math.max(0, Math.floor(Number(sec) || 0));
    var h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h > 0 ? h + ':' + pad2(m) + ':' + pad2(s) : pad2(m) + ':' + pad2(s);
  }
  function fmtDateTime(ts) {
    var d = new Date(ts * 1000);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }
  function fmtDate(ts) {
    var d = new Date(ts * 1000);
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate());
  }
  function fmtMonthDayTime(ts) {
    var d = new Date(ts * 1000);
    return pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
  }
  var ARCHIVED_MS = Number(meta.archived_ms) || Date.now();
  function fmtAgo(ts) {
    var diff = ARCHIVED_MS - ts * 1000;
    if (diff < 60000) return '刚刚';
    if (diff < 3600000) return Math.floor(diff / 60000) + '分钟前';
    if (diff < 86400000) return Math.floor(diff / 3600000) + '小时前';
    if (diff < 86400000 * 30) return Math.floor(diff / 86400000) + '天前';
    return fmtDate(ts);
  }
  function cssColor(n) {
    n = (Number(n) || 16777215) >>> 0;
    return '#' + ('000000' + n.toString(16)).slice(-6);
  }
  function lsGet(k) { try { return window.localStorage.getItem(k); } catch (e) { return null; } }
  function lsSet(k, v) { try { window.localStorage.setItem(k, v); } catch (e) {} }

  var ICONS = {
    play: '<svg class="icon" viewBox="0 0 24 24"><path d="M7 4.5v15l13-7.5z"/></svg>',
    pause: '<svg class="icon" viewBox="0 0 24 24"><path d="M6 4h4v16H6zm8 0h4v16h-4z"/></svg>',
    playSmall: '<svg class="icon" viewBox="0 0 24 24"><path d="M8 5v14l11-7z"/></svg>',
    danmaku: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 4h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H9l-5 4v-4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zm3 4v2h10V8H7zm0 4v2h7v-2H7z"/></svg>',
    like: '<svg class="icon" viewBox="0 0 24 24"><path d="M2 10h4v11H2zm5 0 4.5-7.5c.5-.8 1.7-1 2.4-.3.5.5.6 1.2.4 1.9L13 10h5.6c1.3 0 2.2 1.2 1.9 2.4l-1.6 6.6c-.3 1.2-1.3 2-2.5 2H7z"/></svg>',
    likeSmall: '<svg class="icon" viewBox="0 0 24 24"><path d="M2 10h4v11H2zm5 0 4.5-7.5c.5-.8 1.7-1 2.4-.3.5.5.6 1.2.4 1.9L13 10h5.6c1.3 0 2.2 1.2 1.9 2.4l-1.6 6.6c-.3 1.2-1.3 2-2.5 2H7z"/></svg>',
    dislike: '<svg class="icon" viewBox="0 0 24 24" style="transform:rotate(180deg)"><path d="M2 10h4v11H2zm5 0 4.5-7.5c.5-.8 1.7-1 2.4-.3.5.5.6 1.2.4 1.9L13 10h5.6c1.3 0 2.2 1.2 1.9 2.4l-1.6 6.6c-.3 1.2-1.3 2-2.5 2H7z"/></svg>',
    coin: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm0 4.2 1.9 3.8 4.2.6-3 3 .7 4.2-3.8-2-3.8 2 .7-4.2-3-3 4.2-.6z"/></svg>',
    star: '<svg class="icon" viewBox="0 0 24 24"><path d="m12 2 2.9 6.3 6.9.7-5.2 4.6 1.5 6.8L12 17l-6.1 3.4 1.5-6.8L2.2 9l6.9-.7z"/></svg>',
    share: '<svg class="icon" viewBox="0 0 24 24"><path d="M14 5v4C7 9.5 4 14 3 19c2.5-3.5 6-5 11-5v4l7-6.5z"/></svg>',
    reply: '<svg class="icon" viewBox="0 0 24 24"><path d="M10 4 2 11l8 7v-4.5c5 0 8.5 1.5 11 5-1-5.5-4-10-11-10.4z"/></svg>'
  };

  // ---------------- emote / message（支持关键词高亮） ----------------
  var EMOTES = D.emotes || {};
  function hlText(s, kw) {
    var out = esc(s);
    if (!kw) return out;
    var k = esc(kw).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    try { return out.replace(new RegExp(k, 'gi'), function (m) { return '<mark>' + m + '</mark>'; }); } catch (e) { return out; }
  }
  function renderMessage(msg, kw) {
    msg = String(msg == null ? '' : msg);
    var out = '', re = /\[([^\[\]]{1,16})\]/g, last = 0, m;
    while ((m = re.exec(msg))) {
      out += hlText(msg.slice(last, m.index), kw);
      var p = EMOTES[m[0]];
      out += p ? '<img class="emote" src="' + esc(p) + '" alt="' + esc(m[1]) + '" loading="lazy">' : hlText(m[0], kw);
      last = re.lastIndex;
    }
    out += hlText(msg.slice(last), kw);
    return out;
  }

  // ---------------- header / meta / desc / tags ----------------
  document.title = (meta.title || '视频') + '_哔哩哔哩_bilibili';

  (function initHeaderSearch() {
    var inp = $('#headerSearch'), btn = $('#headerSearchBtn');
    if (!inp) return;
    inp.placeholder = '搜索存档库…';
    function go() {
      var q = (inp.value || '').trim();
      window.location.href = '../../index.html' + (q ? '?q=' + encodeURIComponent(q) : '');
    }
    btn.onclick = go;
    inp.addEventListener('keydown', function (e) { if (e.key === 'Enter') go(); });
  })();

  $('#titleText').textContent = meta.title || '';

  (function renderMeta() {
    var archivedText = meta.archived_at || '';
    var h = '';
    h += '<span class="mi">' + ICONS.playSmall + '<span>' + fmtNum(stat.view) + '</span></span>';
    h += '<span class="mi">' + ICONS.danmaku + '<span>' + fmtNum(stat.danmaku) + '</span></span>';
    h += '<span class="mi">' + esc(fmtDateTime(meta.pubdate || 0)) + '</span>';
    h += '<span class="mi">未经作者授权，禁止转载</span>';
    h += '<span class="archive-pill">● 离线存档 · 采集于 ' + esc(archivedText) + '</span>';
    if (meta.status === 'notfound') h += '<span class="status-pill">已下架 · 本地快照</span>';
    $('#metaRow').innerHTML = h;
  })();

  (function renderDesc() {
    var desc = String(meta.desc || '').trim() || '（简介为空）';
    var el = $('#descText');
    el.textContent = desc;
    var btn = $('#descToggle');
    setTimeout(function () {
      if (el.scrollHeight > 80) {
        btn.classList.add('show');
        btn.onclick = function () {
          var c = el.classList.toggle('collapsed');
          btn.textContent = c ? '展开更多' : '收起';
        };
      }
    }, 60);
  })();

  (function renderTags() {
    var tags = (meta.tags || []).slice(0, 10);
    if (!tags.length && meta.tname) tags = [meta.tname];
    $('#tagsRow').innerHTML = tags.map(function (t) { return '<span class="tag">' + esc(t) + '</span>'; }).join('');
  })();

  // ---------------- action row ----------------
  (function renderActions() {
    var a = [
      { k: 'like', icon: ICONS.like, n: stat.like, cls: ' like', label: '点赞' },
      { k: 'coin', icon: ICONS.coin, n: stat.coin, label: '投币' },
      { k: 'star', icon: ICONS.star, n: stat.favorite, label: '收藏' },
      { k: 'share', icon: ICONS.share, n: stat.share, label: '转发' }
    ];
    $('#actionRow').innerHTML = a.map(function (x) {
      return '<button class="action' + (x.cls || '') + '" data-act="' + x.k + '" title="离线存档：仅展示当时的数字">' + x.icon + '<span>' + fmtNum(x.n) + '</span></button>';
    }).join('');
    $('#actionRow').onclick = function () { /* 离线存档：仅展示 */ };
  })();

  // ---------------- UP 主卡片 ----------------
  (function renderUp() {
    var av = $('#upAvatar');
    if (meta.up_face) av.src = meta.up_face;
    $('#upName').textContent = owner.name || '未知 UP 主';
    $('#upSign').textContent = 'UID: ' + (owner.mid || '-') + (meta.tname ? ' · 分区：' + meta.tname : '');
  })();

  // ---------------- 播放器 ----------------
  var video = $('#video'), player = $('#player'), canvas = $('#dmCanvas'), ctx = canvas.getContext('2d');
  var hasVideo = !!meta.video;
  if (hasVideo) {
    video.src = meta.video;
    video.poster = meta.cover || 'cover.jpg';
  } else {
    $('#noVideo').hidden = false;
    player.classList.add('no-video');
  }

  var W = 0, H = 0, DPR = 1;
  // 弹幕开关：像 B 站一样记住上次选择（bv_dm_on = '0' 表示关闭），所有视频页共用
  var dmOn = lsGet('bv_dm_on') !== '0';
  // 弹幕设置（持久化到 localStorage）
  var DM_CFG_KEY = 'bv_dm_cfg';
  var dmCfg = { opacity: 0.9, scale: 1, speed: 1, scroll: true, top: true, bottom: true, colorful: true, block: [] };
  try {
    var savedCfg = JSON.parse(lsGet(DM_CFG_KEY) || '{}');
    if (savedCfg && typeof savedCfg === 'object') {
      Object.keys(dmCfg).forEach(function (k) { if (savedCfg[k] !== undefined) dmCfg[k] = savedCfg[k]; });
    }
  } catch (e) {}
  if (!Array.isArray(dmCfg.block)) dmCfg.block = [];
  function saveDmCfg() { lsSet(DM_CFG_KEY, JSON.stringify(dmCfg)); }

  var DM = [];
  (D.danmaku || []).forEach(function (d) {
    if (!d[5]) return;
    var mode = Number(d[1]) || 1;
    if (mode === 7 || mode === 8 || mode === 9) return; // 高级/代码弹幕不渲染
    DM.push({ t: Number(d[0]) / 1000, mode: mode, color: d[2], size: Number(d[3]) || 25, ctime: d[4], text: d[5], hash: d[7] || '' });
  });
  DM.sort(function (a, b) { return a.t - b.t; });

  function dmAllowed(item) {
    if (item.mode === 5) { if (!dmCfg.top) return false; }
    else if (item.mode === 4) { if (!dmCfg.bottom) return false; }
    else { if (!dmCfg.scroll) return false; }
    if (!dmCfg.colorful && ((Number(item.color) || 0) >>> 0) !== 16777215) return false;
    if (dmCfg.block.length) {
      var txt = String(item.text || '').toLowerCase();
      for (var i = 0; i < dmCfg.block.length; i++) {
        if (dmCfg.block[i] && txt.indexOf(dmCfg.block[i]) >= 0) return false;
      }
    }
    if (dmMatchOnly && dmQuery) {
      var q = dmQuery.toLowerCase();
      if (String(item.text || '').toLowerCase().indexOf(q) < 0 &&
          String(item.hash || '').toLowerCase().indexOf(q) < 0) return false;
    }
    return true;
  }

  var active = [], dmIdx = 0, lastT = -1;
  var scrollLanes = [], topLanes = [], bottomLanes = [];
  var BASE_FONT = 25, GAP = 26, STATIC_DUR = 4.6, SCROLL_SEC = 7.5;
  var topPad = 34, lineH = 30, scrollCount = 10, staticCount = 4;

  function calcLayout() {
    var basePx = Math.max(12, BASE_FONT * (H / 1080) * 1.8 * dmCfg.scale);
    lineH = Math.round(basePx * 1.32);
    topPad = Math.max(14, Math.round(H * 0.04));
    scrollCount = Math.max(1, Math.floor((H * 0.80 - topPad) / lineH));
    staticCount = Math.max(1, Math.min(4, Math.floor(scrollCount / 2)));
    scrollLanes = new Array(scrollCount).fill(-1e9);
    topLanes = new Array(staticCount).fill(-1e9);
    bottomLanes = new Array(staticCount).fill(-1e9);
  }

  function resetDm(t) {
    active = [];
    calcLayout();
    // 回放最近 12 秒内仍在屏幕上的弹幕
    var from = Math.max(0, t - 12);
    var lo = 0, hi = DM.length;
    while (lo < hi) { var mid = (lo + hi) >> 1; if (DM[mid].t < from) lo = mid + 1; else hi = mid; }
    var i = lo;
    while (i < DM.length && DM[i].t <= t) { trySpawn(DM[i]); i++; }
    dmIdx = i;
    lastT = t;
  }

  function trySpawn(item) {
    if (item.t < 0) return;
    if (!dmAllowed(item)) return;
    var basePx = Math.max(12, item.size * (H / 1080) * 1.8 * dmCfg.scale);
    ctx.font = 'bold ' + basePx + 'px "Microsoft YaHei", "PingFang SC", sans-serif';
    var tw = ctx.measureText(item.text).width + 6;
    var color = cssColor(item.color);
    if (item.mode === 4 || item.mode === 5) {
      var lanes = item.mode === 5 ? topLanes : bottomLanes;
      for (var i = 0; i < lanes.length; i++) {
        if (lanes[i] <= item.t) {
          lanes[i] = item.t + STATIC_DUR;
          var y = item.mode === 5 ? topPad + i * lineH : H - 52 - i * lineH;
          active.push({ kind: 'static', t0: item.t, dur: STATIC_DUR, x: Math.max(0, (W - tw) / 2), y: y, px: basePx, color: color, text: item.text, w: tw });
          return;
        }
      }
      return;
    }
    var v = (W / SCROLL_SEC) * dmCfg.speed;
    for (var j = 0; j < scrollLanes.length; j++) {
      if (scrollLanes[j] <= item.t) {
        scrollLanes[j] = item.t + (tw + GAP) / v;
        active.push({ kind: 'scroll', t0: item.t, x0: W, y: topPad + j * lineH, px: basePx, color: color, text: item.text, w: tw, v: v });
        return;
      }
    }
  }

  function drawDm(t) {
    ctx.clearRect(0, 0, W, H);
    if (!dmOn) return;
    for (var i = active.length - 1; i >= 0; i--) {
      var a = active[i], x, y;
      if (a.kind === 'scroll') {
        x = a.x0 - (t - a.t0) * a.v;
        if (x + a.w < 0) { active.splice(i, 1); continue; }
        y = a.y;
      } else {
        if (t - a.t0 > a.dur) { active.splice(i, 1); continue; }
        x = a.x; y = a.y;
      }
      ctx.font = 'bold ' + a.px + 'px "Microsoft YaHei", "PingFang SC", sans-serif';
      ctx.textBaseline = 'top';
      ctx.textAlign = 'left';
      ctx.globalAlpha = dmCfg.opacity;
      ctx.lineWidth = Math.max(1.6, a.px / 11);
      ctx.strokeStyle = 'rgba(0,0,0,0.62)';
      ctx.lineJoin = 'round';
      ctx.strokeText(a.text, x, y);
      ctx.fillStyle = a.color;
      ctx.fillText(a.text, x, y);
    }
    ctx.globalAlpha = 1;
  }

  function resizeCanvas() {
    var r = player.getBoundingClientRect();
    W = Math.round(r.width); H = Math.round(r.height);
    DPR = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, Math.round(W * DPR));
    canvas.height = Math.max(1, Math.round(H * DPR));
    ctx.setTransform(DPR, 0, 0, DPR, 0, 0);
    resetDm(video.currentTime || 0);
    drawDm(video.currentTime || 0);
    drawHeat();
  }

  var dmNoteBase = '';
  function refreshDmNote() {
    var el = $('#dmNote');
    if (!el) return;
    if (!dmOn) el.textContent = dmNoteBase ? '弹幕已关闭 · 点「弹幕开关」或按 D 开启' : '';
    else el.textContent = dmNoteBase;
  }
  function updateDmNote() {
    var n = (D.danmaku || []).length;
    $('#dmBarCount').innerHTML = ICONS.danmaku + ' 已存档弹幕 ' + fmtNum(n) + ' 条';
    $('#dmSideCount').textContent = fmtNum(n);
    dmNoteBase = n ? ('已存档弹幕 ' + fmtNum(n) + ' 条' + (meta.status === 'notfound' ? ' · 视频已下架' : '')) : '';
    refreshDmNote();
  }
  updateDmNote();

  // --- 控制条 ---
  var progress = $('#progress'), playedEl = $('#progressPlayed'), bufferedEl = $('#progressBuffered'), thumbEl = $('#progressThumb');
  var playIcon = $('#playIcon'), timeLabel = $('#timeLabel'), seekTip = $('#seekTip');
  var dragging = false;

  function setPlayIcon() {
    playIcon.innerHTML = (hasVideo && !video.paused) ? '<path d="M6 4h4v16H6zm8 0h4v16h-4z"/>' : '<path d="M7 4.5v15l13-7.5z"/>';
  }
  function durationOf() { return (isFinite(video.duration) && video.duration > 0) ? video.duration : (meta.duration || 0); }
  function updateProgressUI() {
    var dur = durationOf() || 1;
    var cur = video.currentTime || 0;
    var pct = Math.min(100, Math.max(0, cur / dur * 100));
    playedEl.style.width = pct + '%';
    thumbEl.style.left = pct + '%';
    timeLabel.textContent = fmtDur(cur) + ' / ' + fmtDur(dur);
  }
  function updateBuffered() {
    try {
      if (video.buffered.length) {
        var dur = durationOf() || 1;
        bufferedEl.style.width = Math.min(100, video.buffered.end(video.buffered.length - 1) / dur * 100) + '%';
      }
    } catch (e) {}
  }
  function togglePlay() {
    if (!hasVideo) return;
    if (video.paused) video.play().catch(function () {}); else video.pause();
  }
  $('#btnPlay').onclick = togglePlay;
  $('#bigPlay').onclick = togglePlay;
  $('#playerMask').onclick = togglePlay;
  video.addEventListener('click', togglePlay);

  // 高能进度条（弹幕密度）
  var heatCanvas = $('#heatBar'), heatCtx = heatCanvas.getContext('2d');
  function drawHeat() {
    var dur = durationOf() || 0;
    var w = progress.clientWidth, h = 14;
    var hdpr = Math.min(window.devicePixelRatio || 1, 2);
    heatCanvas.width = Math.max(1, Math.round(w * hdpr));
    heatCanvas.height = Math.max(1, Math.round(h * hdpr));
    heatCanvas.style.width = w + 'px';
    heatCanvas.style.height = h + 'px';
    heatCtx.setTransform(hdpr, 0, 0, hdpr, 0, 0);
    heatCtx.clearRect(0, 0, w, h);
    if (!DM.length || dur <= 0 || w <= 0) return;
    var buckets = Math.min(240, Math.max(40, Math.round(w / 6)));
    var arr = new Array(buckets).fill(0);
    for (var i = 0; i < DM.length; i++) {
      var b = Math.floor(DM[i].t / dur * buckets);
      if (b >= 0 && b < buckets) arr[b]++;
    }
    var max = 1;
    for (var k = 0; k < buckets; k++) if (arr[k] > max) max = arr[k];
    var bw = w / buckets;
    for (var j = 0; j < buckets; j++) {
      if (!arr[j]) continue;
      var hh = Math.max(2, Math.pow(arr[j] / max, 0.6) * h);
      heatCtx.fillStyle = 'rgba(0,174,236,' + (0.28 + 0.62 * (arr[j] / max)).toFixed(2) + ')';
      heatCtx.fillRect(j * bw, h - hh, Math.max(1, bw - 0.5), hh);
    }
  }

  // 进度条 hover 时间气泡
  progress.addEventListener('mousemove', function (e) {
    if (dragging) return;
    var r = progress.getBoundingClientRect();
    var ratio = Math.min(1, Math.max(0, (e.clientX - r.left) / r.width));
    var dur = durationOf();
    seekTip.textContent = fmtDur(ratio * dur);
    seekTip.style.left = (ratio * 100) + '%';
    seekTip.classList.add('show');
  });
  progress.addEventListener('mouseleave', function () { seekTip.classList.remove('show'); });

  // 提示气泡
  var toastTimer = null;
  function toast(msg) {
    var el = $('#playerToast');
    if (!el) return;
    el.textContent = msg;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 1600);
  }

  // 进度记忆
  var POS_KEY = 'bv_pos_' + BVID;
  var pendingResume = 0, resumeChecked = false;
  function checkResume() {
    if (resumeChecked || !hasVideo) return;
    resumeChecked = true;
    var saved = parseFloat(lsGet(POS_KEY) || '0');
    var dur = durationOf();
    if (saved > 3 && (!dur || saved < dur - 3)) {
      pendingResume = saved;
      $('#resumeText').textContent = '上次看到 ' + fmtDur(saved) + '，要不要接着看？';
      $('#resumeTip').hidden = false;
    }
  }
  $('#resumeGo').onclick = function () {
    if (pendingResume > 0 && hasVideo) { video.currentTime = pendingResume; video.play().catch(function () {}); }
    $('#resumeTip').hidden = true;
  };
  $('#resumeReset').onclick = function () {
    pendingResume = 0; lsSet(POS_KEY, '0'); $('#resumeTip').hidden = true;
    if (hasVideo) { video.currentTime = 0; video.play().catch(function () {}); }
  };

  video.addEventListener('play', function () { player.classList.remove('paused'); setPlayIcon(); });
  video.addEventListener('pause', function () { player.classList.add('paused'); setPlayIcon(); drawDm(video.currentTime || 0); });
  video.addEventListener('timeupdate', function () {
    if (!dragging) updateProgressUI();
    if (hasVideo && video.currentTime > 3 && !video.ended) {
      var now = Date.now();
      if (!video._lastPosSave || now - video._lastPosSave > 2500) {
        video._lastPosSave = now;
        lsSet(POS_KEY, String(Math.floor(video.currentTime)));
      }
    }
  });
  video.addEventListener('durationchange', function () { updateProgressUI(); drawHeat(); });
  video.addEventListener('loadedmetadata', function () { updateProgressUI(); resizeCanvas(); checkResume(); });
  video.addEventListener('progress', updateBuffered);
  video.addEventListener('seeked', function () { resetDm(video.currentTime || 0); drawDm(video.currentTime || 0); updateProgressUI(); });
  video.addEventListener('ended', function () { player.classList.add('paused'); setPlayIcon(); });

  function seekByClientX(clientX) {
    var r = progress.getBoundingClientRect();
    var ratio = Math.min(1, Math.max(0, (clientX - r.left) / r.width));
    var dur = durationOf();
    if (dur > 0 && hasVideo) video.currentTime = ratio * dur;
    playedEl.style.width = (ratio * 100) + '%';
    thumbEl.style.left = (ratio * 100) + '%';
    timeLabel.textContent = fmtDur(ratio * dur) + ' / ' + fmtDur(dur);
  }
  progress.addEventListener('pointerdown', function (e) {
    if (!hasVideo) return;
    dragging = true;
    progress.setPointerCapture(e.pointerId);
    seekByClientX(e.clientX);
  });
  progress.addEventListener('pointermove', function (e) { if (dragging) seekByClientX(e.clientX); });
  progress.addEventListener('pointerup', function (e) { dragging = false; try { progress.releasePointerCapture(e.pointerId); } catch (err) {} });
  progress.addEventListener('pointercancel', function () { dragging = false; });

  // 弹幕开关 & 设置
  function setDmOn(on, quiet) {
    dmOn = !!on;
    lsSet('bv_dm_on', dmOn ? '1' : '0');
    var btn = $('#btnDm');
    if (btn) {
      btn.classList.toggle('off', !dmOn);
      btn.setAttribute('aria-pressed', dmOn ? 'true' : 'false');
      btn.title = '弹幕开关：' + (dmOn ? '开' : '关') + '（D）';
    }
    var sw = $('#dmSwitch');
    if (sw) sw.checked = dmOn;
    var bar = $('#dmFakeInput');
    if (bar) bar.classList.toggle('dm-off', !dmOn);
    refreshDmNote();
    if (!dmOn) { ctx.clearRect(0, 0, W, H); } else { resetDm(video.currentTime || 0); drawDm(video.currentTime || 0); }
    if (!quiet) toast(dmOn ? '弹幕已开启' : '弹幕已关闭');
  }
  $('#btnDm').onclick = function () { setDmOn(!dmOn); };
  var dmSwitchEl = $('#dmSwitch');
  if (dmSwitchEl) dmSwitchEl.onchange = function () { setDmOn(this.checked); };
  setDmOn(dmOn, true);
  $('#btnDmSet').onclick = function (e) {
    e.stopPropagation();
    $('#dmSettings').classList.toggle('show');
  };
  document.addEventListener('click', function (e) {
    var p = $('#dmSettings');
    if (p.classList.contains('show') && !p.contains(e.target) && e.target.id !== 'btnDmSet') p.classList.remove('show');
  });

  function applyDmCfgToUI() {
    $('#setOpacity').value = Math.round(dmCfg.opacity * 100);
    $('#valOpacity').textContent = Math.round(dmCfg.opacity * 100) + '%';
    $('#setScale').value = Math.round(dmCfg.scale * 100);
    $('#valScale').textContent = Math.round(dmCfg.scale * 100) + '%';
    $('#setSpeed').value = Math.round(dmCfg.speed * 100);
    $('#valSpeed').textContent = dmCfg.speed.toFixed(1) + 'x';
    $('#ckScroll').checked = !!dmCfg.scroll;
    $('#ckTop').checked = !!dmCfg.top;
    $('#ckBottom').checked = !!dmCfg.bottom;
    $('#ckColor').checked = !!dmCfg.colorful;
    $('#setBlock').value = dmCfg.block.join(' ');
  }
  function dmCfgChanged() {
    saveDmCfg();
    resetDm(video.currentTime || 0);
    drawDm(video.currentTime || 0);
  }
  $('#setOpacity').oninput = function () { dmCfg.opacity = this.value / 100; $('#valOpacity').textContent = this.value + '%'; saveDmCfg(); drawDm(video.currentTime || 0); };
  $('#setScale').oninput = function () { dmCfg.scale = this.value / 100; $('#valScale').textContent = this.value + '%'; dmCfgChanged(); };
  $('#setSpeed').oninput = function () { dmCfg.speed = this.value / 100; $('#valSpeed').textContent = dmCfg.speed.toFixed(1) + 'x'; dmCfgChanged(); };
  $('#ckScroll').onchange = function () { dmCfg.scroll = this.checked; dmCfgChanged(); };
  $('#ckTop').onchange = function () { dmCfg.top = this.checked; dmCfgChanged(); };
  $('#ckBottom').onchange = function () { dmCfg.bottom = this.checked; dmCfgChanged(); };
  $('#ckColor').onchange = function () { dmCfg.colorful = this.checked; dmCfgChanged(); };
  $('#setBlock').oninput = function () {
    dmCfg.block = this.value.split(/[\s,，、;；]+/).map(function (s) { return s.trim().toLowerCase(); }).filter(Boolean);
    saveDmCfg();
    resetDm(video.currentTime || 0);
    drawDm(video.currentTime || 0);
  };

  // 音量 & 静音
  function toggleMute() {
    video.muted = !video.muted;
    $('#btnVol').style.opacity = video.muted ? .55 : 1;
    toast(video.muted ? '已静音' : '取消静音');
  }
  function setVolume(v) {
    v = Math.max(0, Math.min(1, v));
    video.muted = v <= 0;
    if (v > 0) video.volume = v;
    $('#btnVol').style.opacity = video.muted ? .55 : 1;
    toast('音量 ' + Math.round(v * 100) + '%');
  }
  $('#btnVol').onclick = toggleMute;

  // 倍速
  var RATES = [1, 1.25, 1.5, 2, 0.75], rateIdx = 0;
  $('#btnRate').onclick = function () {
    rateIdx = (rateIdx + 1) % RATES.length;
    video.playbackRate = RATES[rateIdx];
    this.textContent = RATES[rateIdx].toFixed(2).replace(/0$/, '').replace(/\.$/, '.0') + 'x';
  };

  // 截图（视频帧 + 弹幕层）
  $('#btnShot').onclick = function () {
    if (!hasVideo) { toast('没有视频文件，无法截图'); return; }
    try {
      var w = video.videoWidth || 1280, h = video.videoHeight || 720;
      var c = document.createElement('canvas'); c.width = w; c.height = h;
      var cx = c.getContext('2d');
      cx.drawImage(video, 0, 0, w, h);
      try { cx.drawImage(canvas, 0, 0, canvas.width, canvas.height, 0, 0, w, h); } catch (e) {}
      c.toBlob(function (blob) {
        if (!blob) { toast('截图失败'); return; }
        var a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = BVID + '_' + fmtDur(video.currentTime || 0).replace(/:/g, '-') + '.png';
        document.body.appendChild(a); a.click(); a.remove();
        setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
        toast('已保存截图');
      }, 'image/png');
    } catch (err) {
      toast('截图失败：本地 file:// 打开时浏览器禁止读取视频帧，请用 http(s) 或本地服务访问');
    }
  };

  // 画中画
  $('#btnPip').onclick = function () {
    if (!hasVideo) return;
    if (document.pictureInPictureElement) { document.exitPictureInPicture().catch(function () {}); return; }
    if (video.requestPictureInPicture) video.requestPictureInPicture().catch(function () { toast('当前浏览器不支持画中画'); });
    else toast('当前浏览器不支持画中画');
  };

  // 宽屏
  $('#btnWide').onclick = function () {
    var on = document.body.classList.toggle('theater');
    this.classList.toggle('active', on);
    setTimeout(resizeCanvas, 80);
  };

  // 循环播放
  $('#btnLoop').onclick = function () {
    video.loop = !video.loop;
    this.classList.toggle('active', video.loop);
    toast(video.loop ? '循环播放已开启' : '循环播放已关闭');
  };

  // 全屏
  $('#btnFs').onclick = function () {
    if (document.fullscreenElement) document.exitFullscreen(); else if (player.requestFullscreen) player.requestFullscreen();
  };
  document.addEventListener('fullscreenchange', function () { setTimeout(resizeCanvas, 60); });

  // 键盘快捷键
  document.addEventListener('keydown', function (e) {
    var tag = (document.activeElement || {}).tagName || '';
    if (/INPUT|TEXTAREA|SELECT/.test(tag)) return;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.code === 'Escape') {
      var um = $('#userModal'); if (um && !um.hidden) { um.hidden = true; return; }
    }
    if (document.querySelector('.user-modal:not([hidden])')) return; // 名片弹窗打开时不触发播放快捷键
    if (e.code === 'Space') { e.preventDefault(); togglePlay(); }
    else if (e.code === 'ArrowLeft') { if (hasVideo) { video.currentTime = Math.max(0, (video.currentTime || 0) - 5); toast('快退 5 秒'); } }
    else if (e.code === 'ArrowRight') { if (hasVideo) { video.currentTime = Math.min(durationOf(), (video.currentTime || 0) + 5); toast('快进 5 秒'); } }
    else if (e.code === 'ArrowUp') { e.preventDefault(); setVolume((video.muted ? 0 : video.volume) + 0.1); }
    else if (e.code === 'ArrowDown') { e.preventDefault(); setVolume((video.muted ? 0 : video.volume) - 0.1); }
    else if (e.code === 'KeyM') { toggleMute(); }
    else if (e.code === 'KeyD') { $('#btnDm').click(); }
    else if (e.code === 'KeyF') { $('#btnFs').click(); }
  });

  if (window.ResizeObserver) new ResizeObserver(function () { resizeCanvas(); }).observe(player);
  window.addEventListener('resize', resizeCanvas);

  function frame() {
    requestAnimationFrame(frame);
    if (!hasVideo) return;
    var t = video.currentTime || 0;
    if (t < lastT - 0.05 || t > lastT + 0.75) resetDm(t);
    if (!video.paused && dmOn) {
      while (dmIdx < DM.length && DM[dmIdx].t <= t) { trySpawn(DM[dmIdx]); dmIdx++; }
    }
    if (dmOn) drawDm(t);
    lastT = t;
  }

  // ---------------- 弹幕列表（右栏） ----------------
  var dmShown = 0, dmTableEl = $('#dmRows'), dmRowsWrap = $('#dmRows'), dmStep = 1000;
  var dmQuery = '', dmView = D.danmaku || [];
  var dmMatchOnly = false, dmBaseStat = '';
  function rebuildDmView() {
    var list = D.danmaku || [];
    if (!dmQuery) { dmView = list; return; }
    var q = dmQuery.toLowerCase();
    dmView = list.filter(function (d) {
      return String(d[5] || '').toLowerCase().indexOf(q) >= 0 || String(d[7] || '').toLowerCase().indexOf(q) >= 0;
    });
  }
  function renderDmRows(reset) {
    if (reset) { dmShown = 0; dmRowsWrap.innerHTML = ''; }
    var list = dmView;
    if (!list.length) {
      dmRowsWrap.innerHTML = '<div class="dm-row" style="cursor:default"><span></span><span>' + (dmQuery ? '没有匹配的弹幕' : '暂无弹幕') + '</span><span></span></div>';
      return;
    }
    var end = Math.min(list.length, dmShown + dmStep);
    var html = '';
    for (var i = dmShown; i < end; i++) {
      var d = list[i];
      html += '<div class="dm-row' + (d[8] ? ' gone' : '') + '" data-t="' + d[0] + '" title="' + esc(d[5]) + (d[7] ? '\n发送者哈希：' + esc(d[7]) : '') + '">' +
        '<span class="t">' + fmtDur(d[0] / 1000) + '</span>' +
        '<span class="c">' + hlText(d[5], dmQuery) + '</span>' +
        '<span class="d">' + (d[4] ? fmtMonthDayTime(d[4]) : '-') + '</span></div>';
    }
    dmRowsWrap.insertAdjacentHTML('beforeend', html);
    dmShown = end;
    var old = $('#dmMoreRow');
    if (old) old.remove();
    if (dmShown < list.length) {
      dmRowsWrap.insertAdjacentHTML('beforeend', '<div class="dm-row" id="dmMoreRow" style="justify-content:center;cursor:pointer;color:#00aeec"><span style="grid-column:1/4;text-align:center">点击加载更早的弹幕…（还有 ' + (list.length - dmShown) + ' 条）</span></div>');
    }
  }
  dmTableEl.addEventListener('click', function (e) {
    if (e.target.closest('#dmMoreRow')) { renderDmRows(false); return; }
    var row = e.target.closest('.dm-row');
    if (!row || !row.dataset.t) return;
    var t = Number(row.dataset.t) / 1000;
    if (hasVideo) {
      video.currentTime = t;
      video.play().catch(function () {});
    }
  });
  (function initDmSearch() {
    var inp = $('#dmSearch');
    if (!inp) return;
    var timer = null;
    var list = D.danmaku || [], sc = 0, tp = 0, bt = 0;
    list.forEach(function (d) {
      var m = Number(d[1]) || 1;
      if (m === 5) tp++; else if (m === 4) bt++; else sc++;
    });
    dmBaseStat = '滚 ' + sc + ' · 顶 ' + tp + ' · 底 ' + bt;
    $('#dmStat').textContent = dmBaseStat;
    function refreshMatches() {
      dmQuery = inp.value.trim();
      var extra = $('#dmSearchExtra');
      if (extra) extra.hidden = !dmQuery;
      if (!dmQuery) {
        dmMatchOnly = false;
        var ck = $('#dmOnlyMatch');
        if (ck) ck.checked = false;
      }
      rebuildDmView();
      renderDmRows(true);
      updateDmStat();
      resetDm(video.currentTime || 0);
      drawDm(video.currentTime || 0);
    }
    inp.addEventListener('input', function () {
      clearTimeout(timer);
      timer = setTimeout(refreshMatches, 200);
    });
    var onlyEl = $('#dmOnlyMatch');
    if (onlyEl) onlyEl.onchange = function () {
      dmMatchOnly = this.checked;
      resetDm(video.currentTime || 0);
      drawDm(video.currentTime || 0);
      toast(dmMatchOnly ? '播放器只显示匹配的弹幕' : '已恢复显示全部弹幕');
    };
  })();
  function updateDmStat() {
    var el = $('#dmStat');
    if (el) el.textContent = dmQuery ? ('匹配 ' + dmView.length + ' 条') : dmBaseStat;
  }

  // ---------------- 评论区 ----------------
  var state = { sort: 'hot', shown: 20, expanded: {}, filter: '', onlyUp: false, timeRange: 0 };
  var PAGE = 20;
  var commentList = $('#commentList'), loadMoreBtn = $('#loadMore'), listEnd = $('#listEnd');

  // 用户索引（本视频内的发言统计）
  var USER_INDEX = {};
  (function buildUserIndex() {
    function add(u, like) {
      var mid = String(u.mid || ''); if (!mid) return;
      var e = USER_INDEX[mid] || (USER_INDEX[mid] = { mid: mid, name: u.name, avatar: u.avatar, level: u.level, vip: u.vip, loc: '', count: 0, likes: 0, first: 0 });
      e.count++;
      e.likes += Number(like || 0);
      if (u.ctime && (!e.first || u.ctime < e.first)) e.first = u.ctime;
      if (u.loc) e.loc = u.loc;
      if (u.avatar) e.avatar = u.avatar;
      if (u.name) e.name = u.name;
    }
    (D.comments || []).forEach(function (c) {
      add(c, c.like);
      (c.replies || []).forEach(function (r) { add(r, r.like); });
    });
  })();

  var commentById = {};
  (D.comments || []).forEach(function (c) { commentById[c.rpid] = c; });

  function currentList() {
    var list = (D.comments || []).slice();
    if (state.sort === 'new') list.sort(function (a, b) { return (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || b.ctime - a.ctime; });
    else if (state.sort === 'like') list.sort(function (a, b) { return (b.pinned ? 1 : 0) - (a.pinned ? 1 : 0) || (b.like || 0) - (a.like || 0); });
    if (state.onlyUp) {
      list = list.filter(function (c) {
        return String(c.mid) === ownerMid || (c.replies || []).some(function (r) { return String(r.mid) === ownerMid; });
      });
    }
    if (state.timeRange) {
      var cut = (Number(meta.archived_ms) || Date.now()) / 1000 - state.timeRange * 86400;
      list = list.filter(function (c) { return (c.ctime || 0) >= cut; });
    }
    var f = state.filter.toLowerCase();
    if (f) {
      list = list.filter(function (c) {
        if (String(c.msg || '').toLowerCase().indexOf(f) >= 0) return true;
        if (String(c.name || '').toLowerCase().indexOf(f) >= 0) return true;
        return (c.replies || []).some(function (r) {
          return String(r.msg || '').toLowerCase().indexOf(f) >= 0 || String(r.name || '').toLowerCase().indexOf(f) >= 0;
        });
      });
    }
    return list;
  }

  function badgeHtml(o) {
    var h = '';
    if (String(o.mid) === ownerMid) h += '<span class="badge badge-up">UP</span>';
    if (o.level) h += '<span class="badge badge-lv">LV' + o.level + '</span>';
    if (o.vip) h += '<span class="badge badge-vip">大会员</span>';
    return h;
  }

  function replyHtml(r, namesByRpid, kw) {
    var to = '';
    if (r.parent && r.parent !== '0' && namesByRpid && namesByRpid[r.parent]) {
      to = '<span class="r-to">回复 <span class="at-name">@' + esc(namesByRpid[r.parent]) + '</span> :</span>';
    }
    return '<div class="c-reply">' +
      '<div class="c-reply-head"><span class="r-name" data-uid="' + esc(r.mid) + '" data-avatar="' + esc(r.avatar) + '">' + esc(r.name) + '</span>' + badgeHtml(r) +
      '<span class="r-colon">:</span>' + (to ? ' ' + to : '') +
      '<span class="r-text">' + renderMessage(r.msg, kw) + '</span></div>' +
      '<div class="c-reply-meta">' +
      '<span>' + fmtAgo(r.ctime) + '</span>' +
      (r.loc ? '<span>IP属地：' + esc(r.loc) + '</span>' : '') +
      '<span class="m" data-like="' + esc(r.rpid) + '">' + ICONS.likeSmall + ' ' + fmtNum(r.like || 0) + '</span>' +
      '</div></div>';
  }

  function commentHtml(c, kw) {
    var replies = c.replies || [];
    var total = Math.max(c.rcount || 0, replies.length);
    var exp = state.expanded[c.rpid] || 3;
    var visible = replies.slice(0, exp);
    var namesByRpid = null;
    if (replies.length) {
      namesByRpid = {};
      for (var k = 0; k < replies.length; k++) namesByRpid[replies[k].rpid] = replies[k].name;
      namesByRpid[c.rpid] = c.name; // 楼中楼直接回复主评论时显示「回复 @主评论作者」
    }
    var h = '<div class="c-item" data-rpid="' + esc(c.rpid) + '">' +
      '<img class="c-avatar" src="' + esc(c.avatar) + '" alt="" loading="lazy" data-uid="' + esc(c.mid) + '" data-avatar="' + esc(c.avatar) + '" title="查看 ' + esc(c.name) + ' 在本视频的发言">' +
      '<div class="c-main">' +
      '<div class="c-user"><span class="uname" data-uid="' + esc(c.mid) + '" data-avatar="' + esc(c.avatar) + '">' + esc(c.name) + '</span>' + badgeHtml(c) + (c.pinned ? '<span class="pinned-tag">置顶</span>' : '') + (c.gone ? '<span class="gone-tag">已不可见</span>' : '') + '</div>' +
      '<div class="c-content">' + renderMessage(c.msg, kw) + '</div>' +
      '<div class="c-meta">' +
      '<span class="m">' + fmtAgo(c.ctime) + '</span>' +
      (c.loc ? '<span class="m loc">IP属地：' + esc(c.loc) + '</span>' : '') +
      '<span class="m' + (c.upLiked ? ' liked' : '') + '" data-like="' + esc(c.rpid) + '">' + ICONS.likeSmall + ' ' + fmtNum(c.like || 0) + '</span>' +
      '<span class="m" title="点踩（离线存档不可操作）">' + ICONS.dislike + '</span>' +
      '<span class="m" title="回复（离线存档不可操作）">' + ICONS.reply + ' 回复</span>' +
      '<span class="m" title="分享（离线存档不可操作）">' + ICONS.share + '</span>' +
      '</div>';
    if (replies.length) {
      h += '<div class="c-replies">';
      for (var i = 0; i < visible.length; i++) h += replyHtml(visible[i], namesByRpid, kw);
      if (exp < replies.length) {
        var label = exp <= 3 ? ('共 ' + total + ' 条回复，点击查看') : ('展开更多回复（还有 ' + (replies.length - exp) + ' 条）');
        h += '<button class="more-replies" data-expand="' + esc(c.rpid) + '">' + label + '<svg class="icon arrow" viewBox="0 0 24 24"><path d="M7 10l5 5 5-5z"/></svg></button>';
      } else if (replies.length < (c.rcount || 0)) {
        h += '<div class="archived-note">离线存档共抓到 ' + replies.length + ' 条回复（原显示 ' + (c.rcount || 0) + ' 条）</div>';
      }
      h += '</div>';
    }
    h += '</div></div>';
    return h;
  }

  function renderComments() {
    var list = currentList();
    var shown = Math.min(list.length, state.shown);
    var kw = state.filter;
    if (!list.length) {
      var tip;
      if (state.filter) tip = '没有找到包含「' + esc(state.filter) + '」的评论';
      else if (state.onlyUp) tip = '这个视频里没有 UP 主相关的评论';
      else if (state.timeRange) tip = '所选时间范围内没有评论';
      else tip = '暂无评论';
      commentList.innerHTML = '<div class="empty-tip">' + tip + '</div>';
    } else {
      var h = '';
      for (var i = 0; i < shown; i++) h += commentHtml(list[i], kw);
      commentList.innerHTML = h;
    }
    if (state.shown < list.length) { loadMoreBtn.hidden = false; listEnd.hidden = true; loadMoreBtn.textContent = '加载更多（还有 ' + (list.length - state.shown) + ' 条主评论）'; }
    else { loadMoreBtn.hidden = true; listEnd.hidden = list.length === 0; }
  }

  function closeUserCard() {
    var um = $('#userModal');
    if (um) um.hidden = true;
  }
  function openUserCard(uid, avatar) {
    if (!uid) return;
    var modal = $('#userModal');
    if (!modal) {
      modal = document.createElement('div');
      modal.id = 'userModal';
      modal.className = 'user-modal';
      modal.hidden = true;
      document.body.appendChild(modal);
      modal.addEventListener('click', function (e) { if (e.target === modal) closeUserCard(); });
    }
    var u = USER_INDEX[uid];
    var html;
    if (!u) {
      html = '<div class="um-card"><div class="um-empty">没有找到该用户的发言记录</div></div><button class="um-close">关闭</button>';
    } else {
      html = '<div class="um-card">' +
        '<div class="um-head"><img class="um-avatar" src="' + esc(u.avatar || avatar || '') + '" alt=""><div><div class="um-name">' + esc(u.name) + badgeHtml(u) + '</div><div class="um-uid">UID：' + esc(u.mid) + '</div></div></div>' +
        '<div class="um-row">在本视频发言 <b>' + u.count + '</b> 条（含楼中楼） · 累计获赞 <b>' + fmtNum(u.likes) + '</b></div>' +
        (u.loc ? '<div class="um-row">IP属地：' + esc(u.loc) + '</div>' : '') +
        (u.first ? '<div class="um-row">最早发言：' + fmtDateTime(u.first) + '</div>' : '') +
        (String(u.mid) === ownerMid ? '<div class="um-row um-up">这是本视频的 UP 主</div>' : '') +
        '</div><button class="um-close">关闭</button>';
    }
    modal.innerHTML = html;
    modal.hidden = false;
    var btn = modal.querySelector('.um-close');
    if (btn) btn.onclick = closeUserCard;
  }

  commentList.addEventListener('click', function (e) {
    var ex = e.target.closest('[data-expand]');
    if (ex) {
      var rpid = ex.dataset.expand;
      var c = commentById[rpid];
      var len = c && c.replies ? c.replies.length : 0;
      var cur = state.expanded[rpid] || 3;
      state.expanded[rpid] = cur <= 3 ? Math.min(len, 20) : len;
      renderComments();
      return;
    }
    var uidEl = e.target.closest('[data-uid]');
    if (uidEl && !e.target.closest('[data-like]')) {
      openUserCard(uidEl.dataset.uid, uidEl.dataset.avatar || '');
      return;
    }
    var lk = e.target.closest('[data-like]');
    if (lk) {
      lk.classList.toggle('liked'); // 仅做本地视觉反馈，不伪造数字
      return;
    }
  });

  loadMoreBtn.onclick = function () { state.shown += PAGE; renderComments(); };
  $('#sortTabs').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-sort]');
    if (!b || b.dataset.sort === state.sort) return;
    state.sort = b.dataset.sort;
    state.shown = PAGE;
    Array.prototype.forEach.call(this.querySelectorAll('button'), function (x) { x.classList.toggle('active', x === b); });
    renderComments();
  });
  var onlyUpEl = $('#onlyUp');
  if (onlyUpEl) onlyUpEl.onchange = function () { state.onlyUp = this.checked; state.shown = PAGE; renderComments(); };
  var timeEl = $('#cTime');
  if (timeEl) timeEl.onchange = function () { state.timeRange = Number(this.value) || 0; state.shown = PAGE; renderComments(); };
  var searchTimer = null;
  function doSearch() {
    state.filter = ($('#cSearch').value || '').trim();
    state.shown = PAGE;
    renderComments();
  }
  $('#cSearchBtn').onclick = doSearch;
  $('#cSearch').addEventListener('keydown', function (e) { if (e.key === 'Enter') doSearch(); });
  $('#cSearch').addEventListener('input', function () { clearTimeout(searchTimer); searchTimer = setTimeout(doSearch, 350); });

  // 评论数
  (function () {
    var total = (D.counts && D.counts.comments_all) ? D.counts.comments_all : (D.comments || []).length;
    $('#commentCount').textContent = fmtNum(stat.reply || total);
  })();

  // ---------------- 右栏：更多存档 / 关于 / 导出 ----------------
  (function renderMore() {
    var more = meta.more || [];
    if (!more.length) return;
    $('#sideMoreCard').hidden = false;
    $('#sideMoreList').innerHTML = more.slice(0, 6).map(function (v) {
      return '<a class="side-video" href="../' + encodeURIComponent(v.bvid) + '/index.html">' +
        '<img src="' + esc(v.cover) + '" alt="" loading="lazy">' +
        '<div><div class="sv-title">' + esc(v.title) + '</div><div class="sv-meta">' + esc(v.owner || '') + ' · ' + fmtNum(v.view) + ' 播放</div></div></a>';
    }).join('');
  })();

  (function renderArchiveInfo() {
    var lines = [];
    lines.push('采集时间：' + esc(meta.archived_at || '-'));
    if (D.counts) {
      lines.push('一级评论：' + fmtNum(D.counts.comments_top) + ' 条 · 含楼中楼共 ' + fmtNum(D.counts.comments_all) + ' 条');
      lines.push('弹幕：' + fmtNum(D.counts.danmaku) + ' 条');
    }
    lines.push('弹幕发送者：B 站只提供 UID 哈希，不含昵称');
    lines.push('快照记录：' + ((D.runs && D.runs.length) || 1) + ' 次');
    if (D.runs && D.runs.length) {
      var runLines = [];
      D.runs.slice(0, 5).forEach(function (r) {
        var t = String(r.finished_at || '').replace('T', ' ').slice(5, 16);
        var bits = [];
        if (r.new_comments) bits.push('新增评论 ' + r.new_comments);
        if (r.gone_comments) bits.push('消失 ' + r.gone_comments);
        if (r.new_danmaku) bits.push('新增弹幕 ' + r.new_danmaku);
        if (r.gone_danmaku) bits.push('消失弹幕 ' + r.gone_danmaku);
        runLines.push('<span class="ai-run">' + esc(t) + ' · ' + ((r.note || '') === 'partial' ? '部分' : '全量') + (bits.length ? ' · ' + bits.join('，') : '') + '</span>');
      });
      lines.push('<div class="ai-runs">' + runLines.join('') + '</div>');
    }
    if (meta.bvid) lines.push('BV 号：' + esc(meta.bvid) + ' · AV ' + esc(meta.aid || '-'));
    lines.push('<a href="../../index.html">← 返回 BiliVault 存档库</a>');
    $('#archiveInfo').innerHTML = lines.join('<br>');
    $('#footerInfo').textContent = (meta.bvid ? meta.bvid + ' · ' : '') + '离线存档于 ' + (meta.archived_at || '');
  })();

  function downloadFile(name, text, type) {
    var blob = new Blob([text], { type: type || 'application/octet-stream' });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 3000);
  }
  function csvCell(s) {
    s = String(s == null ? '' : s);
    return /[",\n\r]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s;
  }
  var expC = $('#expComments');
  if (expC) expC.onclick = function () {
    downloadFile(BVID + '_comments.json', JSON.stringify(D.comments || [], null, 1), 'application/json');
    toast('已导出评论 JSON');
  };
  var expD = $('#expDanmaku');
  if (expD) expD.onclick = function () {
    var rows = ['progress_ms,time,mode,color,ctime,content,dmid,mid_hash,gone'];
    (D.danmaku || []).forEach(function (d) {
      rows.push([d[0], (Number(d[0]) / 1000).toFixed(2), d[1], cssColor(d[2]), d[4], csvCell(d[5]), d[6], d[7], d[8] ? '1' : '0'].join(','));
    });
    downloadFile(BVID + '_danmaku.csv', '\ufeff' + rows.join('\r\n'), 'text/csv');
    toast('已导出弹幕 CSV');
  };

  // ---------------- 回到顶部 ----------------
  var backTop = $('#backTop');
  if (backTop) {
    window.addEventListener('scroll', function () {
      backTop.hidden = (window.scrollY || document.documentElement.scrollTop || 0) < 700;
    }, { passive: true });
    backTop.onclick = function () { window.scrollTo({ top: 0, behavior: 'smooth' }); };
  }

  // ---------------- boot ----------------
  applyDmCfgToUI();
  renderDmRows(true);
  renderComments();
  window.addEventListener('load', function () {
    resizeCanvas();
    updateProgressUI();
    drawHeat();
    checkResume();
  });
  setTimeout(function () { resizeCanvas(); updateProgressUI(); drawHeat(); }, 100);
  requestAnimationFrame(frame);
})();