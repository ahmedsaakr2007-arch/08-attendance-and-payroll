/* PayTime web app, part 6: reports, benefits, holidays, settings and the activity log. */
(function () {
  'use strict';
  var h = K.h, PT = window.PT, T = function (t) { return PT.T(t); };

  PT.A.reports = function (root) {
    var today = K.today(), f = {start: today.slice(0, 8) + '01', end: today}, box = h('div');
    root.appendChild(PT.title(T('Reports'), T('Hours, overtime, labor cost, lateness and leave for any date range.')));
    var a = K.input({type: 'date', value: f.start}), b = K.input({type: 'date', value: f.end});
    a.onchange = function () { f.start = a.value; load(); }; b.onchange = function () { f.end = b.value; load(); };
    root.appendChild(h('div', {class: 'row'}, K.field(T('From'), a), K.field(T('To'), b)));
    root.appendChild(box); load();
    function load() {
      PT.get('reports', f).then(function (d) {
        K.clear(box); var t = d.totals, wd = [T('Sun'), T('Mon'), T('Tue'), T('Wed'), T('Thu'), T('Fri'), T('Sat')];
        box.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Hours worked'), PT.n(t.hours, 0), '', '#0A8080'), PT.kpi(T('Overtime hours'), PT.n(t.ot, 0), PT.n(t.hours ? 100 * t.ot / t.hours : 0, 1) + '%', '#F45D48'), PT.kpi(T('Late arrivals'), String(t.late), '', '#C62828'), PT.kpi(T('Absent days'), String(t.absent), '', '#8E4EC6'), PT.kpi(T('Labor cost (last run)'), PT.m0(t.gross + t.employer), '', '#E5A100')));
        box.appendChild(h('div', {class: 'grid cols-2'},
          K.card(T('Daily hours'), K.line(d.daily.map(function (x) { return {label: PT.dm(x.day), value: x.hours}; }))),
          K.card(T('Hours by department'), PT.barRows(d.by_dept.map(function (x) { return {label: x.name, value: x.hours, color: x.color}; }), null, function (v) { return PT.n(v, 0) + ' h'; })),
          K.card(T('Labor cost by department'), h('div', {class: 'row', style: {alignItems: 'center'}}, K.donut(d.labor.map(function (x) { return {label: x.name, value: x.gross + x.employer, color: x.color}; }), {center: K.num(d.labor.reduce(function (a, x) { return a + x.gross + x.employer; }, 0) / 100, {notation: 'compact', style: 'currency', currency: 'USD', maximumFractionDigits: 1})}), K.legend(d.labor.map(function (x) { return {label: x.name + ' ' + PT.m0(x.gross + x.employer), color: x.color}; })))),
          K.card(T('Late arrivals by weekday'), K.bars(d.late_by_weekday.map(function (x) { return {label: wd[x.wd], value: x.n, color: '#C62828'}; }))),
          K.card(T('Time off taken'), d.leave.length ? PT.barRows(d.leave.map(function (x) { return {label: x.name, value: x.hours / 8, color: x.color}; }), null, function (v) { return PT.n(v, 1) + ' ' + T('days'); }) : PT.empty('sun', T('No time off in this range'), ''))));
        box.appendChild(K.card(T('By person'), K.table({rows: d.employees, pageSize: 12, search: true, onRow: function (r) { PT.go('a/person/' + r.id); }, cols: [
          {key: 'name', label: T('Person'), render: function (r) { return h('span', null, h('i', {class: 'dot', style: {background: r.color}}), r.name); }}, {key: 'dept', label: T('Department')},
          {key: 'hours', label: T('Hours'), align: 'r', render: function (r) { return PT.n(r.hours, 1); }}, {key: 'ot', label: T('OT'), align: 'r', render: function (r) { return PT.n(r.ot, 1); }},
          {key: 'late_count', label: T('Late'), align: 'r'}, {key: 'absent_days', label: T('Absent'), align: 'r'},
          {key: 'on_time_rate', label: T('On time'), align: 'r', render: function (r) { return K.badge(PT.n(r.on_time_rate, 0) + '%', r.on_time_rate >= 90 ? 'ok' : r.on_time_rate >= 75 ? 'warn' : 'bad'); }}]}),
          K.btn(T('Export CSV'), 'ghost sm', function () { K.csv('report.csv', ['Code', 'Name', 'Department', 'Hours', 'OT', 'Late', 'Absent'], d.employees.map(function (r) { return [r.code, r.name, r.dept, r.hours, r.ot, r.late_count, r.absent_days]; })); }, 'download')));
      }).catch(K.fail);
    }
  };

  PT.A.benefits = function (root) {
    root.appendChild(PT.title(T('Benefits'), T('Plans that come out of pay before or after tax. The employer share is a company cost.')));
    PT.get('plans').then(function (plans) {
      var colors = {health: '#0A8080', dental: '#2BABAD', vision: '#8E4EC6', retirement: '#F45D48', life: '#E5A100'};
      root.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Plans'), String(plans.length), '', '#0A8080'), PT.kpi(T('Enrolled'), String(plans.reduce(function (a, p) { return a + p.members; }, 0)), '', '#F45D48'), PT.kpi(T('Employer cost per period'), PT.m0(plans.reduce(function (a, p) { return a + p.members * p.employer_cents; }, 0)), '', '#E5A100')));
      root.appendChild(h('div', {class: 'grid cols-3'}, plans.map(function (p) {
        return h('div', {class: 'card'}, h('div', {class: 'row'}, h('i', {class: 'dot', style: {background: colors[p.kind] || '#6C6C72'}}), h('h3', null, p.name), K.badge(p.pretax ? T('Before tax') : T('After tax'), p.pretax ? 'ok' : '')),
          h('div', {class: 'sumrow'}, h('span', {class: 'muted'}, T('Employee pays')), h('b', null, p.pct ? p.pct + '%' : PT.m(p.employee_cents))), h('div', {class: 'sumrow'}, h('span', {class: 'muted'}, T('Employer pays')), h('b', null, p.match_pct ? T('matches') + ' ' + p.match_pct + '%' : PT.m(p.employer_cents))),
          h('div', {class: 'sumrow'}, h('span', {class: 'muted'}, T('Members')), h('b', null, String(p.members))),
          K.btn(T('Enroll someone'), 'ghost sm', function () { enroll(p); }, 'plus'));
      })));
    }).catch(K.fail);
  };
  function enroll(p) {
    PT.get('employees', {status: 'active'}).then(function (emps) {
      var who = K.select(emps.map(function (x) { return [x.id, x.name]; }), emps[0].id), pct = K.input({type: 'number', value: p.kind === 'retirement' ? 5 : 0, step: '0.5'});
      var m = K.modal(T('Enroll in') + ' ' + p.name, h('div', {class: 'stack'}, K.field(T('Person'), who), p.kind === 'retirement' ? K.field(T('Contribution percent'), pct) : null), [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(T('Enroll'), 'primary', function () { PT.post('enroll', {emp_id: +who.value, plan_id: p.id, pct: parseFloat(pct.value || '0')}).then(function () { m.close(); PT.done(T('Enrolled')); }).catch(K.fail); })]);
    }).catch(K.fail);
  }

  PT.A.holidays = function (root) {
    PT.get('holidays').then(function (rows) {
      var day = K.input({type: 'date'}), name = K.input({placeholder: T('Holiday name')}), paid = h('input', {type: 'checkbox'}); paid.checked = true;
      root.appendChild(PT.title(T('Holidays'), T('Paid holidays pay the holiday multiplier when someone works and cover scheduled hours when they do not.')));
      root.appendChild(h('div', {class: 'grid cols-main'}, K.card(T('Company holidays'), K.table({rows: rows, pageSize: 12, empty: T('No holidays yet'), cols: [{key: 'day', label: T('Date'), render: function (r) { return PT.dayLong(r.day); }}, {key: 'name', label: T('Name')}, {key: 'paid', label: T('Paid'), render: function (r) { return K.badge(r.paid ? T('Paid') : T('Unpaid'), r.paid ? 'ok' : ''); }},
        {key: 'x', label: '', noSort: true, render: function (r) { return K.btn(T('Remove'), 'ghost sm', function () { PT.post('holiday/delete', {day: r.day}).then(function () { PT.done(T('Removed')); }).catch(K.fail); }); }}]})),
        K.card(T('Add a holiday'), h('div', {class: 'stack'}, K.field(T('Date'), day), K.field(T('Name'), name), h('label', {class: 'row'}, paid, T('Paid holiday')), K.btn(T('Add'), 'primary', function () { PT.post('holiday/save', {day: day.value, name: name.value, paid: paid.checked}).then(function () { PT.done(T('Holiday saved')); }).catch(K.fail); }, 'plus')))));
    }).catch(K.fail);
  };

  PT.A.settings = function (root) {
    PT.get('settings').then(function (s) {
      var r = s.rules, inputs = {};
      var FIELDS = [
        ['grace_min', T('Grace period before a clock-in counts as late'), 'min', 'R7', 0, 120, 1],
        ['daily_ot', T('Daily overtime after'), 'h', 'R4', 1, 24, 0.5],
        ['daily_dt', T('Double time after'), 'h', 'R5', 1, 24, 0.5],
        ['weekly_ot', T('Weekly overtime after'), 'h', 'R4', 1, 168, 1],
        ['ot_mult', T('Overtime pay'), 'x', 'R4', 1, 5, 0.1],
        ['dt_mult', T('Double time pay'), 'x', 'R5', 1, 5, 0.1],
        ['holiday_mult', T('Holiday work pay'), 'x', 'R6', 1, 5, 0.1],
        ['round_min', T('Clock times round to'), 'min', 'R8', 1, 60, 1],
        ['auto_break_after_h', T('Automatic unpaid break after'), 'h', 'R3', 0, 24, 0.5],
        ['auto_break_min', T('Automatic unpaid break length'), 'min', 'R3', 0, 240, 5],
        ['social_pct', T('Employee social insurance'), '%', 'R15', 0, 60, 0.5],
        ['employer_social_pct', T('Employer social insurance'), '%', 'R15', 0, 60, 0.5]
      ];
      var rows = FIELDS.map(function (f) {
        var inp = K.input({type: 'number', step: String(f[6]), min: String(f[4]), max: String(f[5]), value: String(r[f[0]]), 'aria-label': f[1]});
        inputs[f[0]] = inp;
        return h('div', {class: 'sumrow'}, h('span', null, f[1]),
          h('span', {class: 'row'}, inp, h('small', {class: 'muted'}, f[2])));
      });
      var company = K.input({value: s.company, 'aria-label': T('Company')});
      var save = K.btn(T('Save rules'), 'primary sm', function () {
        var rules = {};
        Object.keys(inputs).forEach(function (k) { rules[k] = inputs[k].value; });
        PT.post('settings/save', {company: company.value, rules: rules}).then(function (out) {
          PT.done(T('Pay rules saved'));
          Object.keys(inputs).forEach(function (k) { inputs[k].value = String(out.rules[k]); });
        }).catch(K.fail);
      }, 'check');
      root.appendChild(PT.title(T('Settings'), s.company + ' \u00B7 ' + T('The pay rules every calculation follows.')));
      var rulesCard = K.card(T('Pay rules'), h('div', null,
        h('div', {class: 'sumrow'}, h('span', null, T('Company name')), company),
        rows,
        h('p', {class: 'muted'}, T('These rules are used the moment they are saved: late flags, overtime, breaks, rounding, tax and social insurance all read them.')),
        save));
      var bracketRows = s.brackets.map(function (b, i) {
        var nxt = s.brackets[i + 1];
        return h('div', {class: 'sumrow'}, h('span', null, PT.m0(b.from_cents) + (nxt ? ' - ' + PT.m0(nxt.from_cents) : '+')), h('b', null, b.rate_pct + '%'));
      });
      var bracketsCard = K.card(T('Income tax brackets (per period, annualised)'), h('div', null, bracketRows));
      root.appendChild(h('div', {class: 'grid cols-2'}, rulesCard, bracketsCard));
      root.appendChild(K.card(T('Announcements'), h('p', {class: 'muted'}, T('Post news to every employee home page.')), K.btn(T('New announcement'), 'primary sm', PT.postAnnouncement, 'plus')));
    }).catch(K.fail);
  };

  PT.A.activity = function (root) {
    root.appendChild(PT.title(T('Activity'), T('Who did what, newest first. Every approval, edit and payroll step is logged.')));
    PT.get('activity').then(function (rows) {
      root.appendChild(K.card(rows.length + ' ' + T('events'), K.table({rows: rows, pageSize: 15, search: true, cols: [{key: 'at', label: T('When'), render: function (r) { return PT.stamp(r.at); }}, {key: 'actor', label: T('Who')}, {key: 'action', label: T('Action')}, {key: 'detail', label: T('Detail')}]})));
    }).catch(K.fail);
  };

  /* employees can also enroll themselves in a plan from their profile */
  var baseMe = PT.E.me;
  PT.E.me = function (root) {
    baseMe(root);
    PT.get('plans').then(function (plans) {
      root.appendChild(K.card(T('Benefit plans you can join'), h('div', {class: 'list'}, plans.map(function (p) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, p.name), h('small', null, p.kind + ' \u00B7 ' + PT.m(p.employee_cents) + ' / ' + T('period'))), K.btn(T('Join'), 'ghost sm', function () { PT.post('enroll', {plan_id: p.id, pct: p.kind === 'retirement' ? 5 : 0}).then(function () { PT.done(T('Enrolled')); }).catch(K.fail); })); }))));
    }).catch(function () {});
  };
})();
