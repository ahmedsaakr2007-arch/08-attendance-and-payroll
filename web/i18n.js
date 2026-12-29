/* Chart label rename: the weekly card now covers the last seven days, so the key
   changed. Kept here rather than in the 785 KB data file so the change is one
   readable block instead of a whole-file rewrite. */
(function () {
  var D = window.I18N_DATA;
  if (!D || !D.data) return;
  var t = {'en':'Last 7 days','ar':'آخر 7 أيام','fa':'۷ روز اخیر','ur':'پچھلے 7 دن','ku':'7 ڕۆژی ڕابردوو','he':'7 הימים האחרונים','tr':'Son 7 gün','zh':'最近 7 天','ja':'過去7日間','ko':'최근 7일','hi':'पिछले 7 दिन','id':'7 hari terakhir','fr':'7 derniers jours','de':'Letzte 7 Tage','es':'Últimos 7 días','it':'Ultimi 7 giorni','pt':'Últimos 7 dias','ru':'Последние 7 дней','nl':'Afgelopen 7 dagen','uk':'Останні 7 днів'};
  Object.keys(t).forEach(function (k) { (D.data[k] = D.data[k] || {})['Last 7 days'] = t[k]; });
})();
/* Language switching: 20 interface languages, applied instantly, remembered by the browser.
   Needs i18n-data.js (names, rtl, data). Right-to-left languages flip the whole page. */
