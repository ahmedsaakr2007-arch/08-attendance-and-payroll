/* PayTime web app, part 4: the weekly schedule grid and time off (requests and team calendar). */
(function () {
  'use strict';
  var h = K.h, PT = window.PT, T = function (t) { return PT.T(t); };

  function hm(x) { try { return new Date(x.slice(0, 16)).toLocaleTimeString(K.locale(), {hour: 'numeric', minute: '2-digit', hour12: false}); } catch (e) { return x.slice(11, 16); } }
  function span(s) { return hm(s.start) + '-' + hm(s.end); }

  /* One grid used by both the admin planner and the employee view. */
  PT.scheduleGrid = function (box, d, o) {
    var days = []; for (var i = 0; i < 7; i++) days.push(K.addDays(d.start, i));
    var hol = {}; (d.holidays || []).forEach(function (x) { hol[x.day] = x.name; });
    var today = K.today();
    var grid = h('div', {class: 'sched', style: {gridTemplateColumns: '170px repeat(7, minmax(96px, 1fr))'}});
    grid.appendChild(h('div', {class: 'hd'}, d.scheduled_hours !== undefined ? PT.n(d.scheduled_hours, 0) + ' h' : ''));
    days.forEach(function (x) { grid.appendChild(h('div', {class: 'hd'}, PT.day(x), hol[x] ? h('small', {style: {display: 'block'}}, hol[x]) : null)); });
    var people = d.people.slice();
    if (o.me) people.sort(function (a, b) { return (b.id === o.me) - (a.id === o.me); });
    people.forEach(function (p) {
      grid.appendChild(h('div', {class: 'nm'}, K.avatar(p.name, 26), h('span', null, p.name, h('small', {style: {display: 'block'}, class: 'muted'}, p.title))));
      days.forEach(function (x) {
        var cell = h('div', {class: 'c' + (x === today ? ' today' : '') + (hol[x] ? ' hol' : '')});
        d.shifts.filter(function (s) { return s.emp_id === p.id && s.day === x; }).forEach(function (s) {
          cell.appendChild(h('div', {class: 'shiftb', style: {'--sc': s.color || '#0A8080'}, title: s.title, onclick: o.readonly ? null : function (e) { e.stopPropagation(); PT.shiftForm(d, p, x, s, o); }}, span(s), s.published ? null : h('small', {style: {display: 'block'}}, T('Draft'))));
        });
        (d.leaves || []).filter(function (l) { return l.emp_id === p.id && x >= l.start_day && x <= l.end_day; }).forEach(function (l) { cell.appendChild(h('div', {class: 'leaveb', style: {'--sc': l.color}}, l.name)); });
        if (!o.readonly) { cell.style.cursor = 'pointer'; cell.onclick = function () { PT.shiftForm(d, p, x, null, o); }; }
        grid.appendChild(cell);
      });
    });
    box.appendChild(h('div', {class: 'sched-wrap'}, grid));
    if (!d.shifts.length) box.appendChild(PT.empty('calendar', T('No shifts this week'), ''));
  };

  PT.shiftForm = function (d, p, day, s, o) {
    var a = K.input({type: 'time', value: s ? s.start.slice(11, 16) : '09:00'}), b = K.input({type: 'time', value: s ? s.end.slice(11, 16) : '17:30'}), note = K.input({value: s ? s.note : ''}), pub = h('input', {type: 'checkbox'});
    pub.checked = s ? !!s.published : true;
    var m = K.modal((s ? T('Edit shift') : T('New shift')) + ' \u00B7 ' + p.name + ' \u00B7 ' + PT.day(day), h('div', {class: 'stack'}, h('div', {class: 'form-grid'}, K.field(T('Start'), a), K.field(T('End'), b)), K.field(T('Note'), note), h('label', {class: 'row'}, pub, T('Published to the team'))), [
      K.btn(T('Cancel'), 'ghost', function () { m.close(); }),
      s ? K.btn(T('Delete'), 'danger', function () { PT.post('shift/delete', {id: s.id}).then(function () { m.close(); PT.done(T('Shift deleted')); }).catch(K.fail); }) : null,
      K.btn(T('Save'), 'primary', function () { PT.post('shift/save', {id: s ? s.id : 0, emp_id: p.id, day: day, start: a.value, end: b.value, note: note.value, published: pub.checked}).then(function () { m.close(); PT.done(T('Shift saved')); }).catch(K.fail); })]);
  };

  PT.A.schedule = function (root) {
    var start = PT.monday(), dept = '', box = h('div'), lk;
    function load() {
      PT.get('schedule', {start: start, dept_id: dept}).then(function (d) { K.clear(box); box.appendChild(h('div', {class: 'kpis'},
        PT.kpi(T('Shifts'), String(d.shifts.length), '', '#0A8080'), PT.kpi(T('Scheduled hours'), PT.n(d.scheduled_hours, 0), '', '#F45D48'),
        PT.kpi(T('Drafts'), String(d.shifts.filter(function (s) { return !s.published; }).length), T('not yet visible to staff'), '#E5A100'), PT.kpi(T('People on leave'), String((d.leaves || []).length), '', '#8E4EC6')));
        PT.scheduleGrid(box, d, {readonly: false}); }).catch(K.fail);
    }
    root.appendChild(PT.title(T('Schedule'), T('Click a cell to add a shift, click a shift to change it. Drafts stay hidden until you publish.'), h('div', {class: 'row'},
      K.btn(T('Copy last week'), 'ghost', function () { PT.post('schedule/copy', {from: K.addDays(start, -7), to: start}).then(function (r) { PT.done(T('Shifts copied')); }).catch(K.fail); }, 'swap'),
      K.btn(T('Publish week'), 'primary', function () { PT.post('schedule/publish', {start: start}).then(function () { PT.done(T('Week published')); }).catch(K.fail); }, 'check'))));
    PT.get('lookups').then(function (l) {
      lk = l; var sel = K.select([['', T('All departments')]].concat(l.departments.map(function (x) { return [x.id, x.name]; })), ''); sel.onchange = function () { dept = sel.value; load(); };
      root.appendChild(h('div', {class: 'row'}, K.btn('<', 'ghost sm', function () { start = K.addDays(start, -7); load(); }), K.btn(T('This week'), 'ghost sm', function () { start = PT.monday(); load(); }), K.btn('>', 'ghost sm', function () { start = K.addDays(start, 7); load(); }), sel));
      root.appendChild(box); load();
    }).catch(K.fail);
  };

  /* ---------------------------------------------------------- time off (admin) */
  PT.A.timeoff = function (root) {
    var status = 'pending', box = h('div'), cal = h('div'), month = K.today().slice(0, 7);
    root.appendChild(PT.title(T('Time off'), T('Approve or decline requests. Balances and the schedule update at once.'), K.btn(T('Add monthly accrual'), 'ghost', function () { K.confirm(T('Add monthly accrual'), T('Every active person receives this month\'s accrual once. Running it twice does nothing.'), T('Run accrual'), function () { PT.post('timeoff/accrue', {}).then(function (r) { PT.done(T('Accrual added')); }).catch(K.fail); }); }, 'plus')));
    root.appendChild(PT.tabs([['pending', T('Pending')], ['approved', T('Approved')], ['rejected', T('Declined')], ['', T('All')]], 'pending', function (v) { status = v; load(); }));
    root.appendChild(box); root.appendChild(cal);
    function load() {
      PT.get('timeoff', {status: status}).then(function (rows) {
        K.clear(box);
        box.appendChild(K.card(rows.length + ' ' + T('requests'), K.table({rows: rows, pageSize: 10, empty: T('No requests here'), cols: [
          {key: 'name', label: T('Person'), render: function (r) { return h('span', {class: 'row'}, K.avatar(r.name, 26), h('span', null, h('b', null, r.name), h('br'), h('small', {class: 'muted'}, r.reason))); }},
          {key: 'type', label: T('Type'), render: function (r) { return h('span', null, h('i', {class: 'dot', style: {background: r.color}}), r.type); }},
          {key: 'start_day', label: T('Dates'), render: function (r) { return PT.dm(r.start_day) + (r.end_day !== r.start_day ? ' - ' + PT.dm(r.end_day) : ''); }},
          {key: 'hours', label: T('Days'), render: function (r) { return PT.n(r.hours / 8, 1); }},
          {key: 'status', label: T('Status'), render: function (r) { return PT.statusBadge(r.status); }},
          {key: 'x', label: '', noSort: true, render: function (r) { return r.status === 'pending' ? h('span', {class: 'row'}, K.btn(T('Approve'), 'primary sm', function () { decide(r, true); }), K.btn(T('Decline'), 'danger sm', function () { decide(r, false); })) : ''; }}]})));
      }).catch(K.fail);
    }
    function decide(r, ok) {
      var note = K.input({placeholder: T('Optional note to the employee')});
      var m = K.modal((ok ? T('Approve') : T('Decline')) + ' \u00B7 ' + r.name, K.field(T('Note'), note), [K.btn(T('Cancel'), 'ghost', function () { m.close(); }), K.btn(ok ? T('Approve') : T('Decline'), ok ? 'primary' : 'danger', function () { PT.post('timeoff/decide', {id: r.id, approve: ok, note: note.value}).then(function () { m.close(); PT.done(ok ? T('Approved') : T('Declined')); PT.loadWho(); }).catch(K.fail); })]);
    }
    function loadCal() {
      PT.get('timeoff/calendar', {month: month}).then(function (d) {
        K.clear(cal);
        var marks = {};
        d.requests.filter(function (r) { return r.status !== 'rejected'; }).forEach(function (r) { for (var x = r.start_day; x <= r.end_day; x = K.addDays(x, 1)) marks[x] = (marks[x] || 0) + 1; });
        var list = h('div', {class: 'list'}, d.requests.filter(function (r) { return r.status === 'approved'; }).slice(0, 12).map(function (r) { return h('div', {class: 'item'}, h('i', {class: 'dot', style: {background: r.color}}), h('div', {class: 'grow'}, h('b', null, r.name), h('small', null, r.type + ' \u00B7 ' + PT.dm(r.start_day) + ' - ' + PT.dm(r.end_day)))); }));
        cal.appendChild(K.card(T('Team calendar'), h('div', {class: 'grid cols-2'}, K.calendar({month: month, marks: marks, onPick: function () {}, onMonth: function (dt) { month = K.iso(dt).slice(0, 7); loadCal(); }}), list)));
      }).catch(K.fail);
    }
    load(); loadCal();
  };
})();
