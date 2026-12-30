/* Reading page: draws finished slides with the kit engine, wraps them for reading,
   adds chart tables and notes, and switches to the normal slide show on demand. */
(function () {
  'use strict';
  var dataEl = document.getElementById('share-data');
  if (!dataEl) return;
  var DATA;
  try { DATA = window.KIT_SHARE_DATA || JSON.parse(dataEl.textContent || '{}'); } catch (e) { return; }
  var DECK = DATA.deck || {};
  var NOTES = DATA.notes || {};
  var HEADINGS = DATA.headings || {};
  var UI = DATA.ui || {};
  var FACTS = DATA.facts || {};
  var PHONE = matchMedia('(max-width: 640px)');
  var entries = [];
  var byIndex = [];
  var origChart = null;
  var origDraws = [];
  var origEach = null;
  var origFit = null;
  var engineGuarded = false;
  var started = false;

  function make(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function plain(value) {
    try { return window.KIT.plain(value); } catch (e) { return String(value == null ? '' : value); }
  }

  function fmt(value, decimals) {
    try { return window.KIT.fmt(value, decimals); } catch (e) { return String(value); }
  }

  function word(key, fallback) {
    var value = UI[key];
    return typeof value === 'string' && value ? value : fallback;
  }

  function isNumber(value) {
    return typeof value === 'number' && Number.isFinite(value);
  }

  function factNumber(value) {
    try {
      if (window.KIT && typeof window.KIT.factNumber === 'function') {
        return window.KIT.factNumber(value);
      }
    } catch (e) {}
    if (isNumber(value)) return value;
    var parsed = Number(String(value == null ? '' : value).replace(/[^\d.+-]/g, ''));
    return Number.isFinite(parsed) ? parsed : null;
  }

  function neededDecimals(values) {
    var finite = values.filter(isNumber);
    var distinct = new Set(finite).size;
    for (var d = 0; d <= 12; d++) {
      var rounded = finite.map(function (v) { return Number(v.toFixed(d)); });
      var exact = finite.every(function (v, i) {
        return Math.abs(v - rounded[i]) <= 1e-9 * Math.max(1, Math.abs(v));
      });
      if (!exact) continue;
      if (new Set(rounded).size === distinct) return d;
    }
    return 12;
  }

  function decimalsOf(value) {
    var n = Number(value);
    if (!Number.isFinite(n)) return 0;
    var d = 0;
    while (d < 10 && Math.abs(n * Math.pow(10, d) - Math.round(n * Math.pow(10, d))) > 1e-8) d++;
    return d;
  }

  function fmtNum(value, opts) {
    opts = opts || {};
    if (!isNumber(value)) return '—';
    try { return window.KIT.formatNumber(value, opts); } catch (e) { return String(value); }
  }

  function numCell(value, dec, unit) {
    if (!isNumber(value)) return '—';
    return fmtNum(value, {decimals: dec, unit: unit});
  }

  function makeTable(heads, rows, caption) {
    var table = make('table');
    if (caption) table.appendChild(make('caption', '', caption));
    var thead = make('thead'), hr = make('tr');
    heads.forEach(function (head) {
      var th = make('th', '', head);
      th.setAttribute('scope', 'col');
      hr.appendChild(th);
    });
    thead.appendChild(hr);
    table.appendChild(thead);
    var tbody = make('tbody');
    rows.forEach(function (cells) {
      var tr = make('tr');
      cells.forEach(function (cell) {
        if (cell && cell.nodeType) tr.appendChild(cell);
        else tr.appendChild(make('td', '', cell == null ? '' : String(cell)));
      });
      tbody.appendChild(tr);
    });
    table.appendChild(tbody);
    return table;
  }

  function slideDecimals(slide) {
    var n = Number(slide.decimals);
    return Number.isFinite(n) && slide.decimals != null ? n : 0;
  }

  var FORMULA_FUNCTIONS = {
    min: function () { return Math.min.apply(null, arguments); },
    max: function () { return Math.max.apply(null, arguments); },
    abs: Math.abs, sqrt: Math.sqrt, exp: Math.exp, log: Math.log,
    pow: Math.pow, round: Math.round, floor: Math.floor, ceil: Math.ceil
  };
  var FORMULA_OPS = ['**', '===', '!==', '<=', '>=', '==', '!=', '+', '-', '*', '/',
    '^', '(', ')', '[', ']', ',', '?', ':', '<', '>'];

  function formulaSource(text) {
    return String(text == null ? '' : text).replace(/\{\{([\w-]+)\}\}/g, function (match, id) {
      var fact = FACTS[id];
      if (!fact) return match;
      var value = fact.value != null ? fact.value : fact.show;
      var number = Number(value);
      return Number.isFinite(number) ? String(number) : String(value);
    });
  }

  function formulaTokens(source) {
    var tokens = [], i = 0, n = source.length;
    var numberRe = /^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/;
    var nameRe = /^[A-Za-z_]\w*/;
    while (i < n) {
      if (/\s/.test(source.charAt(i))) { i++; continue; }
      var rest = source.slice(i);
      var m = numberRe.exec(rest);
      if (m) { tokens.push({k: 'num', v: Number(m[0])}); i += m[0].length; continue; }
      m = nameRe.exec(rest);
      if (m) { tokens.push({k: 'name', v: m[0]}); i += m[0].length; continue; }
      var raw = null;
      for (var q = 0; q < FORMULA_OPS.length; q++) {
        if (source.substr(i, FORMULA_OPS[q].length) === FORMULA_OPS[q]) {
          raw = FORMULA_OPS[q];
          break;
        }
      }
      if (!raw) throw new Error('formula');
      tokens.push({k: 'op', v: raw === '===' ? '==' : raw === '!==' ? '!=' : raw});
      i += raw.length;
    }
    return tokens;
  }

  function formulaParse(source) {
    var tokens = formulaTokens(source), at = 0;
    function peek() { return tokens[at]; }
    function isOp(list) {
      var t = peek();
      return !!t && t.k === 'op' && list.indexOf(t.v) >= 0;
    }
    function eat(op) { if (isOp([op])) { at++; return true; } return false; }
    function primary() {
      var t = peek();
      if (!t) throw new Error('formula');
      if (t.k === 'num') { at++; return ['num', t.v]; }
      if (t.k === 'name') {
        at++;
        if (isOp(['('])) {
          at++;
          var args = [];
          if (!isOp([')'])) {
            for (;;) { args.push(expr()); if (!eat(',')) break; }
          }
          if (!eat(')') || !FORMULA_FUNCTIONS[t.v]) throw new Error('formula');
          return ['call', t.v, args];
        }
        return ['var', t.v];
      }
      if (isOp(['(', '['])) {
        var open = t.v;
        at++;
        var inner = expr();
        if (!eat(open === '(' ? ')' : ']')) throw new Error('formula');
        return inner;
      }
      throw new Error('formula');
    }
    function power() {
      var left = primary();
      if (isOp(['^', '**'])) { at++; return ['bin', '^', left, unary()]; }
      return left;
    }
    function unary() {
      if (isOp(['+', '-'])) { var op = peek().v; at++; return ['un', op, unary()]; }
      return power();
    }
    function mul() {
      var left = unary();
      while (isOp(['*', '/'])) { var op = peek().v; at++; left = ['bin', op, left, unary()]; }
      return left;
    }
    function add() {
      var left = mul();
      while (isOp(['+', '-'])) { var op = peek().v; at++; left = ['bin', op, left, mul()]; }
      return left;
    }
    function compare() {
      var left = add();
      while (isOp(['<', '<=', '>', '>=', '==', '!='])) {
        var op = peek().v; at++; left = ['bin', op, left, add()];
      }
      return left;
    }
    function expr() {
      var cond = compare();
      if (isOp(['?'])) {
        at++;
        var yes = expr();
        if (!eat(':')) throw new Error('formula');
        return ['cond', cond, yes, expr()];
      }
      return cond;
    }
    var tree = expr();
    if (at !== tokens.length) throw new Error('formula');
    return tree;
  }

  function formulaEval(node, env) {
    if (node[0] === 'num') return node[1];
    if (node[0] === 'var') {
      if (!(node[1] in env)) throw new Error('name');
      return env[node[1]];
    }
    if (node[0] === 'un') {
      var v = Number(formulaEval(node[2], env));
      return node[1] === '-' ? -v : v;
    }
    if (node[0] === 'cond') {
      return formulaEval(node[1], env) ? formulaEval(node[2], env) : formulaEval(node[3], env);
    }
    if (node[0] === 'call') {
      var fn = FORMULA_FUNCTIONS[node[1]];
      return fn.apply(null, node[2].map(function (arg) { return formulaEval(arg, env); }));
    }
    var a = formulaEval(node[2], env), b = formulaEval(node[3], env);
    switch (node[1]) {
      case '+': return a + b;
      case '-': return a - b;
      case '*': return a * b;
      case '/': return a / b;
      case '^': return Math.pow(a, b);
      case '<': return a < b;
      case '<=': return a <= b;
      case '>': return a > b;
      case '>=': return a >= b;
      case '==': return a == b;
      default: return a != b;
    }
  }

  function compileFormula(slide, s) {
    try {
      var source = formulaSource(s.expr);
      if (!source.trim()) return null;
      var lets = [];
      var letMap = s.let && typeof s.let === 'object' ? s.let : {};
      Object.keys(letMap).forEach(function (name) {
        lets.push([name, formulaParse(formulaSource(letMap[name]))]);
      });
      var ast = formulaParse(source);
      return function (x) {
        var env = {x: x};
        lets.forEach(function (pair) { env[pair[0]] = formulaEval(pair[1], env); });
        return Number(formulaEval(ast, env));
      };
    } catch (e) { return null; }
  }

  function formulaPointsN(slide, s, divisions) {
    var lo = slide.x && typeof slide.x.min === 'number' ? slide.x.min : 0;
    var hi = slide.x && typeof slide.x.max === 'number' ? slide.x.max : 10;
    var fn = compileFormula(slide, s);
    if (!fn) return [];
    var pts = [];
    for (var k = 0; k <= divisions; k++) {
      var x = lo + (hi - lo) * k / divisions;
      try {
        var y = fn(x);
        if (typeof y === 'number' && isFinite(y)) pts.push([x, y]);
      } catch (e) { continue; }
    }
    return pts;
  }

  function formulaPoints(slide, s) {
    var xObj = slide.x && typeof slide.x === 'object' ? slide.x : {};
    var lo = typeof xObj.min === 'number' ? xObj.min : 0;
    var hi = typeof xObj.max === 'number' ? xObj.max : 10;
    var step = typeof xObj.step === 'number' ? xObj.step : null;
    if (step !== null && step > 0 && hi > lo) {
      var total = Math.round((hi - lo) / step);
      if (total > 0 && Math.abs(lo + total * step - hi) <= step * 1e-6) {
        var fn = compileFormula(slide, s);
        if (!fn) return [];
        var ks = [];
        if (total <= 12) {
          for (var i = 0; i <= total; i++) ks.push(i);
        } else {
          for (var k = 0; k <= 10; k++) {
            var m = Math.round(total * k / 10);
            if (!ks.length || ks[ks.length - 1] !== m) ks.push(m);
          }
        }
        var pts = [];
        ks.forEach(function (idx) {
          var x = Number((lo + idx * step).toFixed(10));
          try {
            var y = fn(x);
            if (typeof y === 'number' && isFinite(y)) pts.push([x, y]);
          } catch (e) {}
        });
        return pts;
      }
    }
    return formulaPointsN(slide, s, 10);
  }

  var NUMERIC_LIKE = new RegExp(
    '^[\\s\\d.,+\\-\\u2212\\u0660-\\u0669\\u06f0-\\u06f9' +
    '\\u061c\\u200e\\u200f\\u066b\\u066c]*$');

  function percentSign() {
    try {
      var tag = DECK.locale || 'en-US';
      var system = new Intl.NumberFormat(tag).resolvedOptions().numberingSystem;
      if (system === 'latn') return '%';
      var part = new Intl.NumberFormat(tag, {style: 'percent'}).formatToParts(1)
        .find(function (p) { return p.type === 'percentSign'; });
      return part ? part.value : '%';
    } catch (e) { return '%'; }
  }

  function unitTextFor(text, unit) {
    if (!unit) return text;
    var u = String(unit);
    if (u === '%' || u === '٪') return text + percentSign();
    return /^[°‰′″]/.test(u) || /^\s/.test(u) ? text + u : text + ' ' + u;
  }

  function chShowText(text, unit) {
    if (!unit || text == null) return text == null ? '' : text;
    return NUMERIC_LIKE.test(String(text)) ? unitTextFor(text, unit) : String(text);
  }

  function barShowText(row) {
    if (row.show != null) return plain(row.show);
    if (typeof row.value === 'string') {
      var match = row.value.trim().match(/^\{\{([\w-]+)\}\}$/);
      if (match && FACTS[match[1]] && FACTS[match[1]].show != null) {
        return plain(row.value);
      }
    }
    return null;
  }

  function barTable(slide, caption) {
    var rowsData = slide.data.filter(function (row) { return row && typeof row === 'object'; });
    var multi = !!(slide.stack || slide.group);
    var unit = plain(slide.unit || '');
    var decSlide = slideDecimals(slide);
    if (!multi) {
      var values = rowsData.map(function (row) { return factNumber(row.value); });
      var dec = Math.max(decSlide, neededDecimals(values));
      var rows = rowsData.map(function (row, i) {
        var own = barShowText(row);
        var cell = own != null ? chShowText(own, unit)
          : numCell(values[i], dec, unit);
        return [plain(row.label || ''), cell];
      });
      return makeTable([word('readLabel', 'Label'), word('readValue', 'Value')],
        rows, caption);
    }
    var keys = Array.isArray(slide.keys) ? slide.keys.map(String) : null;
    if (!keys || !keys.length) {
      var first = rowsData.find(function (row) {
        return row.values && typeof row.values === 'object' && !Array.isArray(row.values);
      });
      keys = first ? Object.keys(first.values) : [];
    }
    var displayKeys = keys.map(function (key) { return plain(key); });
    function valuesOf(row) {
      var raw = [];
      if (Array.isArray(row.values)) raw = row.values;
      else if (row.values && typeof row.values === 'object') {
        raw = keys.map(function (key) { return row.values[key]; });
      }
      return keys.map(function (_, i) { return factNumber(raw[i]); });
    }
    var parsed = rowsData.map(function (row) {
      return {label: plain(row.label || ''), vals: valuesOf(row), raw: row};
    });
    var allValues = [];
    parsed.forEach(function (row) { row.vals.forEach(function (v) {
      if (isNumber(v)) allValues.push(v);
    }); });
    var dec2 = Math.max(decSlide, neededDecimals(allValues));
    var heads = [word('readLabel', 'Label')].concat(displayKeys);
    if (slide.stack) heads.push(word('readTotal', 'Total'));
    var rows2 = parsed.map(function (row) {
      var cells = [row.label];
      row.vals.forEach(function (v) { cells.push(numCell(v, dec2, unit)); });
      if (slide.stack) {
        var own = row.raw && row.raw.show != null ? plain(row.raw.show) : null;
        if (own != null) {
          cells.push(chShowText(own, unit));
        } else {
          var total = 0;
          row.vals.forEach(function (v) { if (isNumber(v)) total += v; });
          cells.push(numCell(total, dec2, unit));
        }
      }
      return cells;
    });
    return makeTable(heads, rows2, caption);
  }

  function lineSeriesPoints(slide, s) {
    var pts = s.points;
    if (!Array.isArray(pts) && s.expr) pts = formulaPoints(slide, s);
    var out = [];
    if (Array.isArray(pts)) pts.forEach(function (p) {
      if (!Array.isArray(p) || p.length < 2) return;
      var x = factNumber(p[0]), y = factNumber(p[1]);
      if (isNumber(x) && isNumber(y)) out.push([x, y]);
    });
    out.sort(function (a, b) { return a[0] - b[0]; });
    return out;
  }

  function exploreSetup(slide) {
    var cfg = slide.x && typeof slide.x === 'object' ? slide.x : {};
    var lo = Number(cfg.min), hi = Number(cfg.max);
    if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) return null;
    var step = cfg.step != null ? Number(cfg.step) : NaN;
    if (!Number.isFinite(step) || step <= 0) step = (hi - lo) / 20;
    var count = Math.floor((hi - lo) / step + 1e-9);
    if (count < 1) return null;
    var places = Math.max(decimalsOf(lo), decimalsOf(step));
    var clean = function (v) { return Number(v.toFixed(Math.min(places, 12))); };
    var xDec = cfg.decimals != null && Number.isFinite(Number(cfg.decimals))
      ? Number(cfg.decimals) : Math.max(decimalsOf(step), decimalsOf(cfg.min));
    return {lo: lo, hi: hi, top: clean(lo + count * step), step: step, count: count,
      stepDec: decimalsOf(step), xDec: xDec};
  }

  function exploreMaxAbs(slide, s) {
    var setup = exploreSetup(slide);
    var best = 0;
    function consider(v) {
      if (isNumber(v) && Math.abs(v) > best) best = Math.abs(v);
    }
    if (typeof s.expr === 'string' && setup) {
      var fn = compileFormula(slide, s);
      if (!fn) return 0;
      for (var k = 0; k <= 200; k++) {
        try { consider(fn(setup.lo + (setup.top - setup.lo) * k / 200)); } catch (e) {}
      }
      for (var j = 0; j <= setup.count; j++) {
        try { consider(fn(setup.lo + j * setup.step)); } catch (e) {}
      }
      return best;
    }
    lineSeriesPoints(slide, s).forEach(function (p) {
      if (!setup || (p[0] >= setup.lo - 1e-9 && p[0] <= setup.top + 1e-9)) consider(p[1]);
    });
    return best;
  }

  function exploreDecimals(slide, s) {
    var setup = exploreSetup(slide);
    if (s.decimals != null && Number.isFinite(Number(s.decimals))) {
      return {decimals: Number(s.decimals), auto: false};
    }
    var decimals = setup ? setup.stepDec : 0;
    var maxAbs = exploreMaxAbs(slide, s);
    if (maxAbs > 0 && maxAbs < 1) {
      decimals = Math.max(decimals, Math.ceil(-Math.log10(maxAbs) - 1e-9));
    }
    return {decimals: decimals, auto: true};
  }

  function exploreCellText(s, value, info) {
    var d = info.decimals;
    if (info.auto && value !== 0) {
      while (d < 12 && Number(value.toFixed(d)) === 0) d++;
    }
    return fmtNum(value, {decimals: d, unit: plain(s.unit || '')});
  }

  function lineTable(slide, caption) {
    var series = (slide.series || []).filter(function (s) { return s && typeof s === 'object'; });
    var withPoints = [];
    series.forEach(function (s) {
      var pts = lineSeriesPoints(slide, s);
      if (pts.length) withPoints.push({series: s, points: pts});
    });
    if (!withPoints.length) return make('p', 'read-chart-note', '');
    if (slide.type === 'explore') {
      var maxPoints = withPoints.reduce(function (m, item) {
        return Math.max(m, item.points.length);
      }, 0);
      if (maxPoints > 20) {
        withPoints = withPoints.map(function (item) {
          var step = Math.max(1, Math.floor(item.points.length / 10));
          var sampled = item.points.filter(function (_, i) { return i % step === 0; });
          var last = item.points[item.points.length - 1];
          if (sampled[sampled.length - 1] !== last) sampled.push(last);
          var end = slide.x && slide.x.end != null ? slide.x.end : null;
          if (end != null && !sampled.some(function (p) { return p[0] === end; })) {
            var match = item.points.find(function (p) { return Math.abs(p[0] - end) < 1e-9; });
            if (match) {
              sampled.push(match);
              sampled.sort(function (a, b) { return a[0] - b[0]; });
            }
          }
          return {series: item.series, points: sampled};
        });
      }
    }
    var xs = [];
    var seen = {};
    withPoints.forEach(function (item) {
      item.points.forEach(function (p) {
        var key = String(p[0]);
        if (!seen[key]) { seen[key] = 1; xs.push(p[0]); }
      });
    });
    xs.sort(function (a, b) { return a - b; });
    var isExplore = slide.type === 'explore';
    var xDec, xGroup = true, xUnit, yOpts;
    var cfg = slide.x && typeof slide.x === 'object' ? slide.x : {};
    if (isExplore) {
      var setup = exploreSetup(slide);
      xDec = setup ? setup.xDec : 0;
      xUnit = plain(cfg.unit || '');
      yOpts = withPoints.map(function (item) {
        return exploreDecimals(slide, item.series);
      });
    } else {
      var year = slide.xformat === 'year' || (xs.length > 0 && xs.every(function (v) {
        return Number.isInteger(v) && v >= 1000 && v <= 2999;
      }));
      xDec = year ? 0 : neededDecimals(xs);
      xGroup = !year;
      xUnit = plain(slide.xunit || '');
      var allY = [];
      withPoints.forEach(function (item) { item.points.forEach(function (p) {
        allY.push(p[1]);
      }); });
      var yDec = Math.max(slideDecimals(slide), neededDecimals(allY));
      var yUnit = plain(slide.unit || '');
      yOpts = withPoints.map(function () { return {decimals: yDec, unit: yUnit}; });
    }
    var xLabel = cfg.label ? plain(cfg.label) : word('readX', 'x');
    var heads = [xLabel].concat(withPoints.map(function (item) {
      return plain(item.series.name || '');
    }));
    var lookups = withPoints.map(function (item) {
      var map = {};
      item.points.forEach(function (p) { map[String(p[0])] = p[1]; });
      return map;
    });
    var rows = xs.map(function (x) {
      var th = make('th', '', fmtNum(x, {decimals: xDec, group: xGroup, unit: xUnit}));
      th.setAttribute('scope', 'row');
      var cells = [th];
      withPoints.forEach(function (item, idx) {
        var v = lookups[idx][String(x)];
        if (v == null) { cells.push(''); return; }
        cells.push(isExplore ? exploreCellText(item.series, v, yOpts[idx])
          : fmtNum(v, {decimals: yOpts[idx].decimals, unit: yOpts[idx].unit}));
      });
      return cells;
    });
    return makeTable(heads, rows, caption);
  }

  function chartTable(slide, caption) {
    if (slide.type === 'chart' && Array.isArray(slide.data) && slide.data.length) {
      return barTable(slide, caption);
    }
    return lineTable(slide, caption);
  }

  function chartCaption(slide, title) {
    var parts = title ? [title] : [];
    if (slide.target && typeof slide.target === 'object') {
      var ttext = slide.target.label != null ? plain(slide.target.label) : '';
      if (!ttext) {
        var tv = factNumber(slide.target.value);
        var dec = Math.max(slideDecimals(slide), neededDecimals([tv]));
        ttext = fmtNum(tv, {decimals: dec, unit: plain(slide.unit || '')});
      }
      parts.push(word('readTarget', 'Target') + ': ' + ttext);
    }
    if (slide.marker && typeof slide.marker === 'object') {
      var mtext = slide.marker.label != null ? plain(slide.marker.label) : '';
      if (!mtext) {
        var mv = factNumber(slide.marker.x);
        var xs = [];
        (slide.series || []).forEach(function (s) {
          if (!s || typeof s !== 'object') return;
          lineSeriesPoints(slide, s).forEach(function (p) { xs.push(p[0]); });
        });
        xs = xs.filter(function (v, i) { return xs.indexOf(v) === i; })
          .sort(function (a, b) { return a - b; });
        var year = slide.xformat === 'year' || (xs.length > 0 && xs.every(function (v) {
          return Number.isInteger(v) && v >= 1000 && v <= 2999;
        }));
        var list = xs.length ? xs : [mv];
        mtext = 'x = ' + fmtNum(mv, {decimals: year ? 0 : neededDecimals(list),
          group: !year, unit: plain(slide.xunit || '')});
      }
      parts.push(word('readMarker', 'Marker') + ': ' + mtext);
    }
    if (slide.type !== 'chart' || !Array.isArray(slide.data)) {
      var names = (slide.series || []).filter(function (s) {
        return s && typeof s === 'object';
      }).map(function (s) { return plain(s.name || ''); }).filter(Boolean);
      if (names.length) parts.push(word('readSeries', 'Series') + ': ' + names.join(', '));
    }
    return parts.join('. ');
  }

  function wireChartDescribedBy() {
    entries.forEach(function (entry) {
      var slide = entry.slide;
      if (!slide || (slide.type !== 'chart' && slide.type !== 'explore')) return;
      var article = entry.article;
      var table = article ? article.querySelector('.read-chart-data table') : null;
      if (!table) return;
      if (!table.id) table.id = 'read-data-' + String(entry.id).replace(/[^\w-]/g, '-');
      var svg = article.querySelector('.slide .cht');
      if (svg) svg.setAttribute('aria-describedby', table.id);
    });
  }

  function adoptChartTables() {
    entries.forEach(function (entry) {
      if (!entry.details || !entry.article || !entry.slide
          || entry.slide.type !== 'chart') return;
      var table = entry.article.querySelector(
        '.slide table.chart-data, .slide .chart-data table');
      if (!table) return;
      table.classList.remove('chart-data');
      var old = entry.details.querySelector('table');
      if (old && old !== table) old.remove();
      entry.details.appendChild(table);
    });
    wireChartDescribedBy();
  }

  function dropShelf() {
    var shelf = document.getElementById('chart-data');
    if (shelf) shelf.remove();
    adoptChartTables();
  }

  function applyVote(i) {
    var slide = window.KIT.L[i], el = window.KIT.els[i];
    if (!slide || slide.type !== 'vote') return;
    var opts = slide.options || [];
    var hasExample = Array.isArray(slide.example) && slide.example.length === opts.length;
    if (!hasExample) {
      el.classList.add('no-example');
      el.classList.remove('ex');
      var cards = el.querySelectorAll('.vo');
      for (var k = 0; k < cards.length; k++) cards[k].classList.remove('win');
    } else {
      el.classList.remove('no-example');
    }
  }

  function releaseSlides() {
    window.KIT.els.forEach(function (el) {
      el.removeAttribute('inert');
      el.removeAttribute('aria-hidden');
      el.removeAttribute('aria-labelledby');
      el.removeAttribute('aria-label');
      el.classList.remove('still');
    });
    var live = document.querySelector('body > .sr');
    if (live) live.textContent = '';
    if (document.activeElement && document.activeElement !== document.body
        && window.KIT.els.some(function (el) { return el.contains(document.activeElement); })) {
      document.activeElement.blur();
    }
    var title = plain(DECK.title || '');
    if (title) document.title = title;
  }

  function finishAll() {
    var L = window.KIT.L;
    for (var i = 0; i < L.length; i++) {
      try { window.KIT.show(i, {full: true, history: 'none'}); } catch (e) { console.error(e); }
      applyVote(i);
    }
    releaseSlides();
    if (!document.body.classList.contains('showing')) dropShelf();
    try { history.replaceState(null, '', location.pathname + location.search); } catch (e) {}
  }

  function swapTag(node, tag) {
    var next = document.createElement(tag);
    for (var i = 0; i < node.attributes.length; i++) {
      next.setAttribute(node.attributes[i].name, node.attributes[i].value);
    }
    while (node.firstChild) next.appendChild(node.firstChild);
    node.parentNode.replaceChild(next, node);
    return next;
  }

  function retagHeadings(el) {
    var map = {H1: ['h3', 'read-h1'], H2: ['h3', 'read-h2'], H3: ['h4', 'read-h3']};
    var nodes = Array.prototype.slice.call(el.querySelectorAll('h1,h2,h3'));
    nodes.forEach(function (node) {
      var info = map[node.tagName];
      if (!info || node.hasAttribute('data-read-orig')) return;
      node.setAttribute('data-read-orig', node.tagName.toLowerCase());
      node.setAttribute('data-read-cls', info[1]);
      node.classList.add(info[1]);
      swapTag(node, info[0]);
    });
  }

  function restoreHeadings() {
    document.querySelectorAll('#stage [data-read-orig]').forEach(function (node) {
      var tag = node.getAttribute('data-read-orig');
      var cls = node.getAttribute('data-read-cls');
      node.classList.remove(cls);
      node.removeAttribute('data-read-orig');
      node.removeAttribute('data-read-cls');
      swapTag(node, tag);
    });
  }

  function coverRepeats(slide) {
    if (!slide || slide.type !== 'cover') return {title: false, sub: false};
    var deckTitle = plain(DECK.title || '').trim();
    var deckSub = plain(DECK.subtitle || '').trim();
    var title = plain(slide.title || DECK.title || '').trim();
    var sub = plain(slide.subtitle || DECK.subtitle || '').trim();
    return {title: title === deckTitle, sub: !!deckSub && sub === deckSub};
  }

  var unitSpaces = [];
  function spaceUnits(el) {
    var nodes = el.querySelectorAll('.one .big b, .val b');
    for (var i = 0; i < nodes.length; i++) {
      var next = nodes[i].nextSibling;
      if (next && next.nodeType === 1 && next.tagName === 'SPAN') {
        unitSpaces.push(nodes[i].parentNode.insertBefore(document.createTextNode(' '), next));
      }
    }
  }

  function removeUnitSpaces() {
    unitSpaces.forEach(function (node) { node.remove(); });
    unitSpaces = [];
  }

  function setupHeadings(i, entry) {
    var slide = window.KIT.L[i], el = window.KIT.els[i];
    var type = slide.type;
    var heading = null, level = '3';
    el.removeAttribute('aria-labelledby');
    el.removeAttribute('aria-label');
    if (slide.auto || type === 'section') {
      heading = el.querySelector('.t-section h2') || el.querySelector('.h h2') || el.querySelector('h2');
      level = '2';
    } else if (type === 'statement') {
      heading = el.querySelector('.say');
    } else if (type === 'cover' || type === 'thanks') {
      heading = el.querySelector('h1');
    } else {
      heading = el.querySelector('.h h2') || el.querySelector('h2');
    }
    var a11yHeads = el.querySelectorAll('[role="heading"]');
    for (var q = 0; q < a11yHeads.length; q++) {
      var node = a11yHeads[q];
      if (node !== heading && node.getAttribute('aria-level') === '1'
          && !/^H[1-6]$/.test(node.tagName)) {
        node.removeAttribute('role');
        node.removeAttribute('aria-level');
      }
    }
    if (heading) {
      heading.setAttribute('role', 'heading');
      heading.setAttribute('aria-level', level);
      if (slide.auto) heading.id = 'sec-' + slide.k;
      if (!heading.id) heading.id = 'h-' + entry.id;
      var inner = el.querySelectorAll('h3, h4, h5, h6');
      for (var k = 0; k < inner.length; k++) {
        if (inner[k] === heading) continue;
        var tag = inner[k].tagName;
        inner[k].setAttribute('role', 'heading');
        inner[k].setAttribute('aria-level', tag === 'H3' ? '4' : '5');
      }
      return { id: heading.id, hidden: null };
    }
    var hid = 'h-' + entry.id;
    var hiddenText = HEADINGS[entry.id]
      || word('readSlide', 'Slide {n}').replace('{n}', fmt(i + 1, 0));
    var hidden = make('h3', 'read-hidden-heading', hiddenText);
    hidden.id = hid;
    return { id: hid, hidden: hidden };
  }

  function buildArticles() {
    var els = window.KIT.els, L = window.KIT.L;
    entries = []; byIndex = [];
    els.forEach(function (el, i) {
      var slide = L[i];
      var entryId = slide.auto ? ('s' + (i + 1)) : el.id;
      var entry = { i: i, id: entryId, type: slide.type, k: slide.k, auto: !!slide.auto, slide: slide };
      var article = make('article', 'read-article read-slide');
      article.dataset.type = entry.type;
      article.id = 'read-' + entry.id;
      var frame = make('div', 'read-slide-frame');
      var canvas = make('div', 'read-slide-canvas');
      el.parentNode.insertBefore(article, el);
      canvas.appendChild(el);
      frame.appendChild(canvas);
      article.appendChild(frame);
      var head = setupHeadings(i, entry);
      if (head.hidden) article.insertBefore(head.hidden, frame);
      article.setAttribute('aria-labelledby', head.id);
      if (slide.type === 'cover') {
        var repeats = coverRepeats(slide);
        if (repeats.title) {
          var titleEl = head.id ? document.getElementById(head.id) : null;
          if (titleEl && el.contains(titleEl)) titleEl.classList.add('read-dup-title');
          article.setAttribute('aria-labelledby', 'reader-title');
        }
        if (repeats.sub) {
          var subEl = el.querySelector('.sub');
          if (subEl) subEl.classList.add('read-dup-sub');
        }
      }
      if (!slide.auto && slide.type !== 'section') retagHeadings(el);
      spaceUnits(el);
      if (slide.type === 'table') {
        var tableEl = el.querySelector('table');
        var tableName = plain(slide.title || '').trim() || HEADINGS[entry.id] || '';
        if (tableEl && tableName && !tableEl.getAttribute('aria-label')) {
          tableEl.setAttribute('aria-label', tableName);
        }
      }
      if (slide.type === 'vote') {
        var voteList = el.querySelector('.vts');
        if (voteList) voteList.setAttribute('aria-label', word('readVotes', 'Votes'));
      }
      if (slide.type === 'chart' || slide.type === 'explore') {
        var title = plain(slide.title || '').trim() || HEADINGS[entry.id] || '';
        var details = make('details', 'chart-data read-chart-data');
        var summaryText = word('readChartData', 'Chart data')
          + (title ? ': ' + title : '');
        details.appendChild(make('summary', '', summaryText));
        var tableNode = null;
        if (slide.type === 'chart') {
          tableNode = el.querySelector('table.chart-data, .chart-data table');
          if (tableNode) tableNode.classList.remove('chart-data');
        }
        if (!tableNode) tableNode = chartTable(slide, chartCaption(slide, title));
        details.appendChild(tableNode);
        article.appendChild(details);
        entry.details = details;
      }
      if (UI.with_notes && NOTES[entry.id]) {
        var notesWord = word('readNotes', 'Speaker notes');
        var aside = make('aside', 'read-notes');
        aside.setAttribute('aria-label', notesWord);
        aside.appendChild(make('p', 'read-notes-title', notesWord));
        var p = make('p', 'read-notes-body');
        p.setAttribute('dir', 'auto');
        String(NOTES[entry.id]).split(/\r?\n/).forEach(function (line, idx) {
          if (idx) p.appendChild(document.createElement('br'));
          p.appendChild(document.createTextNode(line));
        });
        aside.appendChild(p);
        article.appendChild(aside);
      }
      entry.article = article; entry.frame = frame; entry.canvas = canvas;
      entries.push(entry); byIndex[i] = entry;
    });
    var sections = DECK.sections || [];
    sections.forEach(function (sec, k) {
      var first = null, hasAuto = false;
      entries.forEach(function (entry) {
        if (entry.k !== k) return;
        if (entry.auto) hasAuto = true;
        else if (!first) first = entry;
      });
      if (first && !hasAuto) {
        var h = make('h2', 'read-section-title', plain(sec.title || '')
          || word('readSection', 'Section'));
        h.id = 'sec-' + k;
        h.setAttribute('dir', 'auto');
        first.article.parentNode.insertBefore(h, first.article);
      }
    });
    var firstBackup = entries.find(function (entry) { return entry.k === -1; });
    if (firstBackup) {
      var bh = make('h2', 'read-section-title', word('readBackup', 'Backup slides'));
      bh.id = 'sec-backup';
      firstBackup.article.parentNode.insertBefore(bh, firstBackup.article);
    }
    wireChartDescribedBy();
  }

  function fixArtViewBoxes() {
    var nodes = document.querySelectorAll(
      '.read-article .slide .art svg, .read-article .slide .pic svg,' +
      ' .read-article .slide .va svg, .read-article .slide .qfig svg,' +
      ' .read-article .slide .cus svg');
    for (var i = 0; i < nodes.length; i++) {
      var svg = nodes[i];
      if (svg.getAttribute('viewBox')) continue;
      var w = parseFloat(svg.getAttribute('width'));
      var h = parseFloat(svg.getAttribute('height'));
      if (w > 0 && h > 0) svg.setAttribute('viewBox', '0 0 ' + w + ' ' + h);
    }
  }

  function updateScales() {
    entries.forEach(function (entry) {
      if (PHONE.matches) {
        entry.canvas.style.removeProperty('--k');
        return;
      }
      var w = entry.frame.clientWidth;
      if (w > 0) entry.canvas.style.setProperty('--k', String(w / 1920));
    });
  }

  function redrawCharts(phone) {
    var KIT = window.KIT;
    var style = KIT && KIT.style;
    if (style && style.chart) {
      if (!origChart) origChart = Object.assign({}, style.chart);
      if (phone) {
        style.chart = Object.assign({}, origChart, {
          size: Math.min(origChart.size || 30, 13),
          stroke: Math.min(origChart.stroke || 7, 4),
          dot: Math.min(origChart.dot || 14, 8),
          axis: Math.min(origChart.axis || 3, 3)
        });
      } else {
        style.chart = Object.assign({}, origChart);
      }
    }
    KIT.els.forEach(function (el, i) {
      var slide = KIT.L[i];
      if (!slide || (slide.type !== 'chart' && slide.type !== 'explore')) return;
      var part = KIT.parts[i];
      var drawFn = origDraws[i] || (part && part.draw);
      if (part && typeof drawFn === 'function') {
        try { drawFn.call(part); } catch (e) { console.error(e); }
      }
    });
  }

  function guardEngine(on) {
    var KIT = window.KIT;
    if (!KIT || !KIT.style) return;
    if (!origEach && typeof KIT.style.each === 'function') origEach = KIT.style.each;
    if (!origFit && typeof KIT.style.fit === 'function') origFit = KIT.style.fit;
    if (on === engineGuarded) return;
    engineGuarded = on;
    if (on) {
      if (origEach) KIT.style.each = function () {};
      if (origFit) KIT.style.fit = function () { return true; };
      KIT.parts.forEach(function (part, i) {
        if (part && typeof part.draw === 'function') part.draw = function () {};
      });
    } else {
      if (origEach) KIT.style.each = origEach;
      if (origFit) KIT.style.fit = origFit;
      KIT.parts.forEach(function (part, i) {
        if (part && origDraws[i]) part.draw = origDraws[i];
      });
    }
  }

  function onMediaChange() {
    if (!started || !document.body.classList.contains('reading')) return;
    updateScales();
    requestAnimationFrame(function () {
      updateScales();
      redrawCharts(PHONE.matches);
      dropShelf();
    });
  }

  function restoreSlideLabels() {
    window.KIT.els.forEach(function (el) {
      var heading = el.querySelector('h1, h2, h3, [data-fit], .say');
      if (heading && heading.id) el.setAttribute('aria-labelledby', heading.id);
    });
  }

  function enterShow() {
    if (!started) return;
    guardEngine(false);
    document.body.classList.remove('reading');
    document.body.classList.add('showing');
    restoreHeadings();
    removeUnitSpaces();
    window.KIT.els.forEach(function (el) { el.classList.remove('still'); });
    restoreSlideLabels();
    redrawCharts(false);
    window.dispatchEvent(new Event('resize'));
    try { window.KIT.show(0, {turn: false}); } catch (e) { console.error(e); }
  }

  function exitShow() {
    if (!started) return;
    document.body.classList.remove('showing');
    document.body.classList.add('reading');
    finishAll();
    entries.forEach(function (entry) {
      if (!entry.auto && entry.type !== 'section') {
        retagHeadings(window.KIT.els[entry.i]);
      }
      spaceUnits(window.KIT.els[entry.i]);
    });
    guardEngine(true);
    requestAnimationFrame(function () {
      updateScales();
      redrawCharts(PHONE.matches);
      dropShelf();
    });
    var showBtn = document.getElementById('show-slides');
    if (showBtn) showBtn.focus({preventScroll: true});
  }

  function wireEvents() {
    var showBtn = document.getElementById('show-slides');
    if (showBtn) showBtn.addEventListener('click', enterShow);
    var exitBtn = document.getElementById('leave-show');
    if (exitBtn) exitBtn.addEventListener('click', exitShow);

    window.addEventListener('keydown', function (e) {
      var reading = document.body.classList.contains('reading');
      var showing = document.body.classList.contains('showing');
      if (reading) {
        var t = e.target;
        if (t && t.closest && t.closest('[role="slider"], .sl, input, textarea,' +
            ' select, [contenteditable="true"]')) {
          var holder = t.closest('.slide');
          var at = holder ? Number(holder.dataset.i) : NaN;
          var livePart = Number.isFinite(at) && window.KIT && window.KIT.parts[at];
          if (livePart && typeof livePart.key === 'function' && livePart.key(e)) {
            e.preventDefault();
            e.stopImmediatePropagation();
          }
          return;
        }
        if (t && t.closest && t.closest('button') && (e.key === ' ' || e.key === 'Enter')) return;
        e.stopImmediatePropagation();
        return;
      }
      if (!showing) return;
      if (e.ctrlKey || e.metaKey || e.altKey) return;
      var k = String(e.key || '').toLowerCase();
      var t2 = e.target;
      var typing = t2 && t2.closest && t2.closest('input, textarea, select, [contenteditable="true"]');
      if (k === 'escape') {
        if (window.KIT && window.KIT.panelOpen && window.KIT.panelOpen()) return;
        e.preventDefault();
        e.stopImmediatePropagation();
        exitShow();
        return;
      }
      if (!typing && (k === 'n' || k === 'e' || k === 'p' || k === 't')) {
        e.preventDefault();
        e.stopImmediatePropagation();
      }
    }, true);

    window.addEventListener('click', function (e) {
      if (!document.body.classList.contains('reading')) return;
      var t = e.target;
      if (t && t.closest && t.closest('button, a, input, .sl, [data-live]')) return;
      e.stopImmediatePropagation();
    }, true);
    window.addEventListener('touchstart', function (e) {
      if (!document.body.classList.contains('reading')) return;
      var t = e.target;
      if (t && t.closest && t.closest('.sl')) return;
      e.stopImmediatePropagation();
    }, {capture: true, passive: true});
    window.addEventListener('touchend', function (e) {
      if (!document.body.classList.contains('reading')) return;
      var t = e.target;
      if (t && t.closest && t.closest('.sl')) return;
      e.stopImmediatePropagation();
    }, {capture: true, passive: true});

    window.addEventListener('resize', function () {
      if (document.body.classList.contains('reading')) updateScales();
    }, {passive: true});
    if (PHONE.addEventListener) PHONE.addEventListener('change', onMediaChange);
    else if (PHONE.addListener) PHONE.addListener(onMediaChange);
  }

  function init() {
    if (started) return;
    started = true;
    if (window.KIT) window.KIT.shared = true;
    window.KIT.style = window.KIT.style || {};
    window.KIT.parts.forEach(function (part) {
      origDraws.push(part && typeof part.draw === 'function' ? part.draw : null);
    });
    finishAll();
    buildArticles();
    fixArtViewBoxes();
    guardEngine(true);
    document.body.classList.add('reading');
    updateScales();
    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function () {
        if (document.body.classList.contains('reading')) updateScales();
      });
      entries.forEach(function (entry) { ro.observe(entry.frame); });
    }
    wireEvents();
    requestAnimationFrame(function () {
      updateScales();
      redrawCharts(PHONE.matches);
      dropShelf();
      document.documentElement.dataset.readerReady = '1';
    });
  }

  function waitReady() {
    if (document.documentElement.dataset.ready === '1' && window.KIT && window.KIT.els) {
      init();
      return;
    }
    setTimeout(waitReady, 16);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', waitReady);
  else waitReady();
})();
