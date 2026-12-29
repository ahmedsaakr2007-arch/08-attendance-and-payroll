/* PayTime web app, part 2: the employee portal (home clock, my time, my pay, time off, schedule, profile) and the kiosk. */
(function () {
  'use strict';
  var h = K.h, PT = window.PT, T = function (t) { return PT.T(t); };
  var timers = [];
  PT.stopTimers = function () { timers.forEach(clearInterval); timers = []; };
  PT.every = function (fn, ms) { timers.push(setInterval(fn, ms)); };

  function clockStr(d) { return d.toLocaleTimeString(K.locale(), {hour: '2-digit', minute: '2-digit', second: '2-digit'}); }
  function elapsed(since) { var s = Math.max(0, Math.floor((Date.now() - new Date(since).getTime()) / 1000)); return Math.floor(s / 3600) + ':' + ('0' + Math.floor(s / 60) % 60).slice(-2) + ':' + ('0' + s % 60).slice(-2); }

  /* ---------------------------------------------------------- home */
  PT.E.home = function (root) {
    PT.get('home').then(function (d) {
      var st = d.status, big = h('div', {class: 'big'}, st.in ? elapsed(st.since) : clockStr(new Date()));
      PT.every(function () { big.textContent = st.in ? elapsed(st.since) : clockStr(new Date()); }, 1000);
      var btn = h('button', {class: 'bigbtn ' + (st.in ? 'out' : 'in'), type: 'button', onclick: function () {
        btn.disabled = true;
        PT.post(st.in ? 'clock/out' : 'clock/in', {}).then(function (r) {
          var late = r && r.late_min > 0;
          PT.done(st.in ? T('Clocked out. Have a good one.') : (late ? T('Clocked in (late)') : T('Clocked in. Have a good shift.'))); PT.loadWho();
        }).catch(function (e) { btn.disabled = false; K.fail(e); });
      }}, K.icon('clock', 24), st.in ? T('Clock out') : T('Clock in'));
      var brk = st.in ? K.btn(T('Add a break'), 'ghost', function () {
        var mins = K.input({type: 'number', value: 15, min: 1, max: 180});
        var m = K.modal(T('Add a break'), K.field(T('Minutes'), mins), [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(T('Add'), 'primary', function () { PT.post('clock/break', {minutes: parseInt(mins.value, 10)}).then(function () { m.close(); PT.done(T('Break added')); }).catch(K.fail); })]);
      }, 'plus') : null;
      var e = d.estimate;
      root.appendChild(PT.title(T('Hello') + ', ' + (PT.me ? PT.me.name.split(' ')[0] : ''), PT.dayLong(st.now)));
      root.appendChild(h('div', {class: 'clock-hero'},
        h('div', null, h('div', {class: 'state'}, st.in ? T('On the clock since') + ' ' + PT.time(st.since) : T('You are clocked out')), big,
          h('div', {class: 'mini'}, h('div', null, h('small', null, T('Today')), h('b', null, PT.hm(st.today_min))), h('div', null, h('small', null, T('This week')), h('b', null, PT.hm(st.week_min))), h('div', null, h('small', null, T('Break')), h('b', null, st.break_min + ' min')))),
        h('div', {class: 'stack'}, btn, brk, st.next_shift ? h('small', {class: 'muted'}, T('Next shift') + ': ' + PT.day(st.next_shift.day) + ' ' + PT.time(st.next_shift.start) + ' - ' + PT.time(st.next_shift.end)) : h('small', {class: 'muted'}, T('No upcoming shift')))));
      var kp = h('div', {class: 'kpis'},
        PT.kpi(T('Pay period'), e ? PT.period(e) : '-', e ? T('Pay day') + ' ' + PT.dm(e.pay_day) : '', '#0A8080'),
        PT.kpi(T('Hours this period'), e ? PT.n(e.hours, 1) : '0', '', '#F45D48'),
        PT.kpi(T('Estimated gross'), e ? PT.m0(e.gross_cents) : '-', '', '#E5A100'),
        PT.kpi(T('Estimated take-home'), e ? PT.m0(e.net_cents) : '-', '', '#1B7F4B'));
      root.appendChild(kp);
      var left = h('div', {class: 'stack'}), right = h('div', {class: 'stack'});
      left.appendChild(K.card(T('Upcoming shifts'), d.shifts.length ? h('div', {class: 'list'}, d.shifts.map(function (s) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, PT.day(s.day)), h('small', null, PT.time(s.start) + ' - ' + PT.time(s.end) + ' \u00B7 ' + s.title)), s.note ? K.badge(s.note, 'info') : null); })) : PT.empty('calendar', T('No shifts planned'), T('Your manager has not published a schedule yet.'))));
      left.appendChild(K.card(T('Recent time entries'), d.recent.length ? h('div', {class: 'list'}, d.recent.map(function (r) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, PT.day(r.day)), h('small', null, PT.time(r.clock_in) + ' - ' + (r.clock_out ? PT.time(r.clock_out) : T('now')))), h('b', null, PT.hm(r.minutes)), PT.statusBadge(r.status)); })) : PT.empty('clock', T('No entries yet'), ''), h('a', {class: 'btn ghost sm', href: '#/e/time'}, T('See all'))));
      right.appendChild(K.card(T('Time off balances'), h('div', {class: 'stack'}, d.balances.map(function (b) { return h('div', {class: 'sumrow'}, h('span', null, h('i', {class: 'dot', style: {background: b.color}}), b.name), h('b', null, PT.n(b.available / 8, 1) + ' ' + T('days'))); })), h('a', {class: 'btn ghost sm', href: '#/e/timeoff'}, T('Request time off'))));
      if (d.team_off && d.team_off.length) right.appendChild(K.card(T('Out of office soon'), h('div', {class: 'list'}, d.team_off.map(function (t) { return h('div', {class: 'item'}, K.avatar(t.name, 30), h('div', {class: 'grow'}, h('b', null, t.name), h('small', null, PT.dm(t.start_day) + ' - ' + PT.dm(t.end_day))), K.badge(t.type || '', '')); }))));
      if (d.last_payslip) right.appendChild(K.card(T('Latest payslip'), h('div', null, h('div', {class: 'sumrow'}, h('span', null, PT.period(d.last_payslip)), h('b', null, PT.m(d.last_payslip.net_cents))), h('a', {class: 'btn guava sm', href: '#/e/pay/' + d.last_payslip.code}, T('Open payslip')))));
      right.appendChild(K.card(T('Announcements'), d.announcements.length ? h('div', {class: 'list'}, d.announcements.map(function (a) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, a.title), h('small', null, a.body))); })) : PT.empty('bell', T('Nothing new'), '')));
      if (d.notifications.length) right.appendChild(K.card(T('Notifications'), h('div', {class: 'list'}, d.notifications.slice(0, 6).map(function (n) { return h('a', {class: 'item', href: n.link || '#/e/home'}, h('div', {class: 'grow'}, h('b', null, PT.localizeDates(n.text)), h('small', null, PT.stamp(n.at))), n.seen ? null : K.badge(T('New'), 'warn')); })), K.btn(T('Mark all as read'), 'ghost sm', function () { PT.post('notifications/seen', {}).then(function () { PT.done(); PT.loadWho(); }).catch(K.fail); })));
      root.appendChild(h('div', {class: 'grid cols-main'}, left, right));
    }).catch(K.fail);
  };

  /* ---------------------------------------------------------- my time */
  PT.entriesTable = function (rows, opts) {
    /* One Day column, plus the person when this is a table of other people's entries. */
    var head = opts && opts.person ? [{key: 'name', label: T('Person'), render: function (r) { return h('span', null, K.avatar(r.name, 24), ' ', r.name); }}] : [];
    return K.table({pageSize: 12, rows: rows, onRow: opts && opts.onRow, empty: T('No time entries in this range'), cols: head.concat([
      {key: 'day', label: T('Day'), render: function (r) { return PT.day(r.day); }},
      {key: 'clock_in', label: T('In'), render: function (r) { return PT.time(r.clock_in); }},
      {key: 'clock_out', label: T('Out'), render: function (r) { return r.clock_out ? PT.time(r.clock_out) : K.badge(T('Open'), 'info'); }},
      {key: 'break_min', label: T('Break'), render: function (r) { return r.break_min + ' min'; }},
      {key: 'minutes', label: T('Hours'), align: 'r', render: function (r) { return PT.hm(r.minutes); }},
      {key: 'late_min', label: T('Late'), render: function (r) { return r.late_min > 0 ? K.badge(r.late_min + ' min', 'bad') : ''; }},
      {key: 'source', label: T('Source')},
      {key: 'status', label: T('Status'), render: function (r) { return PT.statusBadge(r.status); }}])});
  };
  PT.E.time = function (root) {
    var today = K.today(), range = {start: K.addDays(today, -13), end: today}, box = h('div');
    root.appendChild(PT.title(T('My time'), T('Every clock in and out, with late minutes and approval status.')));
    function load() {
      PT.get('my/entries', range).then(function (rows) {
        K.clear(box);
        var tot = rows.reduce(function (a, r) { return a + r.minutes; }, 0), late = rows.filter(function (r) { return r.late_min > 0; }).length;
        box.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Hours'), PT.hm(tot), '', '#0A8080'), PT.kpi(T('Days worked'), String(rows.length), '', '#F45D48'), PT.kpi(T('Late arrivals'), String(late), '', '#C62828'), PT.kpi(T('Pending approval'), String(rows.filter(function (r) { return r.status === 'pending'; }).length), '', '#E5A100')));
        box.appendChild(K.card(T('Entries'), PT.entriesTable(rows), K.btn(T('Export CSV'), 'ghost sm', function () { K.csv('my-time.csv', ['Day', 'In', 'Out', 'Break', 'Minutes', 'Status'], rows.map(function (r) { return [r.day, r.clock_in, r.clock_out, r.break_min, r.minutes, r.status]; })); }, 'download')));
      }).catch(K.fail);
    }
    root.appendChild(PT.chips([['14', T('Last 14 days')], ['30', T('Last 30 days')], ['90', T('Last 90 days')]], '14', function (v) { range.start = K.addDays(today, -parseInt(v, 10) + 1); load(); }));
    root.appendChild(box); load();
  };

  /* ---------------------------------------------------------- my pay */
  PT.E.pay = function (root) {
    var code = PT.arg(2);
    if (code) { PT.payslipPage(root, code, '#/e/pay'); return; }
    root.appendChild(PT.title(T('My pay'), T('Your payslips, year to date figures and what comes off each check.')));
    PT.get('my/payslips').then(function (rows) {
      var ytd = rows.slice(0, 6);
      var g = rows.reduce(function (a, r) { return a + r.gross_cents; }, 0), n = rows.reduce(function (a, r) { return a + r.net_cents; }, 0), t = rows.reduce(function (a, r) { return a + r.tax_cents; }, 0);
      root.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Payslips'), String(rows.length), '', '#0A8080'), PT.kpi(T('Gross paid'), PT.m0(g), '', '#F45D48'), PT.kpi(T('Tax withheld'), PT.m0(t), '', '#E5A100'), PT.kpi(T('Take-home'), PT.m0(n), '', '#1B7F4B')));
      if (rows.length > 1) root.appendChild(K.card(T('Take-home by pay period'), K.bars(rows.slice().reverse().map(function (r) { return {label: PT.dm(r.end_day), value: r.net_cents / 100, color: '#0A8080'}; }))));
      root.appendChild(K.card(T('Payslips'), K.table({rows: rows, pageSize: 10, empty: T('No payslips yet'), onRow: function (r) { PT.go('e/pay/' + r.code); }, cols: [
        {key: 'label', label: T('Period')}, {key: 'pay_day', label: T('Pay day'), render: function (r) { return PT.dmy(r.pay_day); }},
        {key: 'gross_cents', label: T('Gross'), align: 'r', render: function (r) { return PT.m(r.gross_cents); }},
        {key: 'net_cents', label: T('Net'), align: 'r', render: function (r) { return h('b', null, PT.m(r.net_cents)); }},
        {key: 'run_status', label: T('Status'), render: function (r) { return PT.statusBadge(r.run_status); }}]})));
    }).catch(K.fail);
  };

  /* ---------------------------------------------------------- time off */
  PT.E.timeoff = function (root) {
    root.appendChild(PT.title(T('Time off'), T('Balances grow every month. Requests go to your manager.')));
    Promise.all([PT.get('my/timeoff'), PT.get('lookups')]).then(function (r) {
      var d = r[0], types = r[1].types;
      root.appendChild(h('div', {class: 'kpis'}, d.balances.map(function (b) { return PT.kpi(b.name, PT.n(b.available / 8, 1) + ' ' + T('days'), b.pending ? PT.n(b.pending / 8, 1) + ' ' + T('days pending') : T('available'), b.color); })));
      var left = K.card(T('Request time off'), requestForm(types, d.balances));
      var right = K.card(T('My requests'), K.table({rows: d.requests, pageSize: 8, empty: T('No requests yet'), cols: [
        {key: 'type', label: T('Type'), render: function (x) { return h('span', null, h('i', {class: 'dot', style: {background: x.color}}), x.type); }},
        {key: 'start_day', label: T('Dates'), render: function (x) { return PT.dm(x.start_day) + (x.end_day !== x.start_day ? ' - ' + PT.dm(x.end_day) : ''); }},
        {key: 'hours', label: T('Days'), render: function (x) { return PT.n(x.hours / 8, 1); }},
        {key: 'status', label: T('Status'), render: function (x) { return PT.statusBadge(x.status); }},
        {key: 'id', label: '', noSort: true, render: function (x) { return x.status === 'pending' ? K.btn(T('Cancel'), 'ghost sm', function () { PT.post('timeoff/cancel', {id: x.id}).then(function () { PT.done(T('Request cancelled')); }).catch(K.fail); }) : ''; }}]}));
      root.appendChild(h('div', {class: 'grid cols-main'}, right, left));
    }).catch(K.fail);
  };
  function requestForm(types, balances) {
    var typ = K.select(types.map(function (t) { return [t.id, t.name]; }), types[0] && types[0].id), a = K.input({type: 'date', value: K.addDays(K.today(), 14)}), b = K.input({type: 'date', value: K.addDays(K.today(), 14)}), why = h('textarea', {rows: 3, placeholder: T('Reason (optional)')});
    var info = h('p', {class: 'muted'}, '');
    function upd() { var bal = balances.filter(function (x) { return String(x.type_id) === String(typ.value); })[0]; info.textContent = bal ? T('Available') + ': ' + PT.n(bal.available / 8, 1) + ' ' + T('days') : ''; }
    typ.onchange = upd; upd();
    return h('div', {class: 'stack'}, K.field(T('Type'), typ), h('div', {class: 'form-grid'}, K.field(T('From'), a), K.field(T('To'), b)), K.field(T('Reason'), why), info,
      K.btn(T('Send request'), 'primary', function () { PT.post('timeoff/request', {type_id: parseInt(typ.value, 10), start_day: a.value, end_day: b.value, reason: why.value}).then(function () { PT.done(T('Request sent to your manager')); }).catch(K.fail); }, 'plus'));
  }

  /* ---------------------------------------------------------- schedule */
  PT.E.schedule = function (root) {
    var start = PT.monday(), box = h('div');
    root.appendChild(PT.title(T('My schedule'), T('Published shifts and approved time off for you and the team.')));
    function load() {
      PT.get('my/schedule', {start: start}).then(function (d) {
        K.clear(box);
        PT.scheduleGrid(box, d, {readonly: true, me: PT.emp()});
      }).catch(K.fail);
    }
    root.appendChild(h('div', {class: 'row'}, K.btn('<', 'ghost sm', function () { start = K.addDays(start, -7); load(); }), K.btn(T('This week'), 'ghost sm', function () { start = PT.monday(); load(); }), K.btn('>', 'ghost sm', function () { start = K.addDays(start, 7); load(); })));
    root.appendChild(box); load();
  };

  /* ---------------------------------------------------------- me */
  PT.E.me = function (root) { PT.profilePage(root, PT.emp(), true); };

  /* ---------------------------------------------------------- kiosk */
  PT.kiosk = function (root) {
    K.clear(root);
    var code = '', pin = '', field = 'code', msg = h('div', {class: 'res', hidden: true}), screen = h('div', {class: 'screen'}), time = h('div', {class: 'time'}, clockStr(new Date())), date = h('div', {class: 'date'}, PT.dayLong(K.today()));
    PT.every(function () { time.textContent = clockStr(new Date()); }, 1000);
    function draw() { screen.textContent = field === 'code' ? (code || 'E1001') : new Array(pin.length + 1).join('\u2022') || '----'; screen.style.opacity = (field === 'code' ? code : pin) ? 1 : .45; label.textContent = field === 'code' ? T('Employee code') : T('PIN'); }
    var label = h('div', {class: 'lbl'}, '');
    function press(k) {
      if (k === 'C') { if (field === 'pin' && !pin) field = 'code'; else if (field === 'code') code = code.slice(0, -1); else pin = pin.slice(0, -1); draw(); return; }
      if (k === 'GO') {
        if (field === 'code') { if (code.length < 3) return; field = 'pin'; draw(); return; }
        PT.kioskSend(code, pin, msg, function () { code = ''; pin = ''; field = 'code'; draw(); }); return;
      }
      if (field === 'code') code = (code + k).slice(0, 6); else pin = (pin + k).slice(0, 6);
      draw();
    }
    var pad = h('div', {class: 'pad'}, ['1', '2', '3', '4', '5', '6', '7', '8', '9', 'C', '0', 'GO'].map(function (k) { return h('button', {type: 'button', class: k === 'GO' ? 'go' : '', onclick: function () { press(k); }}, k === 'GO' ? T('Next') : k === 'C' ? '\u232B' : k); }));
    var codeIn = h('input', {placeholder: 'E1001', 'aria-label': 'Employee code', maxlength: 6, style: {display: 'none'}});
    root.appendChild(h('div', {class: 'kiosk'}, h('div', {class: 'panel'},
      h('div', {class: 'brand'}, h('span', {class: 'logo'}, K.icon('clock', 20)), 'PayTime kiosk'), time, date, label, screen, pad, msg, h('div', {class: 'hint', style: {textAlign: 'center', fontSize: '12px', color: 'var(--muted)', marginTop: '6px'}}, 'Demo account: E1001 \u00b7 PIN 1234'),
      h('div', {class: 'row', style: {justifyContent: 'center'}}, K.langPicker(), h('a', {class: 'btn ghost', href: '#/gate'}, T('Leave kiosk'))))));
    codeIn.remove(); draw();
    if (window.I18N) I18N.apply();
  };
  PT.kioskSend = function (code, pin, msg, reset) {
    K.api('kiosk', {code: code, pin: pin}).then(function (r) {
      msg.hidden = false; msg.className = 'res ok';
      msg.textContent = (r.action === 'in' ? T('Clocked in') : T('Clocked out')) + ': ' + r.name + (r.late_min > 0 ? ' (' + r.late_min + ' min ' + T('late') + ')' : '');
      reset(); setTimeout(function () { msg.hidden = true; }, 5000);
    }).catch(function (e) { msg.hidden = false; msg.className = 'res bad'; msg.textContent = e.message; reset(); setTimeout(function () { msg.hidden = true; }, 5000); });
  };
})();
