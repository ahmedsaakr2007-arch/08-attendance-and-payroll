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
    f.appendChild(document.createTextNode(' \u00B7 ' + PT.T('Payroll, timesheets and time off for small teams') + ' \u00B7 ' + new Date().getFullYear()));
    mount.appendChild(f);
    if (window.MutationObserver) {
      new MutationObserver(function () {
        if (f.parentNode === mount && mount.lastChild !== f) mount.appendChild(f);
      }).observe(mount, {childList: true});
    }
  }

  /* Loading state: the views fill in after their data arrives, so a bare mount
     reads as a broken screen for the second the request takes. Skeleton cards
     stand in until the first real block lands, then remove themselves. */
  function skeleton(mount) {
    var s = document.createElement('div');
    s.className = 'skel';
    s.setAttribute('aria-hidden', 'true');
    for (var i = 0; i < 5; i++) {
      var c = document.createElement('div');
      c.className = 'skel-card' + (i === 0 ? ' wide' : '');
      s.appendChild(c);
    }
    mount.appendChild(s);
    var mo = null;
    var done = function () { if (s.parentNode) s.parentNode.removeChild(s); if (mo) mo.disconnect(); };
    if (window.MutationObserver) {
      mo = new MutationObserver(function () {
        if (mount.querySelector('*:not(.skel):not(.skel-card)')) done();
      });
      mo.observe(mount, {childList: true, subtree: false});
    }
    setTimeout(done, 8000);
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
    skeleton(mount);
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
