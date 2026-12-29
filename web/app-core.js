/* PayTime web app, part 1: helpers, the gate, the shell (admin and employee) and the profile switcher. */
(function () {
  'use strict';
  var h = K.h;
  var PT = window.PT = {E: {}, A: {}, cache: {}};
  var I = K.registerIcon;
  I('clock', 'M12 21a9 9 0 100-18 9 9 0 000 18zM12 7v5l3 2');
  I('wallet', 'M3 7a2 2 0 012-2h13v4M3 7v11a2 2 0 002 2h15V9H5a2 2 0 01-2-2zM16 14h.01');
  I('sun', 'M12 16a4 4 0 100-8 4 4 0 000 8zM12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5');
  I('door', 'M6 21V4a1 1 0 011-1h10a1 1 0 011 1v17M4 21h16M14 12h.01');
  I('swap', 'M7 4L3 8l4 4M3 8h14M17 20l4-4-4-4M21 16H7');
  I('gift', 'M4 10h16v10H4zM3 7h18v3H3zM12 7v13M12 7c-2-4-6-3-5 0M12 7c2-4 6-3 5 0');
  I('grid', 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z');
  I('shield', 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z');
  I('kiosk', 'M5 3h14v12H5zM9 21h6M12 15v6');
  I('chevr', 'M9 6l6 6-6 6');
  I('plus', 'M12 5v14M5 12h14');

  PT.emp = function () { return parseInt(localStorage.getItem('pt_emp') || '1', 10) || 1; };
  function qs(o) { return Object.keys(o).filter(function (k) { return o[k] !== '' && o[k] !== null && o[k] !== undefined && o[k] !== false; }).map(function (k) { return k + '=' + encodeURIComponent(o[k] === true ? 1 : o[k]); }).join('&'); }
  PT.get = function (path, params) { return K.api(path + '?' + qs(Object.assign({emp: PT.emp()}, params || {}))); };
  PT.post = function (path, body) { return K.api(path + '?' + qs({emp: PT.emp()}), body || {}); };
  PT.T = function (t) { return window.I18N && I18N.t ? I18N.t(t) : t; };
  PT.arg = function (i) { return decodeURIComponent((location.hash || '').replace(/^#\/?/, '').split('/')[i === undefined ? 2 : i] || ''); };
  PT.go = function (path) { location.hash = '#/' + path; };
  PT.done = function (msg) { if (msg) K.toast(msg); K.refresh(); };

  /* money is in cents */
  /* Money: the number in the page's own digits, then the currency, wrapped in an
     isolate so a right-to-left page keeps the amount and the sign together and in
     that order. Intl's currency style puts "US$" after the number in Arabic and
     prefixes a direction mark, which reads as a different figure. */
  function money(c, digits) {
    var v = (c || 0) / 100, s;
    try { s = new Intl.NumberFormat(K.locale(), {minimumFractionDigits: digits, maximumFractionDigits: digits}).format(v); }
    catch (e) { s = String(v); }
    return '\u2066' + s + ' $\u2069';
  }
  PT.m = function (c) { return money(c, 2); };
  PT.m0 = function (c) { return money(c, 0); };
  /* A pay period's dates, formatted here from the two days rather than translated
     word by word out of the stored English label, and isolated so a range does not
     reorder inside a right-to-left line. */
  PT.period = function (p) {
    if (!p) return '';
    if (p.start_day && p.end_day) {
      try { return '\u2066' + PT.dm(p.start_day) + ' \u2013 ' + PT.dmy(p.end_day) + '\u2069'; } catch (e) {}
    }
    return '\u2066' + (p.label || '') + '\u2069';
  };
  function dd(s) { return new Date(String(s).length === 10 ? s + 'T00:00:00' : String(s).slice(0, 16)); }
  PT.day = function (s) { try { return dd(s).toLocaleDateString(K.locale(), {weekday: 'short', day: 'numeric', month: 'short'}); } catch (e) { return s; } };
  PT.dayLong = function (s) { try { return dd(s).toLocaleDateString(K.locale(), {weekday: 'long', day: 'numeric', month: 'long', year: 'numeric'}); } catch (e) { return s; } };
  PT.dm = function (s) { try { return dd(s).toLocaleDateString(K.locale(), {day: 'numeric', month: 'short'}); } catch (e) { return s; } };
  PT.dmy = function (s) { try { return dd(s).toLocaleDateString(K.locale(), {day: 'numeric', month: 'short', year: 'numeric'}); } catch (e) { return s; } };
  PT.time = function (s) { if (!s) return '-'; try { return dd(s).toLocaleTimeString(K.locale(), {hour: 'numeric', minute: '2-digit'}); } catch (e) { return s; } };
  PT.stamp = function (s) { try { return dd(s).toLocaleString(K.locale(), {day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit'}); } catch (e) { return s; } };
  /* A period label built on the server is English text ("Nov 16 - Nov 29, 2026"), and the
     word-by-word translation layer turns half of it into a mixed string. So the label is
     re-formatted here from its own dates, in the language the rest of the UI is reading. */
  var MONTHS = {jan: 1, feb: 2, mar: 3, apr: 4, may: 5, jun: 6, jul: 7, aug: 8, sep: 9, oct: 10, nov: 11, dec: 12};
  function iso(y, m, d) { return y + '-' + ('0' + m).slice(-2) + '-' + ('0' + d).slice(-2); }
  PT.localizeDates = function (text) {
    if (!text) return text;
    var out = String(text);
    out = out.replace(/\b([A-Z][a-z]{2}) (\d{1,2}) - ([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\b/g, function (all, m1, d1, m2, d2, y) {
      var a = MONTHS[m1.toLowerCase()], b = MONTHS[m2.toLowerCase()];
      if (!a || !b) return all;
      try { return '\u2066' + PT.dm(iso(y, a, d1)) + ' \u2013 ' + PT.dmy(iso(y, b, d2)) + '\u2069'; } catch (e) { return all; }
    });
    out = out.replace(/\b([A-Z][a-z]{2}) (\d{1,2}), (\d{4})\b/g, function (all, m1, d1, y) {
      var a = MONTHS[m1.toLowerCase()];
      if (!a) return all;
      try { return '\u2066' + PT.dmy(iso(y, a, d1)) + '\u2069'; } catch (e) { return all; }
    });
    return out;
  };
  PT.period = function (p) {
    if (!p) return '';
    if (p.start_day && p.end_day) {
      try { return '\u2066' + PT.dm(p.start_day) + ' \u2013 ' + PT.dmy(p.end_day) + '\u2069'; } catch (e) {}
    }
    return PT.localizeDates(p.label || '');
  };
  PT.n = function (v, d) { return K.num(v || 0, {maximumFractionDigits: d === undefined ? 1 : d}); };
  PT.hm = function (min) { min = Math.max(0, Math.round(min || 0)); return Math.floor(min / 60) + ':' + ('0' + (min % 60)).slice(-2); };
  PT.hrs = function (h2) { return PT.n(h2, 2) + ' h'; };
  PT.iso = K.iso;
  PT.monday = function (d) { var x = new Date(d || new Date()); x.setHours(0, 0, 0, 0); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return K.iso(x); };
  PT.title = function (t, sub, right) { return h('div', {class: 'page-title'}, h('div', null, h('h2', null, t), sub ? h('p', null, sub) : null), right || null); };
  PT.kpi = function (label, value, note, color, cls) { return h('div', {class: 'kpi', style: {'--kc': color || 'var(--accent)'}}, h('small', null, label), h('b', null, value), note ? h('em', {class: cls || ''}, note) : null); };
  PT.empty = function (icon, title, text) { return h('div', {style: {textAlign: 'center', padding: '34px 16px'}}, h('div', {style: {color: 'var(--muted)'}}, K.icon(icon, 40)), h('h3', null, title), h('p', {class: 'muted'}, text || '')); };
  PT.chips = function (items, value, onPick) {
    var box = h('div', {class: 'chips'});
    items.forEach(function (it) {
      var b = h('button', {type: 'button', class: 'chip' + (String(it[0]) === String(value) ? ' on' : ''), onclick: function () { K.$$('button', box).forEach(function (x) { x.classList.remove('on'); }); b.classList.add('on'); onPick(it[0]); }}, it[1]);
      box.appendChild(b);
    });
    return box;
  };
  PT.tabs = function (items, value, onPick) {
    var box = h('div', {class: 'tabs'});
    items.forEach(function (it) { var b = h('button', {type: 'button', class: String(it[0]) === String(value) ? 'on' : '', onclick: function () { K.$$('button', box).forEach(function (x) { x.classList.remove('on'); }); b.classList.add('on'); onPick(it[0]); }}, it[1]); box.appendChild(b); });
    return box;
  };
  PT.barRows = function (rows, color, fmt) {
    var max = Math.max.apply(null, rows.map(function (r) { return r.value; }).concat([1]));
    return h('div', null, rows.map(function (r) { return h('div', {class: 'bar-row'}, h('span', {title: r.label}, r.label), h('div', {class: 'track'}, h('i', {style: {width: (100 * r.value / max) + '%', background: r.color || color || 'var(--accent)'}})), h('b', null, fmt ? fmt(r.value) : PT.n(r.value))); }));
  };
  PT.stateBadge = function (st) {
    var T = PT.T, m = {in: [T('Clocked in'), 'ok'], late: [T('Late'), 'bad'], leave: [T('On leave'), 'info'], done: [T('Done for today'), 'info'], scheduled: [T('Scheduled'), 'warn'], off: [T('Off today'), '']};
    return K.badge(m[st] ? m[st][0] : st, m[st] ? m[st][1] : '');
  };
  PT.statusBadge = function (s) { var T = PT.T; return K.badge({pending: T('Pending'), approved: T('Approved'), rejected: T('Rejected'), denied: T('Denied'), cancelled: T('Cancelled'), draft: T('Draft'), paid: T('Paid'), open: T('Open')}[s] || s, {approved: 'ok', paid: 'ok', pending: 'warn', draft: 'warn', rejected: 'bad', denied: 'bad', open: 'info'}[s] || ''); };
  PT.who = null;

  /* ------------------------------------------------------- demo sign-in */
  PT.signin = function (root, onOk) {
    var T = PT.T, code = 'E1001', pin = '', msg = h('div', {class: 'res', hidden: true});
    function submit() {
      K.api('signin', {code: code, pin: pin}).then(function (r) {
        onOk(r.id);
      }).catch(function (e) {
        msg.hidden = false;
        msg.textContent = (e && e.message) || 'Wrong code or PIN.';
      });
    }
    var codeIn = h('input', {class: 'input', value: code, maxlength: 6, 'aria-label': 'Employee code', oninput: function (e) { code = e.target.value.toUpperCase(); }});
    var pinIn = h('input', {class: 'input', type: 'password', inputmode: 'numeric', maxlength: 6, placeholder: 'PIN', 'aria-label': 'PIN', oninput: function (e) { pin = e.target.value; }, onkeydown: function (e) { if (e.key === 'Enter') submit(); }});
    K.clear(root);
    root.appendChild(h('div', {class: 'gate'}, h('div', {class: 'gate-in', style: {maxWidth: '420px'}},
      h('div', {class: 'brand'}, h('span', {class: 'logo'}, K.icon('clock', 20)), 'PayTime'),
      h('h1', {style: {fontSize: '28px'}}, T('Sign in')),
      h('div', {class: 'stack'},
        K.field(T('Employee code'), codeIn),
        K.field(T('PIN'), pinIn),
        h('button', {class: 'btn primary', type: 'button', onclick: submit}, T('Sign in')),
        msg),
      h('p', {style: {margin: '14px 0 0', fontSize: '13px', color: 'var(--muted)'}}, 'Demo account: E1001 \u00b7 PIN 1234'),
      h('div', {class: 'row', style: {marginTop: '14px'}}, h('a', {class: 'btn ghost', href: '#/gate'}, T('Back'))))));
    if (window.I18N) I18N.apply();
    pinIn.focus();
  };

  /* ------------------------------------------------------------ gate */
  PT.gate = function (root) {
    K.clear(root);
    function pick(mode, emp) { localStorage.setItem('pt_mode', mode); if (emp) localStorage.setItem('pt_emp', emp); PT.go(mode === 'a' ? 'a/dashboard' : mode === 'k' ? 'kiosk' : 'e/home'); }
    root.appendChild(h('div', {class: 'gate'}, h('div', {class: 'gate-in'},
      h('div', {class: 'brand'}, h('span', {class: 'logo'}, K.icon('clock', 20)), 'PayTime'),
      h('h1', null, 'Clock in. ', h('em', null, 'Get paid right.')),
      h('p', {class: 'lead'}, 'Track attendance, schedule shifts, approve time off and run payroll with overtime, tax and benefits worked out for you.'),
      h('div', {class: 'faces'},
        h('button', {class: 'face f1', type: 'button', onclick: function () { PT.signin(root, function (emp) { pick('a', emp); }); }}, K.icon('shield', 32), h('h2', null, 'I run the company'), h('p', null, 'See who is in, approve timesheets and time off, plan the schedule and run payroll.'), h('span', {class: 'go'}, 'Open the admin console', K.icon('chevr', 18))),
        h('button', {class: 'face f2', type: 'button', onclick: function () { pick('e', 3); }}, K.icon('sun', 32), h('h2', null, 'I am an employee'), h('p', null, 'Clock in and out, see your hours, ask for time off and open your payslips.'), h('span', {class: 'go'}, 'Open my portal', K.icon('chevr', 18))),
        h('button', {class: 'face f3', type: 'button', onclick: function () { pick('k'); }}, K.icon('kiosk', 32), h('h2', null, 'Shared kiosk'), h('p', null, 'A tablet by the door: type your employee code and PIN to clock in or out.'), h('span', {class: 'go'}, 'Open the kiosk', K.icon('chevr', 18)))),
      h('div', {class: 'tools'}, K.langPicker(), K.themeButton()),
      h('p', {class: 'demo-line', style: {margin: '14px 0 0', fontSize: '13px', color: 'var(--muted)'}}, 'Demo account: E1001 \u00b7 PIN 1234'))));
    if (window.I18N) I18N.apply();
  };

  /* ------------------------------------------------------------ shell */
  var ADMIN_NAV = [['dashboard', 'chart', 'Dashboard'], ['live', 'users', "Who is in"], ['people', 'users', 'People'], ['timesheets', 'clock', 'Timesheets'], ['schedule', 'calendar', 'Schedule'], ['timeoff', 'sun', 'Time off'],
    ['payroll', 'wallet', 'Payroll'], ['reports', 'list', 'Reports'], ['benefits', 'gift', 'Benefits'], ['holidays', 'calendar', 'Holidays'], ['activity', 'bell', 'Activity'], ['settings', 'cog', 'Settings']];
  var EMP_NAV = [['home', 'grid', 'Home'], ['time', 'clock', 'My time'], ['pay', 'wallet', 'My pay'], ['timeoff', 'sun', 'Time off'], ['schedule', 'calendar', 'My schedule'], ['me', 'user', 'My profile']];
  PT.shell = function (root, mode) {
    K.clear(root);
    var sb = h('aside', {class: 'osb no-print', id: 'osb'});
    var nav = mode === 'a' ? ADMIN_NAV : EMP_NAV;
    function closeSb() { sb.classList.remove('open'); }
    var who = h('button', {class: 'whoami', type: 'button', title: 'Switch person', onclick: PT.switchPerson}, K.avatar('?', 34), h('span', null, h('b', {id: 'who-name'}, ''), h('small', {id: 'who-role'}, '')));
    sb.appendChild(h('div', {class: 'brandrow'}, h('span', {class: 'logo'}, K.icon('clock', 20)), 'PayTime'));
    sb.appendChild(who);
    sb.appendChild(h('h6', null, mode === 'a' ? 'Admin console' : 'My portal'));
    nav.forEach(function (n) { sb.appendChild(h('a', {class: 'nav', href: '#/' + mode + '/' + n[0], 'data-p': n[0], onclick: closeSb}, K.icon(n[1], 18), n[2], h('span', {class: 'count', id: 'cnt-' + n[0], hidden: true}))); });
    sb.appendChild(h('div', {class: 'sp'}));
    sb.appendChild(h('div', {class: 'sbtools'}, K.langPicker(), K.themeButton(),
      h('a', {class: 'icon-btn', href: '#/gate', title: 'Switch side', 'aria-label': 'Switch side', onclick: function () { localStorage.removeItem('pt_mode'); }}, K.icon('swap', 18))));
    root.appendChild(h('div', {class: 'obar no-print'}, h('button', {class: 'icon-btn', 'aria-label': 'Menu', type: 'button', onclick: function () { sb.classList.toggle('open'); }}, K.icon('menu', 22)), h('b', null, 'PayTime')));
    root.appendChild(h('div', {class: 'oapp'}, sb, h('main', {class: 'omain', id: 'content'})));
    PT.loadWho();
  };
  PT.loadWho = function () {
    PT.get('profile').then(function (p) {
      PT.me = p.employee;
      var n = document.getElementById('who-name'); if (n) n.textContent = p.employee.name;
      var r = document.getElementById('who-role'); if (r) r.textContent = p.title + (p.employee.is_admin ? ' \u00B7 ' + PT.T('Admin') : '');
      var b = K.$('.whoami'); if (b && b.firstChild) b.replaceChild(K.avatar(p.employee.name, 34), b.firstChild);
    }).catch(function () {});
    if (PT.mode === 'a') {
      PT.get('dashboard').then(function (d) { setCount('timesheets', d.pending_entries); setCount('timeoff', d.pending_leave); }).catch(function () {});
    } else {
      PT.get('notifications').then(function (l) { setCount('home', l.filter(function (x) { return !x.seen; }).length); }).catch(function () {});
    }
  };
  function setCount(id, n) { var el = document.getElementById('cnt-' + id); if (el) { el.textContent = n > 99 ? '99+' : n; el.hidden = !n; } }
  PT.switchPerson = function () {
    PT.get('who').then(function (list) {
      var m = K.modal(PT.T('Who is using PayTime?'), h('div', {class: 'list'}, list.map(function (c) {
        return h('div', {class: 'item', style: {cursor: 'pointer'}, onclick: function () { localStorage.setItem('pt_emp', c.id); m.close(); K.toast(PT.T('Switched person')); if (PT.mode === 'a' && !c.is_admin) PT.go('e/home'); else K.refresh(); PT.loadWho(); }},
          K.avatar(c.name, 36), h('div', {class: 'grow'}, h('b', null, c.name), h('small', null, c.title + ' \u00B7 ' + c.code)), c.id === PT.emp() ? K.badge(PT.T('Active'), 'ok') : null); })), null, {wide: false});
    }).catch(K.fail);
  };
  PT.mark = function (mode, page) { K.$$('#osb a.nav').forEach(function (a) { a.classList.toggle('on', a.getAttribute('data-p') === page); }); };
})();
