/* PayTime web app, part 5: pay periods, the payroll run wizard, run detail, payslips and adjustments. */
(function () {
  'use strict';
  var h = K.h, PT = window.PT, T = function (t) { return PT.T(t); };

  function steps(cur) {
    var names = [T('1. Review hours'), T('2. Preview pay'), T('3. Approve'), T('4. Pay')];
    return h('div', {class: 'step'}, names.map(function (n, i) { return h('span', {class: i < cur ? 'done' : i === cur ? 'on' : ''}, n); }));
  }

  PT.A.payroll = function (root) {
    root.appendChild(PT.title(T('Payroll'), T('Pick a pay period, check the numbers, then create, approve and pay the run.'), K.btn(T('Add next period'), 'ghost', function () { PT.post('period/next', {}).then(function () { PT.done(T('Period added')); }).catch(K.fail); }, 'plus')));
    Promise.all([PT.get('periods'), PT.get('runs')]).then(function (r) {
      var periods = r[0], runs = r[1];
      var cur = periods.filter(function (p) { return p.status === 'open' && !p.run_id; }).sort(function (a, b) { return a.start_day < b.start_day ? -1 : 1; })[0];
      var hero = h('div');
      if (cur) {
        PT.get('preview', {period_id: cur.id}).then(function (pv) { hero.appendChild(previewCard(cur, pv)); }).catch(K.fail);
      } else hero.appendChild(K.card(T('Everything is paid'), PT.empty('check', T('No open pay period'), T('Add the next period to keep going.'))));
      root.appendChild(hero);
      var hist = K.card(T('Payroll runs'), K.table({rows: runs, pageSize: 8, empty: T('No payroll runs yet'), onRow: function (x) { PT.go('a/run/' + x.id); }, cols: [
        {key: 'label', label: T('Period'), render: function (x) { return PT.period(x); }}, {key: 'pay_day', label: T('Pay day'), render: function (x) { return PT.dmy(x.pay_day); }},
        {key: 'people', label: T('People'), align: 'r'}, {key: 'gross_cents', label: T('Gross'), align: 'r', render: function (x) { return PT.m0(x.gross_cents); }},
        {key: 'net_cents', label: T('Net'), align: 'r', render: function (x) { return h('b', null, PT.m0(x.net_cents)); }}, {key: 'employer_cost_cents', label: T('Total cost'), align: 'r', render: function (x) { return PT.m0(x.employer_cost_cents); }},
        {key: 'status', label: T('Status'), render: function (x) { return PT.statusBadge(x.status); }}]}));
      var per = K.card(T('Pay periods'), K.table({rows: periods, pageSize: 8, cols: [
        {key: 'label', label: T('Period'), render: function (x) { return PT.period(x); }}, {key: 'pay_day', label: T('Pay day'), render: function (x) { return PT.dm(x.pay_day); }},
        {key: 'pending_entries', label: T('Pending entries'), align: 'r', render: function (x) { return x.pending_entries ? K.badge(String(x.pending_entries), 'warn') : '0'; }},
        {key: 'status', label: T('Status'), render: function (x) { return PT.statusBadge(x.run_status || x.status); }},
        {key: 'x', label: '', noSort: true, render: function (x) { return x.run_id ? K.btn(T('Open run'), 'ghost sm', function () { PT.go('a/run/' + x.run_id); }) : K.btn(T('Adjustments'), 'ghost sm', function () { adjustments(x); }); }}]}));
      root.appendChild(h('div', {class: 'stack'}, hist, per));
    }).catch(K.fail);
  };

  function previewCard(p, pv) {
    var iss = pv.issues, tot = pv.totals, box = h('div');
    box.appendChild(steps(iss.pending.length || iss.open.length ? 0 : 1));
    var warn = h('div');
    if (iss.pending.length) warn.appendChild(h('a', {class: 'alert warn', href: '#/a/timesheets'}, K.icon('clock', 18), iss.pending.length + ' ' + T('pending time entries inside the period being paid. Approve them before you pay.')));
    if (iss.open.length) warn.appendChild(h('div', {class: 'alert bad'}, K.icon('alert', 18), iss.open.length + ' ' + T('people are still clocked in.')));
    if (iss.pending_leave) warn.appendChild(h('a', {class: 'alert warn', href: '#/a/timeoff'}, K.icon('sun', 18), iss.pending_leave + ' ' + T('time off requests need a decision.')));
    if (!warn.firstChild) warn.appendChild(h('div', {class: 'alert ok'}, K.icon('check', 18), T('No blockers. Hours are approved and ready.')));
    box.appendChild(warn);
    box.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('People'), String(tot.people), '', '#0A8080'), PT.kpi(T('Gross pay'), PT.m0(tot.gross), '', '#F45D48'), PT.kpi(T('Net pay'), PT.m0(tot.net), '', '#1B7F4B'), PT.kpi(T('Total cost'), PT.m0(tot.cost), T('with employer taxes and benefits'), '#E5A100')));
    box.appendChild(K.table({rows: pv.rows, pageSize: 8, onRow: function (r) { PT.go('a/person/' + r.emp_id); }, cols: [
      {key: 'name', label: T('Person'), render: function (r) { return h('span', {class: 'row'}, K.avatar(r.name, 24), r.name); }}, {key: 'hours', label: T('Hours'), align: 'r', render: function (r) { return PT.n(r.hours, 1); }},
      {key: 'ot_hours', label: T('Overtime'), align: 'r', render: function (r) { return r.ot_hours ? K.badge(PT.n(r.ot_hours, 1) + ' h', 'warn') : '-'; }},
      {key: 'gross_cents', label: T('Gross'), align: 'r', render: function (r) { return PT.m(r.gross_cents); }}, {key: 'deductions_cents', label: T('Deductions'), align: 'r', render: function (r) { return PT.m(r.deductions_cents); }},
      {key: 'net_cents', label: T('Net'), align: 'r', render: function (r) { return h('b', null, PT.m(r.net_cents)); }}]}));
    return K.card(T('Next payroll') + ': ' + PT.period(p) + ' \u00B7 ' + T('pay day') + ' ' + PT.dmy(p.pay_day), box, h('div', {class: 'row'},
      K.btn(T('Adjustments'), 'ghost sm', function () { adjustments(p); }, 'plus'),
      K.btn(T('Create payroll run'), 'guava', function () { PT.post('run/create', {period_id: p.id}).then(function (id) { PT.go('a/run/' + (typeof id === 'number' ? id : (id.id || id.run_id || id.run || ''))); }).catch(K.fail); }, 'wallet')));
  }

  function adjustments(p) {
    PT.get('adjustments', {period_id: p.id}).then(function (rows) { PT.get('employees', {status: 'active'}).then(function (emps) {
      var who = K.select(emps.map(function (x) { return [x.id, x.name]; }), emps[0].id), kind = K.select([['bonus', T('Bonus')], ['reimbursement', T('Reimbursement')], ['deduction', T('Deduction')]], 'bonus'), label = K.input({placeholder: T('Label, for example Q4 bonus')}), amt = K.input({type: 'number', step: '0.01', placeholder: '0.00'});
      var list = h('div');
      function draw(rs) { K.clear(list); list.appendChild(rs.length ? h('div', {class: 'list'}, rs.map(function (a) { return h('div', {class: 'item'}, h('div', {class: 'grow'}, h('b', null, a.name), h('small', null, a.kind + ' \u00B7 ' + a.label)), h('b', null, PT.m(a.amount_cents)), K.btn(T('Remove'), 'ghost sm', function () { PT.post('adjustment/delete', {id: a.id}).then(function () { m.close(); PT.done(T('Removed')); }).catch(K.fail); })); })) : h('p', {class: 'muted'}, T('No adjustments for this period yet.'))); }
      var m = K.modal(T('Adjustments') + ': ' + PT.period(p), h('div', {class: 'stack'}, list, h('div', {class: 'form-grid'}, K.field(T('Person'), who), K.field(T('Type'), kind), K.field(T('Label'), label), K.field(T('Amount in dollars'), amt))), [K.btn(T('Close'), 'ghost', function () { m.close(); }), K.btn(T('Add'), 'primary', function () { PT.post('adjustment/add', {emp_id: +who.value, period_id: p.id, kind: kind.value, label: label.value, amount_cents: Math.round(parseFloat(amt.value || '0') * 100)}).then(function () { m.close(); PT.done(T('Adjustment added')); }).catch(K.fail); })], {wide: true});
      draw(rows);
    }); }).catch(K.fail);
  }

  PT.A.run = function (root) {
    var id = parseInt(PT.arg(2), 10);
    PT.get('run', {id: id}).then(function (d) {
      var r = d.run, paid = r.status === 'paid', appr = r.status === 'approved', cur = paid ? 4 : appr ? 3 : 2;
      function act(path, msg, confirmText, danger) { return function () { var go = function () { PT.post(path, {id: id}).then(function () { PT.done(msg); PT.loadWho(); }).catch(K.fail); }; if (confirmText) K.confirm(msg, confirmText, T('Yes, continue'), go, danger); else go(); }; }
      var buttons = h('div', {class: 'row'});
      if (r.status === 'draft') { buttons.appendChild(K.btn(T('Recalculate'), 'ghost', act('run/recalc', T('Recalculated')), 'swap')); buttons.appendChild(K.btn(T('Delete draft'), 'danger', function () { K.confirm(T('Delete draft'), T('The draft is removed and the period opens again.'), T('Delete'), function () { PT.post('run/delete', {id: id}).then(function () { PT.go('a/payroll'); }).catch(K.fail); }, true); })); buttons.appendChild(K.btn(T('Approve payroll'), 'primary', act('run/approve', T('Approved'), T('Approving locks the hours of this period. Continue?')), 'check')); }
      if (appr) buttons.appendChild(K.btn(T('Pay employees'), 'guava', act('run/pay', T('Paid'), T('Mark every payslip as paid and notify employees?')), 'wallet'));
      root.appendChild(PT.title(T('Payroll run') + ': ' + PT.period(r), T('Pay day') + ' ' + PT.dmy(r.pay_day) + ' \u00B7 ' + T('created by') + ' ' + r.created_by, h('div', {class: 'row'}, PT.statusBadge(r.status), buttons)));
      var st = h('div', {class: 'step'}, [T('Draft'), T('Approved'), T('Paid')].map(function (n, i) { return h('span', {class: i < (paid ? 3 : appr ? 2 : 1) - 1 ? 'done' : i === (paid ? 2 : appr ? 1 : 0) ? 'on' : (i < (paid ? 2 : appr ? 1 : 0) ? 'done' : '')}, n); }));
      root.appendChild(st);
      root.appendChild(h('div', {class: 'kpis'}, PT.kpi(T('Gross pay'), PT.m0(r.gross_cents), '', '#F45D48'), PT.kpi(T('Deductions'), PT.m0(r.deductions_cents), '', '#E5A100'), PT.kpi(T('Net pay'), PT.m0(r.net_cents), '', '#1B7F4B'), PT.kpi(T('Total cost'), PT.m0(r.employer_cost_cents), T('with employer share'), '#0A8080')));
      if (d.issues.pending.length && r.status === 'draft') root.appendChild(h('a', {class: 'alert warn', href: '#/a/timesheets'}, K.icon('clock', 18), d.issues.pending.length + ' ' + T('time entries in this period are still pending.')));
      root.appendChild(K.card(d.payslips.length + ' ' + T('payslips'), K.table({rows: d.payslips, pageSize: 12, onRow: function (x) { PT.go('a/payslip/' + x.code); }, cols: [
        {key: 'name', label: T('Person'), render: function (x) { return h('span', {class: 'row'}, K.avatar(x.name, 24), h('span', null, x.name, h('br'), h('small', {class: 'muted'}, x.dept))); }},
        {key: 'regular_hours', label: T('Regular h'), align: 'r', render: function (x) { return PT.n(x.regular_hours, 1); }}, {key: 'ot_hours', label: T('OT h'), align: 'r', render: function (x) { return PT.n(x.ot_hours, 1); }},
        {key: 'rate_cents', label: T('Rate (hourly / annual)'), align: 'r', render: function (x) { return PT.m(x.rate_cents) + (x.pay_type === 'hourly' ? '/h' : '/yr'); }},
        {key: 'gross_cents', label: T('Gross'), align: 'r', render: function (x) { return PT.m(x.gross_cents); }},
        {key: 'deductions_cents', label: T('Deductions'), align: 'r', render: function (x) { return PT.m((x.pretax_cents || 0) + (x.tax_cents || 0) + (x.social_cents || 0) + (x.other_deductions_cents || 0)); }},
        {key: 'net_cents', label: T('Net'), align: 'r', render: function (x) { return h('b', null, PT.m(x.net_cents)); }}]}),
        K.btn(T('Export CSV'), 'ghost sm', function () { K.csv('payroll-' + r.start_day + '.csv', ['Code', 'Name', 'Pay type', 'Rate (hourly or annual)', 'Regular hours', 'Overtime hours', 'Gross', 'Pre-tax deductions', 'Tax', 'Social insurance', 'Other deductions', 'Total deductions', 'Net'], d.payslips.map(function (x) { return [x.emp_code, x.name, x.pay_type, x.rate_cents / 100, x.regular_hours, x.ot_hours, x.gross_cents / 100, x.pretax_cents / 100, x.tax_cents / 100, x.social_cents / 100, x.other_deductions_cents / 100, ((x.pretax_cents || 0) + (x.tax_cents || 0) + (x.social_cents || 0) + (x.other_deductions_cents || 0)) / 100, x.net_cents / 100]; })); }, 'download')));
    }).catch(K.fail);
  };

  /* A printable payslip for admin (a/payslip/CODE) and employee (e/pay/CODE) */
  PT.payslipPage = function (root, code, back) {
    PT.get('payslip', {code: code}).then(function (d) {
      var p = d.payslip, e = d.employee, L = d.lines;
      function group(kind) { return L.filter(function (x) { return x.kind === kind; }); }
      function tbl(title, rows, neg) {
        if (!rows.length) return null;
        return h('div', null, h('h3', null, title), h('table', null, h('thead', null, h('tr', null, h('th', null, T('Description')), h('th', {class: 'r'}, T('Qty')), h('th', {class: 'r'}, T('Rate')), h('th', {class: 'r'}, T('Amount')))),
          h('tbody', null, rows.map(function (x) { return h('tr', null, h('td', null, x.label), h('td', {class: 'r'}, PT.n(x.qty, 2)), h('td', {class: 'r'}, PT.m(x.rate_cents)), h('td', {class: 'r'}, (neg ? '-' : '') + PT.m(x.amount_cents))); }))));
      }
      root.appendChild(PT.title(T('Payslip'), PT.period(p), h('div', {class: 'row no-print'}, h('a', {class: 'btn ghost', href: back}, T('Back')), K.btn(T('Print or save as PDF'), 'primary', function () { window.print(); }, 'printer'))));
      root.appendChild(h('div', {class: 'payslip'},
        h('div', {class: 'row', style: {justifyContent: 'space-between'}}, h('div', null, h('h2', null, 'Northwind Logistics'), h('small', null, T('Payslip') + ' ' + p.code)), h('div', {style: {textAlign: 'end'}}, h('b', null, e.name), h('br'), h('small', null, e.code + ' \u00B7 ' + e.email))),
        h('div', {class: 'row', style: {margin: '12px 0'}}, h('small', null, T('Period') + ': ' + PT.dmy(p.start_day) + ' - ' + PT.dmy(p.end_day) + ' \u00B7 ' + T('Pay day') + ': ' + PT.dmy(p.pay_day) + ' \u00B7 ' + PT.statusBadge(p.run_status).textContent)),
        tbl(T('Earnings'), group('earning')), tbl(T('Before-tax deductions'), group('pretax'), true), tbl(T('Taxes'), group('tax').concat(group('social')), true), tbl(T('Other'), L.filter(function (x) { return ['earning', 'pretax', 'tax', 'social'].indexOf(x.kind) < 0; })),
        h('div', {class: 'sumrow'}, h('span', null, T('Hours worked')), h('b', null, PT.n(p.regular_hours + p.ot_hours + p.dt_hours + p.holiday_hours + p.pto_hours, 2) + ' h (' + PT.n(p.ot_hours, 2) + ' ' + T('overtime') + ')')),
        h('div', {class: 'sumrow'}, h('span', null, T('Gross pay')), h('b', null, PT.m(p.gross_cents))),
        h('div', {class: 'sumrow'}, h('span', null, T('Employer cost (not deducted)')), h('b', null, PT.m(p.employer_cents))),
        h('div', {class: 'net'}, h('span', null, T('Net pay')), h('b', null, PT.m(p.net_cents))),
        d.ytd ? h('p', {style: {marginTop: '12px'}}, h('small', null, T('Year to date') + ': ' + T('gross') + ' ' + PT.m(d.ytd.gross) + ' \u00B7 ' + T('tax') + ' ' + PT.m(d.ytd.tax) + ' \u00B7 ' + T('net') + ' ' + PT.m(d.ytd.net))) : null));
    }).catch(K.fail);
  };
  PT.A.payslip = function (root) { PT.payslipPage(root, PT.arg(2), '#/a/payroll'); };
})();
