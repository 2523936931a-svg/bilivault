/* BiliVault 离线视频页 — 原生 JS，无外部依赖 */
(function () {
  'use strict';
  var D = window.__BILI_DATA__;
  if (!D) { document.body.innerHTML = '<p style="padding:40px;text-align:center">缺少 data.js</p>'; return; }
  var meta = D.meta || {};
  var owner = meta.owner || {};
  var ownerMid = String(owner.mid || '');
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

  // ---------------- emote / message ----------------
  var EMOTES = D.emotes || {};
  function renderMessage(msg) {
    var out = esc(msg);
    return out.replace(/\[([^\[\]]{1,16})\]/g, function (m) {
      var p = EMOTES[m];
      return p ? '<img class="emote" src="' + esc(p) + '" alt="' + esc(m.slice(1, -1)) + '" loading="lazy">' : m;
    });
  }

  // ---------------- header / meta / desc / tags ----------------
  document.title = (meta.title || '视频') + '_哔哩哔哩_bilibili';
  $('#headerSearch').value = meta.title || '';
  $('#titleText').textContent = meta.title || '';
  $('#headerSearch').placeholder = meta.title ? '' : '搜索';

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
      return '<button class="action' + (x.cls || '') + '" data-act="' + x.k + '">' + x.icon + '<span>' + fmtNum(x.n) + '</span></button>';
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
  }

  var W = 0, H = 0, DPR = 1;
  var dmOn = true, dmOpacity = 0.9, dmScale = 1, dmSpeed = 1;
  var DM = [];
  (D.danmaku || []).forEach(function (d) {
    if (!d[5]) return;
    var mode = Number(d[1]) || 1;
    if (mode === 7 || mode === 8 || mode === 9) return; // 高级/代码弹幕不渲染
    DM.push({ t: Number(d[0]) / 1000, mode: mode, color: d[2], size: Number(d[3]) || 25, ctime: d[4], text: d[5] });
  });
  DM.sort(function (a, b) { return a.t - b.t; });

  var active = [], dmIdx = 0, lastT = -1;
  var scrollLanes = [], topLanes = [], bottomLanes = [];
  var BASE_FONT = 25, GAP = 26, STATIC_DUR = 4.6, SCROLL_SEC = 7.5;
  var topPad = 34, lineH = 30, scrollCount = 10, staticCount = 4;

  function calcLayout() {
    var basePx = Math.max(12, BASE_FONT * (H / 1080) * 1.8 * dmScale);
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
    var lo = 0, hi = DM.length, start = 0;
    // 回放最近 10 秒内仍在屏幕上的弹幕
    var from = Math.max(0, t - 12);
    lo = 0; hi = DM.length;
    while (lo < hi) { var mid = (lo + hi) >> 1; if (DM[mid].t < from) lo = mid + 1; else hi = mid; }
    start = lo;
    var i = start;
    while (i < DM.length && DM[i].t <= t) { trySpawn(DM[i]); i++; }
    dmIdx = i;
    lastT = t;
  }

  function trySpawn(item) {
    if (item.t < 0) return;
    var basePx = Math.max(12, item.size * (H / 1080) * 1.8 * dmScale);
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
    var v = (W / SCROLL_SEC) * dmSpeed;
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
      ctx.globalAlpha = dmOpacity;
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
  }

  function updateDmNote() {
    var n = (D.danmaku || []).length;
    $('#dmBarCount').innerHTML = ICONS.danmaku + ' 已存档弹幕 ' + fmtNum(n) + ' 条';
    $('#dmSideCount').textContent = fmtNum(n);
    $('#dmNote').textContent = n ? ('已存档弹幕 ' + fmtNum(n) + ' 条' + (meta.status === 'notfound' ? ' · 视频已下架' : '')) : '';
  }
  updateDmNote();

  // --- 控制条 ---
  var progress = $('#progress'), playedEl = $('#progressPlayed'), bufferedEl = $('#progressBuffered'), thumbEl = $('#progressThumb');
  var playIcon = $('#playIcon'), timeLabel = $('#timeLabel');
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

  video.addEventListener('play', function () { player.classList.remove('paused'); setPlayIcon(); });
  video.addEventListener('pause', function () { player.classList.add('paused'); setPlayIcon(); drawDm(video.currentTime || 0); });
  video.addEventListener('timeupdate', function () { if (!dragging) updateProgressUI(); });
  video.addEventListener('durationchange', updateProgressUI);
  video.addEventListener('loadedmetadata', function () { updateProgressUI(); resizeCanvas(); });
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
  $('#btnDm').onclick = function () {
    dmOn = !dmOn;
    this.classList.toggle('off', !dmOn);
    if (!dmOn) { ctx.clearRect(0, 0, W, H); } else { resetDm(video.currentTime || 0); drawDm(video.currentTime || 0); }
  };
  $('#btnDmSet').onclick = function (e) {
    e.stopPropagation();
    $('#dmSettings').classList.toggle('show');
  };
  document.addEventListener('click', function (e) {
    var p = $('#dmSettings');
    if (p.classList.contains('show') && !p.contains(e.target) && e.target.id !== 'btnDmSet') p.classList.remove('show');
  });
  $('#setOpacity').oninput = function () { dmOpacity = this.value / 100; $('#valOpacity').textContent = this.value + '%'; drawDm(video.currentTime || 0); };
  $('#setScale').oninput = function () { dmScale = this.value / 100; $('#valScale').textContent = this.value + '%'; resetDm(video.currentTime || 0); drawDm(video.currentTime || 0); };
  $('#setSpeed').oninput = function () { dmSpeed = this.value / 100; $('#valSpeed').textContent = (this.value / 100).toFixed(1) + 'x'; resetDm(video.currentTime || 0); drawDm(video.currentTime || 0); };

  // 音量
  $('#btnVol').onclick = function () { video.muted = !video.muted; this.style.opacity = video.muted ? .55 : 1; };
  // 倍速
  var RATES = [1, 1.25, 1.5, 2, 0.75], rateIdx = 0;
  $('#btnRate').onclick = function () { rateIdx = (rateIdx + 1) % RATES.length; video.playbackRate = RATES[rateIdx]; this.textContent = RATES[rateIdx].toFixed(2).replace(/0$/, '').replace(/\.$/, '.0') + 'x'; };
  // 全屏
  $('#btnFs').onclick = function () {
    if (document.fullscreenElement) document.exitFullscreen(); else player.requestFullscreen && player.requestFullscreen();
  };
  document.addEventListener('fullscreenchange', function () { setTimeout(resizeCanvas, 60); });
  // 键盘：空格播放/暂停
  document.addEventListener('keydown', function (e) {
    if (e.code === 'Space' && !/INPUT|TEXTAREA/.test((document.activeElement || {}).tagName || '')) {
      e.preventDefault(); togglePlay();
    }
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
  var dmShown = 0, dmTableEl = $('#dmRows'), dmStep = 1000;
  function renderDmRows() {
    var list = D.danmaku || [];
    if (!list.length) { dmTableEl.innerHTML = '<div class="dm-row" style="cursor:default"><span></span><span>暂无弹幕</span><span></span></div>'; return; }
    var end = Math.min(list.length, dmShown + dmStep);
    var html = '';
    for (var i = dmShown; i < end; i++) {
      var d = list[i];
      html += '<div class="dm-row' + (d[8] ? ' gone' : '') + '" data-t="' + d[0] + '" title="' + esc(d[5]) + '">' +
        '<span class="t">' + fmtDur(d[0] / 1000) + '</span>' +
        '<span class="c">' + esc(d[5]) + '</span>' +
        '<span class="d">' + (d[4] ? fmtMonthDayTime(d[4]) : '-') + '</span></div>';
    }
    dmTableEl.insertAdjacentHTML('beforeend', html);
    dmShown = end;
    var old = $('#dmMoreRow');
    if (old) old.remove();
    if (dmShown < list.length) {
      dmTableEl.insertAdjacentHTML('beforeend', '<div class="dm-row" id="dmMoreRow" style="justify-content:center;cursor:pointer;color:#00aeec"><span style="grid-column:1/4;text-align:center">点击加载更早的弹幕…</span></div>');
    }
  }
  dmTableEl.addEventListener('click', function (e) {
    if (e.target.closest('#dmMoreRow')) { renderDmRows(); return; }
    var row = e.target.closest('.dm-row');
    if (!row || !row.dataset.t) return;
    var t = Number(row.dataset.t) / 1000;
    if (hasVideo) {
      video.currentTime = t;
      video.play().catch(function () {});
    }
  });

  // ---------------- 评论区 ----------------
  var state = { sort: 'hot', shown: 20, expanded: {}, filter: '' };
  var PAGE = 20;
  var commentList = $('#commentList'), loadMoreBtn = $('#loadMore'), listEnd = $('#listEnd');

  function currentList() {
    var list = (D.comments || []).slice();
    if (state.sort === 'new') list.sort(function (a, b) { return b.ctime - a.ctime; });
    if (state.filter) {
      var f = state.filter.toLowerCase();
      list = list.filter(function (c) {
        return (c.msg || '').toLowerCase().indexOf(f) >= 0 || (c.name || '').toLowerCase().indexOf(f) >= 0;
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

  function replyHtml(r) {
    return '<div class="c-reply">' +
      '<div class="c-reply-head"><span class="r-name">' + esc(r.name) + '</span>' + badgeHtml(r) +
      '<span class="r-colon">:</span><span class="r-text">' + renderMessage(r.msg) + '</span></div>' +
      '<div class="c-reply-meta">' +
      '<span>' + fmtAgo(r.ctime) + '</span>' +
      (r.loc ? '<span>IP属地：' + esc(r.loc) + '</span>' : '') +
      '<span class="m" data-like="' + esc(r.rpid) + '">' + ICONS.likeSmall + ' ' + fmtNum(r.like || 0) + '</span>' +
      '</div></div>';
  }

  function commentHtml(c) {
    var replies = c.replies || [];
    var showAll = !!state.expanded[c.rpid];
    var visible = showAll ? replies : replies.slice(0, 3);
    var total = Math.max(c.rcount || 0, replies.length);
    var h = '<div class="c-item" data-rpid="' + esc(c.rpid) + '">' +
      '<img class="c-avatar" src="' + esc(c.avatar) + '" alt="" loading="lazy">' +
      '<div class="c-main">' +
      '<div class="c-user"><span class="uname">' + esc(c.name) + '</span>' + badgeHtml(c) + (c.pinned ? '<span class="pinned-tag">置顶</span>' : '') + '</div>' +
      '<div class="c-content">' + renderMessage(c.msg) + '</div>' +
      '<div class="c-meta">' +
      '<span class="m">' + fmtAgo(c.ctime) + '</span>' +
      (c.loc ? '<span class="m loc">IP属地：' + esc(c.loc) + '</span>' : '') +
      '<span class="m' + (c.upLiked ? ' liked' : '') + '" data-like="' + esc(c.rpid) + '">' + ICONS.likeSmall + ' ' + fmtNum(c.like || 0) + '</span>' +
      '<span class="m" title="点踩">' + ICONS.dislike + '</span>' +
      '<span class="m">' + ICONS.reply + ' 回复</span>' +
      '<span class="m">' + ICONS.share + '</span>' +
      '</div>';
    if (replies.length) {
      h += '<div class="c-replies">';
      for (var i = 0; i < visible.length; i++) h += replyHtml(visible[i]);
      if (!showAll && total > visible.length) {
        h += '<button class="more-replies" data-expand="' + esc(c.rpid) + '">共 ' + total + ' 条回复，点击查看<svg class="icon arrow" viewBox="0 0 24 24"><path d="M7 10l5 5 5-5z"/></svg></button>';
      } else if (showAll && replies.length < (c.rcount || 0)) {
        h += '<div class="archived-note">离线存档共抓到 ' + replies.length + ' 条回复（原显示 ' + (c.rcount || 0) + ' 条）</div>';
      }
      h += '</div>';
    }
    h += '</div></div>';
    return h;
  }

  function renderComments(resetScroll) {
    var list = currentList();
    var shown = Math.min(list.length, state.shown);
    if (!list.length) {
      commentList.innerHTML = '<div class="empty-tip">' + (state.filter ? '没有找到包含「' + esc(state.filter) + '」的评论' : '暂无评论') + '</div>';
    } else {
      var h = '';
      for (var i = 0; i < shown; i++) h += commentHtml(list[i]);
      commentList.innerHTML = h;
    }
    if (state.shown < list.length) { loadMoreBtn.hidden = false; listEnd.hidden = true; }
    else { loadMoreBtn.hidden = true; listEnd.hidden = list.length === 0; }
  }

  commentList.addEventListener('click', function (e) {
    var ex = e.target.closest('[data-expand]');
    if (ex) { state.expanded[ex.dataset.expand] = true; renderComments(); return; }
    var lk = e.target.closest('[data-like]');
    if (lk) {
      lk.classList.toggle('liked');
      var m = (lk.textContent.match(/(\d+(?:\.\d+)?)(万)?/) || []);
      // 仅做本地视觉反馈：切换 ♥ 颜色即可，不伪造数字
      return;
    }
    var more = e.target.closest('.more-replies');
    if (more) return;
  });

  loadMoreBtn.onclick = function () { state.shown += PAGE; renderComments(); };
  $('#sortTabs').addEventListener('click', function (e) {
    var b = e.target.closest('button[data-sort]');
    if (!b || b.dataset.sort === state.sort) return;
    state.sort = b.dataset.sort;
    state.shown = PAGE;
    Array.prototype.forEach.call(this.querySelectorAll('button'), function (x) { x.classList.toggle('active', x === b); });
    renderComments(true);
  });
  var searchTimer = null;
  function doSearch() {
    state.filter = ($('#cSearch').value || '').trim();
    state.shown = PAGE;
    renderComments(true);
  }
  $('#cSearchBtn').onclick = doSearch;
  $('#cSearch').addEventListener('keydown', function (e) { if (e.key === 'Enter') doSearch(); });
  $('#cSearch').addEventListener('input', function () { clearTimeout(searchTimer); searchTimer = setTimeout(doSearch, 350); });

  // 评论数
  (function () {
    var total = (D.counts && D.counts.comments_all) ? D.counts.comments_all : (D.comments || []).length;
    $('#commentCount').textContent = fmtNum(stat.reply || total);
  })();

  // ---------------- 右栏：更多存档 / 关于 ----------------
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
    if (meta.bvid) lines.push('BV 号：' + esc(meta.bvid) + ' · AV ' + esc(meta.aid || '-'));
    lines.push('<a href="../../index.html">← 返回 BiliVault 存档库</a>');
    $('#archiveInfo').innerHTML = lines.join('<br>');
    $('#footerInfo').textContent = (meta.bvid ? meta.bvid + ' · ' : '') + '离线存档于 ' + (meta.archived_at || '');
  })();

  // ---------------- boot ----------------
  renderDmRows();
  renderComments();
  window.addEventListener('load', function () {
    resizeCanvas();
    updateProgressUI();
  });
  setTimeout(function () { resizeCanvas(); updateProgressUI(); }, 100);
  requestAnimationFrame(frame);
})();