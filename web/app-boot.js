/* PayTime web app, last part: the router for the gate, the kiosk, the admin console and the employee portal. */
(function () {
  'use strict';
  function foot(mount) {
    var f = document.createElement('footer');
    f.className = 'appfoot no-print';
    var a = document.createElement('a');
    a.href = '/';
    a.textContent = 'PayTime';
    f.appendChild(a);
    f.appendChild(document.createTextNode(' \u00B7 ' + new Date().getFullYear()));
    mount.appendChild(f);
    if (window.MutationObserver) {
      new MutationObserver(function () {
        if (f.parentNode === mount && mount.lastChild !== f) mount.appendChild(f);
      }).observe(mount, {childList: true});
    }
  }

  var PT = window.PT, shellMode = '';
  function root() { return document.getElementById('root'); }
  function parts() { return (location.hash || '').replace(/^#\/?/, '').split('/'); }
  function route() {
    var p = parts(), r = root();
    PT.stopTimers();
    if (p[0] === 'gate' || (!p[0] && !localStorage.getItem('pt_mode'))) { shellMode = ''; PT.gate(r); return; }
    if (p[0] === 'kiosk') { shellMode = ''; PT.kiosk(r); return; }
    if (!p[0]) { location.hash = '#/' + (localStorage.getItem('pt_mode') === 'a' ? 'a/dashboard' : 'e/home'); return; }
    var mode = p[0] === 'a' ? 'a' : 'e';
    if (shellMode !== mode) { shellMode = mode; PT.mode = mode; PT.shell(r, mode); }
    var mount = document.getElementById('content');
    if (!mount) return;
    K.clear(mount); mount.classList.remove('enter'); void mount.offsetWidth; mount.classList.add('enter');
    var table = mode === 'a' ? PT.A : PT.E, name = p[1] || (mode === 'a' ? 'dashboard' : 'home');
    var fn = table[name] || (mode === 'a' ? table.dashboard : table.home);
    try { fn(mount); } catch (e) { K.fail(e); }
    foot(mount);
    PT.mark(mode, table[name] ? name : (mode === 'a' ? 'dashboard' : 'home'));
    window.scrollTo(0, 0);
    if (window.I18N) I18N.apply();
  }
  window.addEventListener('hashchange', route);
  K.refresh = route;
  function start() { route(); if (window.I18N) I18N.apply(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
