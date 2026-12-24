/* BiliVault 主题切换（浅色 / 深色）— 偏好保存在 localStorage.bv_theme，支持 ?theme=dark|light 临时指定 */
(function () {
  'use strict';
  var KEY = 'bv_theme';
  var SUN = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="4"/><path d="M12 2v2.2M12 19.8V22M2 12h2.2M19.8 12H22M4.9 4.9l1.6 1.6M17.5 17.5l1.6 1.6M4.9 19.1l1.6-1.6M17.5 6.5l1.6-1.6"/></g></svg>';
  var MOON = '<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M20.8 14.3A8.7 8.7 0 0 1 9.7 3.2a8.7 8.7 0 1 0 11.1 11.1z"/></svg>';

  function isDark() { return document.documentElement.getAttribute('data-theme') === 'dark'; }

  function apply(theme) {
    if (theme === 'dark') document.documentElement.setAttribute('data-theme', 'dark');
    else document.documentElement.removeAttribute('data-theme');
  }

  function sync(btn) {
    if (!btn) return;
    var dark = isDark();
    btn.innerHTML = dark ? SUN : MOON;
    var tip = dark ? '切换为浅色模式' : '切换为深色模式';
    btn.title = tip;
    btn.setAttribute('aria-label', tip);
  }

  function init() {
    var btn = document.getElementById('themeBtn');
    if (!btn) return;
    sync(btn);
    btn.addEventListener('click', function () {
      var next = isDark() ? 'light' : 'dark';
      apply(next);
      try { localStorage.setItem(KEY, next); } catch (e) {}
      sync(btn);
    });
  }

  window.BV_THEME = { apply: apply, isDark: isDark };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();