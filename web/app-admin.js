/* PayTime web app, part 3: admin dashboard, who is in, people, profile and timesheets. */
(function () {
  'use strict';
  var h = K.h, PT = window.PT, T = function (t) { return PT.T(t); };

  /* ---------------------------------------------------------- dashboard */
  PT.A.dashboard = function (root) {
    PT.get('dashboard').then(function (d) {
      root.appendChild(PT.title(T('Dashboard'), PT.dayLong(K.today()), h('div', {class: 'row'}, h('a', {class: 'btn guava', href: '#/a/payroll'}, K.icon('wallet', 16), T('Run payroll')))));
      var alerts = h('div');
      if (d.pending_entries) alerts.appendChild(h('a', {class: 'alert warn', href: '#/a/timesheets'}, K.icon('clock', 18), d.pending_entries + ' ' + T('pending time entries') + (d.pending_open ? ' \u00B7 ' + d.pending_open + ' ' + T('still clocked in and not approvable yet') : '')));
      if (d.pending_leave) alerts.appendChild(h('a', {class: 'alert warn', href: '#/a/timeoff'}, K.icon('sun', 18), d.pending_leave + ' ' + T('time off requests are waiting for a decision')));
      if (d.late_today && d.late_today.length) alerts.appendChild(h('a', {class: 'alert bad', href: '#/a/live'}, K.icon('alert', 18), d.late_today.length + ' ' + T('people are late today')));
      root.appendChild(alerts);
      var L = d.live, nx = d.next;
      root.appendChild(h('div', {class: 'kpis'},
        PT.kpi(T('Clocked in now'), String(L.in), L.out + ' ' + T('not in'), '#1B7F4B'),
        PT.kpi(T('Late today (people)'), String(L.late), '', '#C62828'),
        PT.kpi(T('On leave'), String(L.leave), '', '#8E4EC6'),
        PT.kpi(T('People'), String(d.people_total), '', '#0A8080'),
        PT.kpi(T('Next payroll'), PT.m0(nx.totals.gross), nx.period.label + ' \u00B7 ' + T('pay day') + ' ' + PT.dm(nx.period.pay_day), '#F45D48')));
      var left = h('div', {class: 'stack'}, K.card(T('Hours worked this week'), K.bars(d.hours_week.map(function (x) { return {label: PT.day(x.day).split(' ')[0], value: x.h, color: '#0A8080'}; }))),
        K.card(T('Payroll cost by period'), K.line(d.cost_trend.map(function (c) { return {label: PT.dm(c.end_day), value: Math.round(c.employer_cost_cents / 100)}; }))));
      var tot = nx.totals;
      var next = K.card(T('Next payroll'), h('div', null,
        h('div', {class: 'sumrow'}, h('span', null, T('Gross pay')), h('b', null, PT.m(tot.gross))),
        h('div', {class: 'sumrow'}, h('span', null, T('Net pay')), h('b', null, PT.m(tot.net))),
        h('div', {class: 'sumrow'}, h('span', null, T('Employer taxes and benefits')), h('b', null, PT.m(tot.employer))),
        h('div', {class: 'sumrow big'}, h('span', null, T('Total cost')), h('b', null, PT.m(tot.cost))),
        h('a', {class: 'btn primary sm', href: '#/a/payroll'}, T('Open payroll'))));
      var dept = K.card(T('Headcount by department'), h('div', {class: 'row', style: {alignItems: 'center'}}, K.donut(d.headcount_by_dept.map(function (x) { return {label: x.name, value: x.n, color: x.color}; })), K.legend(d.headcount_by_dept.map(function (x) { return {label: x.name + ' (' + x.n + ')', color: x.color}; }))));
      var events = K.card(T('Birthdays and anniversaries'), (d.birthdays.length || d.anniversaries.length) ? h('div', {class: 'list'}, d.birthdays.map(function (b) { return h('div', {class: 'item'}, K.avatar(b.name, 28), h('div', {class: 'grow'}, h('b', null, b.name), h('small', null, T('Birthday') + ' ' + PT.dm(b.day)))); }).concat(d.anniversaries.map(function (b) { return h('div', {class: 'item'}, K.avatar(b.name, 28), h('div', {class: 'grow'}, h('b', null, b.name), h('small', null, b.years + ' ' + T('years') + ' \u00B7 ' + PT.dm(b.day)))); }))) : PT.empty('gift', T('Nothing this week'), ''));
      var off = K.card(T('Away today'), d.off_today.length ? h('div', {class: 'list'}, d.off_today.slice(0, 6).map(function (p) { return h('div', {class: 'item', style: {cursor: 'pointer'}, onclick: function () { PT.go('a/person/' + p.id); }}, K.avatar(p.name, 28), h('div', {class: 'grow'}, h('b', null, p.name), h('small', null, p.dept)), PT.stateBadge(p.state)); })) : PT.empty('check', T('Everyone is here'), ''));
      var ann = K.card(T('Announcements'), h('div', {class: 'list'}, d.announcements.map(function (a) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, a.title), h('small', null, a.body))); })), K.btn(T('Post'), 'ghost sm', postAnnouncement, 'plus'));
      root.appendChild(h('div', {class: 'grid cols-main'}, left, h('div', {class: 'stack'}, next, dept, off, events, ann)));
    }).catch(K.fail);
  };
  function postAnnouncement() {
    var t = K.input({placeholder: T('Title')}), b = h('textarea', {rows: 4}), p = h('input', {type: 'checkbox'});
    var m = K.modal(T('New announcement'), h('div', {class: 'stack'}, K.field(T('Title'), t), K.field(T('Message'), b), h('label', {class: 'row'}, p, T('Pin to the top'))), [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(T('Post'), 'primary', function () { PT.post('announcement/post', {title: t.value, body: b.value, pinned: p.checked}).then(function () { m.close(); PT.done(T('Posted')); }).catch(K.fail); })]);
  }
  PT.postAnnouncement = postAnnouncement;

  /* ---------------------------------------------------------- live */
  PT.A.live = function (root) {
    var box = h('div'), filter = 'all';
    root.appendChild(PT.title(T('Who is in'), T('A live board of the whole company. It refreshes every 30 seconds.')));
    function load() {
      PT.get('live').then(function (d) {
        K.clear(box);
        var c = d.counts;
        box.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Clocked in'), String(c.in), '', '#1B7F4B'), PT.kpi(T('Late'), String(c.late), '', '#C62828'), PT.kpi(T('On leave'), String(c.leave), '', '#8E4EC6'), PT.kpi(T('Not in yet'), String(c.not_in), '', '#E5A100'), PT.kpi(T('Off'), String(c.out), '', '#6C6C72')));
        var chips = PT.chips([['all', T('Everyone')], ['in', T('Clocked in')], ['late', T('Late')], ['scheduled', T('Not in yet')], ['leave', T('On leave')], ['done', T('Done')], ['off', T('Off')]], filter, function (v) { filter = v; draw(); });
        var grid = h('div', {class: 'live-grid'});
        function draw() {
          K.clear(grid);
          d.people.filter(function (p) { return filter === 'all' || p.state === filter; }).forEach(function (p) {
            grid.appendChild(h('div', {class: 'person st-' + p.state, onclick: function () { PT.go('a/person/' + p.id); }}, h('div', {class: 'row'}, K.avatar(p.name, 34), h('div', {class: 'grow'}, h('b', null, p.name), h('small', null, p.title))),
              h('div', {class: 'row'}, PT.stateBadge(p.state), h('small', null, p.dept)),
              h('small', null, p.state === 'in' || p.state === 'late' ? T('Since') + ' ' + PT.time(p.since) + (p.late_min ? ' (' + p.late_min + ' min ' + T('late') + ')' : '') : p.shift ? PT.time(p.shift.start) + ' - ' + PT.time(p.shift.end) : '')));
          });
          if (!grid.firstChild) grid.appendChild(PT.empty('users', T('Nobody here'), ''));
        }
        box.appendChild(chips); box.appendChild(grid); draw();
      }).catch(K.fail);
    }
    root.appendChild(box); load(); PT.every(function () { if (document.getElementById('content') && location.hash.indexOf('#/a/live') === 0) load(); }, 30000);
  };

  /* ---------------------------------------------------------- people */
  PT.A.people = function (root) {
    var f = {q: '', dept_id: '', status: ''}, box = h('div'), lk;
    root.appendChild(PT.title(T('People'), T('Everyone on the payroll, with pay, manager and status.'), h('div', {class: 'row'}, K.btn(T('Add person'), 'primary', function () { personForm(null, lk); }, 'plus'))));
    PT.get('lookups').then(function (l) {
      lk = l;
      var q = K.input({type: 'search', placeholder: T('Search by name, code or email')}), dept = K.select([['', T('All departments')]].concat(l.departments.map(function (x) { return [x.id, x.name]; })), ''), st = K.select([['', T('All statuses')], ['active', T('Active')], ['terminated', T('Left')]], '');
      var t; q.oninput = function () { clearTimeout(t); t = setTimeout(function () { f.q = q.value; load(); }, 250); };
      dept.onchange = function () { f.dept_id = dept.value; load(); }; st.onchange = function () { f.status = st.value; load(); };
      root.appendChild(h('div', {class: 'row'}, q, dept, st)); root.appendChild(box); load();
    }).catch(K.fail);
    function load() {
      PT.get('employees', f).then(function (rows) {
        K.clear(box);
        box.appendChild(K.card(rows.length + ' ' + T('people'), K.table({rows: rows, pageSize: 12, onRow: function (r) { PT.go('a/person/' + r.id); }, empty: T('Nobody matches'), cols: [
          {key: 'name', label: T('Name'), render: function (r) { return h('span', {class: 'row'}, K.avatar(r.name, 28), h('span', null, h('b', null, r.name), h('br'), h('small', {class: 'muted'}, r.code))); }},
          {key: 'title', label: T('Role')}, {key: 'dept', label: T('Department'), render: function (r) { return h('span', null, h('i', {class: 'dot', style: {background: r.dept_color}}), r.dept); }},
          {key: 'location', label: T('Location')}, {key: 'manager', label: T('Manager')},
          {key: 'pay_type', label: T('Pay'), render: function (r) { return r.pay_type === 'salary' ? PT.m0(r.rate_cents) + ' / ' + T('yr') : PT.m(r.rate_cents) + ' / ' + T('hr'); }},
          {key: 'status', label: T('Status'), render: function (r) { return K.badge(r.status === 'active' ? T('Active') : T('Left'), r.status === 'active' ? 'ok' : 'bad'); }}]}),
          K.btn(T('Export CSV'), 'ghost sm', function () { K.csv('people.csv', ['Code', 'Name', 'Email', 'Department', 'Role', 'Pay type', 'Rate'], rows.map(function (r) { return [r.code, r.name, r.email, r.dept, r.title, r.pay_type, r.rate_cents / 100]; })); }, 'download')));
      }).catch(K.fail);
    }
  };
  function personForm(p, lk) {
    var e = p || {pay_type: 'salary', hired: K.today(), rate_cents: 6000000}, F = {};
    function inp(k, v, o) { F[k] = K.input(Object.assign({value: v === null || v === undefined ? '' : v}, o || {})); return F[k]; }
    F.dept_id = K.select(lk.departments.map(function (x) { return [x.id, x.name]; }), e.dept_id); F.role_id = K.select(lk.roles.map(function (x) { return [x.id, x.title + ' (' + x.dept + ')']; }), e.role_id);
    F.location_id = K.select(lk.locations.map(function (x) { return [x.id, x.name]; }), e.location_id); F.manager_id = K.select([['', T('No manager')]].concat(lk.managers.map(function (x) { return [x.id, x.name]; })), e.manager_id);
    F.pay_type = K.select([['salary', T('Salary (per year)')], ['hourly', T('Hourly')]], e.pay_type);
    var body = h('div', {class: 'form-grid'}, K.field(T('Full name'), inp('name', e.name)), K.field(T('Email'), inp('email', e.email, {type: 'email'})), K.field(T('Phone'), inp('phone', e.phone)), K.field(T('Department'), F.dept_id), K.field(T('Role'), F.role_id), K.field(T('Location'), F.location_id), K.field(T('Manager'), F.manager_id), K.field(T('Pay type'), F.pay_type),
      K.field(T('Rate in dollars'), inp('rate', e.rate_cents / 100, {type: 'number', step: '0.01', min: '0'})), K.field(T('Hire date'), inp('hired', e.hired, {type: 'date'})), K.field(T('Kiosk PIN (4 digits)'), inp('pin', e.pin || '', {maxlength: 4})), K.field(T('Admin access'), (F.is_admin = K.select([['0', T('No')], ['1', T('Yes')]], e.is_admin ? '1' : '0'))));
    var m = K.modal(p ? T('Edit person') : T('Add person'), body, [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(T('Save'), 'primary', function () {
      var b = {name: F.name.value, email: F.email.value, phone: F.phone.value, dept_id: +F.dept_id.value, role_id: +F.role_id.value, location_id: +F.location_id.value, manager_id: F.manager_id.value ? +F.manager_id.value : null, pay_type: F.pay_type.value, rate_cents: Math.round(parseFloat(F.rate.value || '0') * 100), hired: F.hired.value, is_admin: +F.is_admin.value};
      if (F.pin.value) b.pin = F.pin.value; if (p) b.id = p.id;
      PT.post('employee/save', b).then(function (r) { m.close(); PT.done(T('Saved')); if (!p && r && r.id) PT.go('a/person/' + r.id); }).catch(K.fail);
    })], {wide: true});
  }

  /* ---------------------------------------------------------- person / profile */
  PT.A.person = function (root) { PT.profilePage(root, parseInt(PT.arg(2), 10) || 1, false); };
  PT.profilePage = function (root, id, mine) {
    Promise.all([PT.get('profile', {id: id}), PT.get('lookups')]).then(function (r) {
      var p = r[0], lk = r[1], e = p.employee, a = p.attendance;
      root.appendChild(PT.title(e.name, p.title + ' \u00B7 ' + p.dept + ' \u00B7 ' + p.location,
        mine ? null : h('div', {class: 'row'}, K.btn(T('Edit'), 'ghost', function () { personForm(p.employee, lk); }, 'edit'),
          e.status === 'active' ? K.btn(T('End employment'), 'danger', function () { K.confirm(T('End employment'), e.name + ': ' + T('they will no longer appear in new payroll runs.'), T('End employment'), function () { PT.post('employee/terminate', {id: e.id}).then(function () { PT.done(T('Done')); }).catch(K.fail); }, true); })
            : K.btn(T('Reinstate'), 'primary', function () { PT.post('employee/reinstate', {id: e.id}).then(function () { PT.done(T('Done')); }).catch(K.fail); }))));
      root.appendChild(h('div', {class: 'kpis'},
        PT.kpi(T('On-time rate'), PT.n(a.on_time_rate, 0) + '%', a.late_count + ' ' + T('late arrivals') + ' (' + a.late_minutes + ' min)', '#1B7F4B'),
        PT.kpi(T('Days worked'), a.worked_days + ' / ' + a.scheduled_days, a.absent_days + ' ' + T('absent'), '#0A8080'),
        PT.kpi(T('Leave days'), String(a.leave_days), '', '#8E4EC6'),
        PT.kpi(e.pay_type === 'salary' ? T('Salary') : T('Hourly rate'), e.pay_type === 'salary' ? PT.m0(e.rate_cents) : PT.m(e.rate_cents), e.pay_type === 'salary' ? T('per year') : T('per hour'), '#F45D48')));
      var facts = K.card(T('Details'), h('div', null, [[T('Employee code'), e.code], [T('Email'), e.email], [T('Phone'), e.phone], [T('Manager'), p.manager], [T('Hired'), PT.dmy(e.hired)], [T('Emergency contact'), e.emergency_contact || '-'], [T('Status'), e.status === 'active' ? T('Active') : T('Left')]].map(function (x) { return h('div', {class: 'sumrow'}, h('span', {class: 'muted'}, x[0]), h('b', null, x[1])); })));
      var bal = K.card(T('Time off balances'), h('div', null, p.balances.map(function (b) { return h('div', {class: 'sumrow'}, h('span', null, h('i', {class: 'dot', style: {background: b.color}}), b.name), h('b', null, PT.n(b.available / 8, 1) + ' ' + T('days'))); }),
        mine ? null : K.btn(T('Adjust balance'), 'ghost sm', function () { adjustBalance(e, lk, p.balances); })));
      var ben = K.card(T('Benefits'), p.enrollments.length ? h('div', {class: 'list'}, p.enrollments.map(function (x) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, x.name), h('small', null, x.kind + (x.pct ? ' \u00B7 ' + x.pct + '%' : ''))), h('b', null, PT.m(x.employee_cents) + ' / ' + T('period'))); })) : PT.empty('gift', T('No benefits yet'), ''), h('a', {class: 'btn ghost sm', href: '#/' + (mine ? 'e/me' : 'a/benefits')}, T('Open benefits')));
      var pay = K.card(T('Payslips'), K.table({rows: p.payslips, pageSize: 6, empty: T('No payslips yet'), onRow: function (x) { PT.go((mine ? 'e/pay/' : 'a/payslip/') + x.code); }, cols: [{key: 'label', label: T('Period')}, {key: 'gross_cents', label: T('Gross'), align: 'r', render: function (x) { return PT.m(x.gross_cents); }}, {key: 'net_cents', label: T('Net'), align: 'r', render: function (x) { return h('b', null, PT.m(x.net_cents)); }}]}));
      var team = p.reports && p.reports.length ? K.card(T('Direct reports'), h('div', {class: 'list'}, p.reports.map(function (x) { return h('div', {class: 'item', style: {cursor: 'pointer'}, onclick: function () { PT.go((mine ? 'e/me' : 'a/person/' + x.id)); }}, K.avatar(x.name, 28), h('div', {class: 'grow'}, h('b', null, x.name), h('small', null, x.code))); }))) : null;
      var enr = !mine ? null : null;
      root.appendChild(h('div', {class: 'grid cols-main'}, h('div', {class: 'stack'}, pay, ben), h('div', {class: 'stack'}, facts, bal, team, enr)));
    }).catch(K.fail);
  };
  function adjustBalance(e, lk, bals) {
    var ty = K.select(lk.types.map(function (t) { return [t.id, t.name]; }), lk.types[0].id), hrs = K.input({type: 'number', step: '1', value: 0});
    function cur() { var b = bals.filter(function (x) { return String(x.type_id) === String(ty.value); })[0]; hrs.value = b ? b.hours : 0; } ty.onchange = cur; cur();
    var m = K.modal(T('Adjust balance'), h('div', {class: 'stack'}, K.field(T('Type'), ty), K.field(T('New balance in hours'), hrs)), [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(T('Save'), 'primary', function () { PT.post('timeoff/balance', {emp_id: e.id, type_id: +ty.value, hours: parseFloat(hrs.value)}).then(function () { m.close(); PT.done(T('Balance updated')); }).catch(K.fail); })]);
  }

  /* ---------------------------------------------------------- timesheets */
  PT.A.timesheets = function (root) {
    var today = K.today(), f = {start: K.addDays(today, -120), end: today, status: 'pending', dept_id: '', q: ''}, box = h('div'), sel = {};
    root.appendChild(PT.title(T('Timesheets'), T('Review, fix and approve time. Approved periods are locked once payroll is approved.'), h('div', {class: 'row'}, K.btn(T('Add entry'), 'ghost', function () { entryForm(null); }, 'plus'), K.btn(T('Approve everything shown'), 'primary', function () { PT.post('entry/approve-all', {start: f.start, end: f.end}).then(function (r) { PT.done(T('Entries approved')); PT.loadWho(); }).catch(K.fail); }, 'check'))));
    PT.get('lookups').then(function (lk) {
      var st = PT.chips([['pending', T('Pending')], ['approved', T('Approved')], ['', T('All')]], 'pending', function (v) { f.status = v; load(); });
      var dept = K.select([['', T('All departments')]].concat(lk.departments.map(function (x) { return [x.id, x.name]; })), ''), q = K.input({type: 'search', placeholder: T('Search by name')});
      var from = K.input({type: 'date', value: f.start}), to = K.input({type: 'date', value: f.end}), t;
      dept.onchange = function () { f.dept_id = dept.value; load(); }; q.oninput = function () { clearTimeout(t); t = setTimeout(function () { f.q = q.value; load(); }, 250); };
      from.onchange = function () { f.start = from.value; load(); }; to.onchange = function () { f.end = to.value; load(); };
      root.appendChild(st); root.appendChild(h('div', {class: 'row'}, from, to, dept, q)); root.appendChild(box); load();
    }).catch(K.fail);
    function load() {
      PT.get('entries', f).then(function (rows) {
        K.clear(box); sel = {};
        var open = rows.filter(function (r) { return r.open; }).length, late = rows.filter(function (r) { return r.late_min > 0; }).length;
        box.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Entries'), String(rows.length), '', '#0A8080'), PT.kpi(T('Hours'), PT.hm(rows.reduce(function (a, r) { return a + r.minutes; }, 0)), '', '#F45D48'), PT.kpi(T('Late (entries in this window)'), String(late), '', '#C62828'), PT.kpi(T('Still clocked in'), String(open), '', '#E5A100')));
        var bar = h('div', {class: 'row'}, K.btn(T('Approve selected'), 'primary sm', function () { var ids = Object.keys(sel).filter(function (k) { return sel[k]; }).map(Number); if (!ids.length) return K.toast(T('Select entries first')); PT.post('entry/status', {ids: ids, status: 'approved'}).then(function () { PT.done(T('Approved')); PT.loadWho(); }).catch(K.fail); }, 'check'),
          K.btn(T('Mark selected pending'), 'ghost sm', function () { var ids = Object.keys(sel).filter(function (k) { return sel[k]; }).map(Number); if (!ids.length) return; PT.post('entry/status', {ids: ids, status: 'pending'}).then(function () { PT.done(); }).catch(K.fail); }));
        var tb = K.table({rows: rows, pageSize: 14, empty: T('Nothing to review'), onRow: null, cols: [
          {key: 'id', label: '', noSort: true, render: function (r) { var c = h('input', {type: 'checkbox', 'aria-label': 'Select', onclick: function (e) { e.stopPropagation(); sel[r.id] = c.checked; }}); return c; }},
          {key: 'name', label: T('Person'), render: function (r) { return h('span', {class: 'row'}, K.avatar(r.name, 24), r.name); }},
          {key: 'day', label: T('Day'), render: function (r) { return PT.day(r.day); }}, {key: 'clock_in', label: T('In'), render: function (r) { return PT.time(r.clock_in); }},
          {key: 'clock_out', label: T('Out'), render: function (r) { return r.clock_out ? PT.time(r.clock_out) : K.badge(T('Open'), 'info'); }},
          {key: 'minutes', label: T('Hours'), align: 'r', render: function (r) { return PT.hm(r.minutes); }},
          {key: 'sched_min', label: T('Scheduled'), align: 'r', render: function (r) { return r.sched_start ? PT.time(r.sched_start) + ' - ' + PT.time(r.sched_end) : K.badge(T('No shift'), 'info'); }},
          {key: 'diff_min', label: T('Against shift'), align: 'r', render: function (r) {
            if (r.diff_min === null || r.diff_min === undefined) return '';
            var d = r.diff_min, sign = d > 0 ? '+' : d < 0 ? '-' : '';
            return K.badge(sign + PT.hm(Math.abs(d)), d < 0 ? 'warn' : d > 0 ? 'ok' : 'info');
          }},
          {key: 'late_min', label: T('Late'), render: function (r) { return r.late_min > 0 ? K.badge(r.late_min + ' min', 'bad') : ''; }},
          {key: 'status', label: T('Status'), render: function (r) { return PT.statusBadge(r.status); }},
          {key: 'x', label: '', noSort: true, render: function (r) { return h('span', {class: 'row'}, K.btn(T('Edit'), 'ghost sm', function () { entryForm(r); }), r.locked ? K.badge(T('Locked'), 'info') : null); }}]});
        box.appendChild(K.card(T('Time entries'), h('div', {class: 'stack'}, bar, tb), K.btn(T('Export CSV'), 'ghost sm', function () { K.csv('timesheets.csv', ['Code', 'Name', 'Day', 'In', 'Out', 'Break', 'Minutes', 'Scheduled start', 'Scheduled end', 'Against shift (min)', 'Status'], rows.map(function (r) { return [r.code, r.name, r.day, r.clock_in, r.clock_out, r.break_min, r.minutes, r.sched_start || '', r.sched_end || '', r.diff_min === null || r.diff_min === undefined ? '' : r.diff_min, r.status]; })); }, 'download')));
      }).catch(K.fail);
    }
  };
  function entryForm(r) {
    PT.get('employees', {status: 'active'}).then(function (emps) {
      var who = K.select(emps.map(function (x) { return [x.id, x.name]; }), r ? r.emp_id : emps[0].id), a = K.input({type: 'datetime-local', value: r ? r.clock_in : K.today() + 'T09:00'}), b = K.input({type: 'datetime-local', value: r && r.clock_out ? r.clock_out : K.today() + 'T17:30'}), br = K.input({type: 'number', value: r ? r.break_min : 30}), note = K.input({value: r ? r.note : '', placeholder: r ? T('Why is this being corrected?') : ''});
      if (r) who.disabled = true;
      var audit = h('div');
      var acts = [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), r && !r.locked ? K.btn(T('Delete'), 'danger', function () { PT.post('entry/delete', {id: r.id}).then(function () { m.close(); PT.done(T('Deleted')); }).catch(K.fail); }) : null,
        K.btn(T('Save'), 'primary', function () { var body = {clock_in: a.value, clock_out: b.value, break_min: +br.value, note: note.value}; if (r) body.id = r.id; else body.emp_id = +who.value; PT.post(r ? 'entry/edit' : 'entry/add', body).then(function () { m.close(); PT.done(T('Saved')); }).catch(K.fail); })];
      var m = K.modal(r ? T('Edit time entry') : T('Add time entry'), h('div', {class: 'stack'}, K.field(T('Person'), who), h('div', {class: 'form-grid'}, K.field(T('Clock in'), a), K.field(T('Clock out'), b), K.field(T('Break (minutes)'), br), K.field(r ? T('Reason for the correction') : T('Note'), note)), audit), acts);
      if (r) PT.get('entry/audit', {id: r.id}).then(function (l) { if (l.length) audit.appendChild(h('div', null, h('h4', null, T('History')), h('div', {class: 'list'}, l.map(function (x) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, x.action), h('small', null, x.actor + ' \u00B7 ' + PT.stamp(x.at) + (x.detail ? ' \u00B7 ' + x.detail : '')))); })))); }).catch(function () {});
    }).catch(K.fail);
  }
})();