(function () {
  'use strict';
  var D = window.I18N_DATA || {names: {en: 'English'}, rtl: [], data: {}};
  var KEY = 'app_lang', lang = 'en';
  try { lang = localStorage.getItem(KEY) || (navigator.language || 'en').slice(0, 2); } catch (e) {}
  if (!D.names[lang]) lang = 'en';
  var ATTRS = ['placeholder', 'title', 'aria-label'], busy = false;
  var I18N = window.I18N = {names: D.names, lang: lang};
  /* A sentence is translated only when the table holds it in full, or when it matches
     one of the patterns below, which cover the sentences that carry a number or a name.
     Nothing is assembled from smaller words any more: a half-translated sentence reads
     as broken software, while an untranslated English one reads as a missing line. */
  var SENT = {
    ar: [
      [/^([\d,]+) pending time entries(?: \u00B7 ([\d,]+) still clocked in and not approvable yet)?$/,
        function (m) { return m[1] + ' \u0633\u062c\u0644 \u0648\u0642\u062a \u0628\u0627\u0646\u062a\u0638\u0627\u0631 \u0627\u0644\u0645\u0648\u0627\u0641\u0642\u0629' + (m[2] ? ' \u00B7 ' + m[2] + ' \u0645\u0627 \u0632\u0627\u0644\u0648\u0627 \u0641\u064a \u0627\u0644\u062f\u0648\u0627\u0645 \u0648\u0644\u0627 \u064a\u0645\u0643\u0646 \u0627\u0639\u062a\u0645\u0627\u062f\u0647\u0645 \u0628\u0639\u062f' : ''); }],
      [/^([\d,]+) time off requests are waiting for a decision$/,
        function (m) { return m[1] + ' \u0637\u0644\u0628 \u0625\u062c\u0627\u0632\u0629 \u0628\u0627\u0646\u062a\u0638\u0627\u0631 \u0642\u0631\u0627\u0631'; }],
      [/^([\d,]+) people are late today$/,
        function (m) { return m[1] + ' \u0645\u0648\u0638\u0641\u064b\u0627 \u0645\u062a\u0623\u062e\u0631\u0648\u0646 \u0627\u0644\u064a\u0648\u0645'; }],
      [/^([\d,]+) pending time entries inside the period being paid\. Approve them before you pay\.$/,
        function (m) { return m[1] + ' \u0633\u062c\u0644 \u0648\u0642\u062a \u062f\u0627\u062e\u0644 \u0627\u0644\u0641\u062a\u0631\u0629 \u0627\u0644\u0645\u0633\u062a\u062d\u0642\u0629 \u0628\u0627\u0646\u062a\u0638\u0627\u0631 \u0627\u0644\u0645\u0648\u0627\u0641\u0642\u0629. \u0627\u0639\u062a\u0645\u062f\u0647\u0627 \u0642\u0628\u0644 \u0627\u0644\u062f\u0641\u0639.'; }],
      [/^([\d,]+) people are still clocked in\.$/,
        function (m) { return m[1] + ' \u0645\u0627 \u0632\u0627\u0644\u0648\u0627 \u0641\u064a \u0627\u0644\u062f\u0648\u0627\u0645.'; }],
      [/^([\d,]+) not in$/,
        function (m) { return m[1] + ' \u063a\u064a\u0631 \u0645\u0648\u062c\u0648\u062f'; }],
      [/^Welcome, (.+)$/, function (m) { return '\u0645\u0631\u062d\u0628\u064b\u0627\u060c ' + m[1]; }],
      [/^Time off requests are waiting for your decision$/, function () { return '\u0637\u0644\u0628\u0627\u062a \u0627\u0644\u0625\u062c\u0627\u0632\u0629 \u0628\u0627\u0646\u062a\u0638\u0627\u0631 \u0642\u0631\u0627\u0631\u0643'; }],
      [/^Your payslip is ready for (.+)$/, function (m) { var d = (window.PT && PT.localizeDates) ? PT.localizeDates(m[1]) : m[1]; return '\u0642\u0633\u064a\u0645\u0629 \u0627\u0644\u062f\u0641\u0639 \u0627\u0644\u062e\u0627\u0635\u0629 \u0628\u0643 \u062c\u0627\u0647\u0632\u0629 \u0639\u0646 ' + d; }],
      [/^(\d+) min late$/, function (m) { return m[1] + ' \u062f\u0642\u064a\u0642\u0629 \u062a\u0623\u062e\u064a\u0631'; }]
    ]
  };
  function sent(s) {
    var list = SENT[lang]; if (!list) return null;
    for (var i = 0; i < list.length; i++) { var m = list[i][0].exec(s); if (m) return list[i][1](m); }
    return null;
  }
  /* A string made of several translated pieces joined by a separator: each piece must
     match the table on its own, otherwise the whole string stays English. */
  var EDGE = /^([\s\d.,:;()\-\u2013\/%+$#!?\u00b7\u2022*]*)([\s\S]*?)([\s\d.,:;()\-\u2013\/%+$#!?\u00b7\u2022*]*)$/;
  function chunk(x) {
    var e = EDGE.exec(x); if (!e || !e[2]) return x;
    var m = D.data[lang], t = m && m[e[2]];
    return t ? e[1] + t + e[3] : x;
  }
  function multi(s) {
    var parts = s.split(/( - | \u00B7 | \| |, | \u2014 )/), hit = false;
    for (var i = 0; i < parts.length; i += 2) {
      var p = parts[i], m = /^((?:[A-Z]{1,6}-?\d+[\w-]*\s+)+)([\s\S]+)$/.exec(p), pre = '';
      if (m) { pre = m[1]; p = m[2]; }
      var o = chunk(p);
      if (o !== p) { hit = true; parts[i] = pre + o; }
    }
    return hit ? parts.join('') : null;
  }
  function tr(s) {
    var m = D.data[lang]; if (m && m[s]) return m[s];
    var p = sent(s); if (p) return p;
    var o = multi(s);
    return o !== null && o !== s ? o : null;
  }
  I18N.t = function (s) { return lang === 'en' ? s : (tr(String(s).trim()) || s); };
  function doText(n) {
    var cur = n.nodeValue;
    if (n.__last !== cur) n.__en = cur;
    var orig = n.__en, trimmed = orig.trim();
    if (!trimmed) { n.__last = cur; return; }
    var out = orig;
    if (lang !== 'en') { var t = tr(trimmed); if (t) out = orig.replace(trimmed, t); }
    if (out !== cur) n.nodeValue = out;
    n.__last = out;
  }
  function doAttrs(el) {
    ATTRS.forEach(function (a) {
      var v = el.getAttribute && el.getAttribute(a); if (v === null || v === undefined) return;
      var k = '__en_' + a;
      if (el[k] === undefined || el['__last_' + a] !== v) el[k] = v;
      var out = el[k]; if (lang !== 'en') { var t = tr(el[k].trim()); if (t) out = t; }
      if (out !== v) el.setAttribute(a, out);
      el['__last_' + a] = out;
    });
  }
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1) return;
    var tag = root.tagName; if (tag === 'SCRIPT' || tag === 'STYLE') return;
    doAttrs(root);
    for (var c = root.firstChild; c; c = c.nextSibling) walk(c);
  }
  function apply() {
    busy = true;
    document.documentElement.lang = lang;
    var rtl = D.rtl.indexOf(lang) >= 0;
    document.documentElement.dir = rtl ? 'rtl' : 'ltr';
    walk(document.body); busy = false;
  }
  I18N.set = function (l) {
    lang = l; I18N.lang = l;
    try { localStorage.setItem(KEY, l); } catch (e) {}
    apply();
    if (window.K && K.refresh) K.refresh();
  };
  I18N.apply = apply;
  function start() {
    apply();
    new MutationObserver(function (muts) {
      if (busy) return; busy = true;
      muts.forEach(function (m) {
        if (m.type === 'childList') m.addedNodes.forEach(walk);
        else if (m.type === 'characterData') doText(m.target);
        else if (m.type === 'attributes') doAttrs(m.target);
      });
      busy = false;
    }).observe(document.body, {childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS});
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

/* Footer line, same mechanism: one key, nineteen languages. */
(function () {
  var D = window.I18N_DATA;
  if (!D || !D.data) return;
  var t = {
    'en': 'Payroll, timesheets and time off for small teams',
    'ar': 'كشوف المرتبات وسجلات الحضور والإجازات للفرق الصغيرة',
    'fa': 'حقوق و دستمزد، برگه\u200cهای زمان و مرخصی برای تیم\u200cهای کوچک',
    'ur': 'تنخواہ، ٹائم شیٹس اور چھٹیاں چھوٹی ٹیموں کے لیے',
    'ku': 'مووچە، کارتەکانی کات و مۆڵەت بۆ تیمە بچووکەکان',
    'he': 'שכר, דיווחי שעות וחופשות לצוותים קטנים',
    'tr': 'Küçük ekipler için bordro, puantaj ve izin',
    'zh': '面向小团队的薪资、工时与休假',
    'ja': '小規模チーム向けの給与・勤怠・休暇',
    'ko': '소규모 팀을 위한 급여, 근태, 휴가',
    'hi': 'छोटी टीमों के लिए वेतन, टाइमशीट और अवकाश',
    'id': 'Penggajian, absensi, dan cuti untuk tim kecil',
    'fr': 'Paie, feuilles de temps et congés pour petites équipes',
    'de': 'Lohn, Zeiterfassung und Urlaub für kleine Teams',
    'es': 'Nóminas, fichajes y vacaciones para equipos pequeños',
    'it': 'Paghe, presenze e ferie per piccoli team',
    'pt': 'Folha de pagamento, ponto e férias para equipes pequenas',
    'ru': 'Расчёт зарплаты, табели и отпуска для небольших команд',
    'nl': 'Loonadministratie, urenregistratie en verlof voor kleine teams',
    'uk': 'Розрахунок зарплати, табелі та відпустки для невеликих команд'
  };
  Object.keys(t).forEach(function (k) { (D.data[k] = D.data[k] || {})['Payroll, timesheets and time off for small teams'] = t[k]; });
})();
