/* The explore live part: draggable slider, graph readout and intro tween. Adds PART.explore.
   PART lives in 22-charts.js; custom KIT_PARTS override parts in 50-build.js. */
PART.explore = (() => {
  const FUNCTIONS = {
    min: { min: 1, max: Infinity, run: args => Math.min(...args) },
    max: { min: 1, max: Infinity, run: args => Math.max(...args) },
    abs: { min: 1, max: 1, run: args => Math.abs(args[0]) },
    sqrt: { min: 1, max: 1, run: args => Math.sqrt(args[0]) },
    exp: { min: 1, max: 1, run: args => Math.exp(args[0]) },
    log: { min: 1, max: 1, run: args => Math.log(args[0]) },
    pow: { min: 2, max: 2, run: args => Math.pow(args[0], args[1]) },
    round: { min: 1, max: 1, run: args => Math.round(args[0]) },
    floor: { min: 1, max: 1, run: args => Math.floor(args[0]) },
    ceil: { min: 1, max: 1, run: args => Math.ceil(args[0]) }
  };
  const FN_NAMES = Object.keys(FUNCTIONS).join(', ');

  const slideRef = slide =>
    (slide.n != null ? ` ${slide.n}` : '') +
    (slide.id ? ` "${slide.id}"` : slide.title ? ` "${plain(slide.title)}"` : '');

  function formulaError(slide, where, source, pos, message) {
    const at = Math.max(1, pos | 0);
    throw new Error(
      `Explore slide${slideRef(slide)}${where ? ', ' + where : ''}: ` +
      `formula "${source}" is not valid at position ${at}: ${message}`);
  }

  function decimalsOf(n) {
    if (!Number.isFinite(n)) return 0;
    let d = 0;
    while (d < 10 && Math.abs(n * 10 ** d - Math.round(n * 10 ** d)) > 1e-8) d++;
    return d;
  }

  const numberText = (value, opts) => formatNumber(value, opts);

  function factNumberValue(slide, where, source, tok) {
    let n = null;
    try { n = factNumber(tok.raw); } catch (_) { n = null; }
    if (Number.isFinite(n)) return n;
    if (!F[tok.id]) {
      formulaError(slide, where, source, tok.pos,
        `unknown fact "${tok.id}"; add it to facts.json`);
    }
    formulaError(slide, where, source, tok.pos,
      `fact "${tok.id}" has no numeric value; give it a number in facts.json`);
  }

  function tokenize(slide, where, source) {
    const tokens = [];
    let i = 0;
    const fail = (pos, msg) => formulaError(slide, where, source, pos, msg);
    while (i < source.length) {
      const ch = source[i];
      if (/\s/.test(ch)) { i++; continue; }
      const rest = source.slice(i);
      if (ch === '{' && source[i + 1] === '{') {
        const end = source.indexOf('}}', i + 2);
        if (end < 0) fail(i + 1, 'unclosed "{{" fact reference; write "{{id}}"');
        const id = source.slice(i + 2, end).trim();
        if (!/^[\w-]+$/.test(id)) {
          fail(i + 1, 'fact name must use letters, digits, "_" or "-"');
        }
        tokens.push({ type: 'fact', id, pos: i + 1, raw: source.slice(i, end + 2) });
        i = end + 2;
        continue;
      }
      if (/[0-9]/.test(ch) || (ch === '.' && /[0-9]/.test(source[i + 1] || ''))) {
        const raw = /^(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/.exec(rest)[0];
        const value = Number(raw);
        if (!Number.isFinite(value)) fail(i + 1, `number "${raw}" is too large`);
        tokens.push({ type: 'num', value, pos: i + 1, raw });
        i += raw.length;
        continue;
      }
      if (/[A-Za-z_]/.test(ch)) {
        const raw = /^[A-Za-z_][A-Za-z0-9_]*/.exec(rest)[0];
        tokens.push({ type: 'name', name: raw, pos: i + 1, raw });
        i += raw.length;
        continue;
      }
      const op = ['===', '!==', '**', '<=', '>=', '==', '!=', '+', '-', '*', '/',
        '^', '(', ')', '[', ']', ',', '?', ':', '<', '>'].find(sym => source.startsWith(sym, i));
      if (op) {
        const norm = op === '===' ? '==' : op === '!==' ? '!=' : op;
        tokens.push({ type: 'op', op: norm, pos: i + 1, raw: op });
        i += op.length;
        continue;
      }
      fail(i + 1, `unexpected character "${ch}"`);
    }
    tokens.push({ type: 'eof', pos: source.length + 1, raw: 'end of formula' });
    return tokens;
  }

  function arityMessage(name, fn, got) {
    const want = fn.min === fn.max ? `${fn.min}` : `at least ${fn.min}`;
    const noun = fn.min === 1 ? 'argument' : 'arguments';
    return `function "${name}" needs ${want} ${noun}, got ${got}`;
  }

  function parseFormula(slide, where, source, vars) {
    if (typeof source !== 'string' || !source.trim()) {
      formulaError(slide, where, String(source), 1,
        'the formula is empty. Write a formula in x, such as "2*x"');
    }
    const tokens = tokenize(slide, where, source);
    let at = 0;
    const peek = () => tokens[at];
    const fail = (tok, msg) => formulaError(slide, where, source, tok.pos, msg);
    const isOp = (tok, ops) => tok.type === 'op' && ops.includes(tok.op);
    const eat = op => (isOp(peek(), [op]) ? tokens[at++] : null);

    function parsePrimary() {
      const tok = peek();
      if (tok.type === 'num') { at++; return { type: 'num', value: tok.value }; }
      if (tok.type === 'fact') {
        at++;
        return { type: 'num', value: factNumberValue(slide, where, source, tok) };
      }
      if (tok.type === 'name') {
        at++;
        if (isOp(peek(), ['('])) {
          const fn = FUNCTIONS[tok.name];
          if (!fn) fail(tok, `unknown function "${tok.name}" (allowed: ${FN_NAMES})`);
          at++;
          const args = [];
          if (!isOp(peek(), [')'])) {
            for (;;) {
              args.push(parseExpr());
              if (eat(',')) continue;
              break;
            }
          }
          if (!isOp(peek(), [')'])) fail(peek(), `expected ")" to close ${tok.name}("`);
          at++;
          if (args.length < fn.min || args.length > fn.max) {
            fail(tok, arityMessage(tok.name, fn, args.length));
          }
          return { type: 'call', name: tok.name, args };
        }
        if (tok.name === 'x' || vars.has(tok.name)) return { type: 'var', name: tok.name };
        if (FUNCTIONS[tok.name]) fail(tok, `function "${tok.name}" needs parentheses`);
        const allowed = ['x', ...vars].join(', ');
        fail(tok, `unknown name "${tok.name}" (allowed: ${allowed})`);
      }
      if (isOp(tok, ['(', '['])) {
        const open = tok.op, close = open === '(' ? ')' : ']', openPos = tok.pos;
        at++;
        const inner = parseExpr();
        if (!isOp(peek(), [close])) {
          fail(peek(), `expected "${close}" to close "${open}" at position ${openPos}`);
        }
        at++;
        return inner;
      }
      const shown = tok.type === 'eof' ? tok.raw : `"${tok.raw}"`;
      fail(tok, `expected a number, x, a function or "(" but found ${shown}`);
    }

    function parsePower() {
      const base = parsePrimary();
      if (isOp(peek(), ['^', '**'])) {
        at++;
        return { type: 'binary', op: '^', left: base, right: parseUnary() };
      }
      return base;
    }

    function parseUnary() {
      if (isOp(peek(), ['+', '-'])) {
        const op = tokens[at++].op;
        return { type: 'unary', op, arg: parseUnary() };
      }
      return parsePower();
    }

    function parseMul() {
      let left = parseUnary();
      while (isOp(peek(), ['*', '/'])) {
        const op = tokens[at++].op;
        left = { type: 'binary', op, left, right: parseUnary() };
      }
      return left;
    }

    function parseAdd() {
      let left = parseMul();
      while (isOp(peek(), ['+', '-'])) {
        const op = tokens[at++].op;
        left = { type: 'binary', op, left, right: parseMul() };
      }
      return left;
    }

    function parseCompare() {
      let left = parseAdd();
      while (isOp(peek(), ['<', '<=', '>', '>=', '==', '!='])) {
        const op = tokens[at++].op;
        left = { type: 'binary', op, left, right: parseAdd() };
      }
      return left;
    }

    function parseTernary() {
      const cond = parseCompare();
      if (!isOp(peek(), ['?'])) return cond;
      at++;
      const yes = parseExpr();
      if (!isOp(peek(), [':'])) fail(peek(), 'expected ":" after the "?" part');
      at++;
      return { type: 'cond', cond, yes, no: parseExpr() };
    }

    function parseExpr() { return parseTernary(); }

    const ast = parseExpr();
    const left = peek();
    if (left.type !== 'eof') {
      const hint = ['num', 'name', 'fact'].includes(left.type)
        ? ' (did you forget an operator?)' : '';
      fail(left, `unexpected "${left.raw}"${hint}`);
    }
    return ast;
  }

  function evalAst(node, scope) {
    if (node.type === 'num') return node.value;
    if (node.type === 'var') return scope[node.name];
    if (node.type === 'unary') {
      const v = evalAst(node.arg, scope);
      return node.op === '-' ? -v : v;
    }
    if (node.type === 'cond') {
      return evalAst(node.cond, scope) ? evalAst(node.yes, scope) : evalAst(node.no, scope);
    }
    if (node.type === 'call') {
      return FUNCTIONS[node.name].run(node.args.map(arg => evalAst(arg, scope)));
    }
    const a = evalAst(node.left, scope), b = evalAst(node.right, scope);
    switch (node.op) {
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

  /* Fallback for 1.x decks that wrote a JavaScript function body in expr.
     New decks use "let" steps next to expr; see plan/notes/explore.md. */
  function legacyFormula(slide, where, source) {
    const replaced = source.replace(/\{\{\s*([\w-]+)\s*\}\}/g, (match, id, offset) => {
      const tok = { id, pos: offset + 1, raw: match };
      return String(factNumberValue(slide, where, source, tok));
    });
    let fn;
    try {
      fn = Function('x', `"use strict"; return (${replaced});`);
    } catch (err) {
      throw new Error(`Explore slide${slideRef(slide)}, ${where}: formula "${source}" ` +
        `is not valid at position 1: ${err.message}. For a JavaScript function use ` +
        '"let" steps with "expr".');
    }
    return v => {
      try {
        return Number(fn(v));
      } catch (err) {
        throw new Error(`Explore slide${slideRef(slide)}, ${where}: formula "${source}" ` +
          `is not valid at position 1: failed at x=${v}: ${err.message}`);
      }
    };
  }

  function compileFormula(slide, item, index) {
    const where = `series "${item.name || index + 1}"`;
    let lets = item.let;
    if (lets != null && (typeof lets !== 'object' || Array.isArray(lets))) {
      throw new Error(`Explore slide${slideRef(slide)}, ${where}: "let" must be an ` +
        'object of names and formulas, such as {"r": "x/100"}.');
    }
    if (typeof item.expr !== 'string') {
      if (Array.isArray(item.points)) return null;
      throw new Error(`Explore slide${slideRef(slide)}, ${where}: needs an "expr" ` +
        'formula in x or a "points" list.');
    }
    if (lets == null && /=>|\bfunction\b/.test(item.expr)) {
      return legacyFormula(slide, where, item.expr);
    }
    const names = [];
    const compiledLets = [];
    if (lets) {
      for (const name of Object.keys(lets)) {
        if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(name) || name === 'x' || FUNCTIONS[name]) {
          throw new Error(`Explore slide${slideRef(slide)}, ${where}: bad "let" name ` +
            `"${name}"; use a plain name other than x and the function names.`);
        }
      }
      for (const [name, formula] of Object.entries(lets)) {
        const ast = parseFormula(slide, `${where}, let "${name}"`, formula, new Set(names));
        compiledLets.push({ name, ast });
        names.push(name);
      }
    }
    const ast = parseFormula(slide, where, item.expr, new Set(names));
    return v => {
      const scope = Object.create(null);
      scope.x = v;
      for (const step of compiledLets) scope[step.name] = evalAst(step.ast, scope);
      return Number(evalAst(ast, scope));
    };
  }

  function valueFromPoints(points, x) {
    const clean = points.filter(p => Array.isArray(p) &&
      Number.isFinite(Number(p[0])) && Number.isFinite(Number(p[1])));
    if (!clean.length) return NaN;
    if (x <= clean[0][0]) return clean[0][1];
    for (let i = 1; i < clean.length; i++) {
      if (x <= clean[i][0]) {
        const a = clean[i - 1], b = clean[i];
        return a[0] === b[0] ? b[1] : lerp(a[1], b[1], (x - a[0]) / (b[0] - a[0]));
      }
    }
    return clean[clean.length - 1][1];
  }

  return (slide, el) => {
    const cfg = slide.x || {};
    const min = Number(cfg.min), max = Number(cfg.max);
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) {
      throw new Error(`Explore slide${slideRef(slide)}: "x.min" (${cfg.min}) must be ` +
        `a number smaller than "x.max" (${cfg.max}).`);
    }
    if (!Array.isArray(slide.series) || !slide.series.length) {
      throw new Error(`Explore slide${slideRef(slide)}: "series" must hold at least ` +
        'one line with an "expr" formula.');
    }
    const xStep = Number.isFinite(Number(cfg.step)) && Number(cfg.step) > 0
      ? Number(cfg.step) : (max - min) / 20;
    const stepCount = Math.floor((max - min) / xStep + 1e-9);
    if (stepCount < 1) {
      throw new Error(`Explore slide${slideRef(slide)}: "x.step" (${cfg.step}) is too ` +
        'large for the range from x.min to x.max.');
    }
    const places = Math.max(decimalsOf(min), decimalsOf(xStep));
    const clean = v => Number(v.toFixed(Math.min(places, 12)));
    const top = clean(min + stepCount * xStep);
    const span = top - min;
    const snap = v => clean(min +
      clamp(Math.round(((Number.isFinite(Number(v)) ? Number(v) : min) - min) / xStep),
        0, stepCount) * xStep);
    const indexOf = v => clamp(
      Math.round(((Number.isFinite(Number(v)) ? Number(v) : min) - min) / xStep),
      0, stepCount);
    const startValue = snap(cfg.start != null ? cfg.start : min);
    const endValue = snap(cfg.end != null ? cfg.end : max);

    const sampleXs = [];
    if (stepCount <= 320) {
      for (let k = 0; k <= stepCount; k++) sampleXs.push(clean(min + k * xStep));
    }
    for (let k = 0; k <= 200; k++) sampleXs.push(min + (top - min) * k / 200);
    sampleXs.sort((a, b) => a - b);
    const xs = sampleXs.filter((v, i) => !i || Math.abs(v - sampleXs[i - 1]) > 1e-12);

    const series = slide.series.map((item, i) => {
      if (!item || typeof item !== 'object') {
        throw new Error(`Explore slide${slideRef(slide)}: series ${i + 1} must be an ` +
          'object with an "expr" formula.');
      }
      const evaluator = compileFormula(slide, item, i);
      const evalAt = evaluator || (v => valueFromPoints(item.points || [], v));
      const runs = [];
      if (evaluator) {
        const ys = xs.map(xv => Number(evalAt(xv)));
        const finiteAbs = ys.filter(Number.isFinite).map(Math.abs)
          .sort((a, b) => a - b);
        const med = finiteAbs.length ? finiteAbs[Math.floor(finiteAbs.length / 2)] : 0;
        const threshold = Math.max(med * 12, 1e-9);
        const pole = (x1, y1, x2, y2) => {
          if (!((y1 < 0 && y2 > 0) || (y1 > 0 && y2 < 0))) return false;
          if (Math.min(Math.abs(y1), Math.abs(y2)) < threshold) return false;
          const mid = Number(evalAt((x1 + x2) / 2));
          return !Number.isFinite(mid) ||
            Math.abs(mid) > Math.max(Math.abs(y1), Math.abs(y2)) ||
            Math.min(Math.abs(y1), Math.abs(y2)) > 4 * threshold;
        };
        let run = [];
        for (let k = 0; k < xs.length; k++) {
          const xv = xs[k], yv = ys[k];
          if (!Number.isFinite(yv)) {
            if (run.length) { runs.push(run); run = []; }
            continue;
          }
          if (run.length) {
            const [px, py] = run[run.length - 1];
            if (pole(px, py, xv, yv)) { runs.push(run); run = []; }
          }
          run.push([xv, yv]);
        }
        if (run.length) runs.push(run);
      } else {
        let run = [];
        for (const point of item.points) {
          const px = Array.isArray(point) ? Number(point[0]) : NaN;
          const py = Array.isArray(point) ? Number(point[1]) : NaN;
          const valid = Number.isFinite(px) && Number.isFinite(py) &&
            px >= min - 1e-9 && px <= top + 1e-9;
          if (valid) run.push([px, py]);
          else if (run.length) { runs.push(run); run = []; }
        }
        if (run.length) runs.push(run);
        const first = runs[0];
        if (first && first[0][0] > min + 1e-9) first.unshift([min, first[0][1]]);
        const lastRun = runs[runs.length - 1];
        if (lastRun && lastRun[lastRun.length - 1][0] < top - 1e-9) {
          lastRun.push([top, lastRun[lastRun.length - 1][1]]);
        }
      }
      return { ...item, evalAt, runs, points: runs.flat(), shownAt: -1 };
    });

    const xUnit = plain(cfg.unit || '');
    const xDecimals = cfg.decimals != null ? Number(cfg.decimals)
      : Math.max(decimalsOf(xStep), decimalsOf(min));
    const xOpts = { decimals: xDecimals };
    if (xUnit) xOpts.unit = xUnit;
    const seriesOpts = series.map(item => {
      let maxAbs = 0;
      item.runs.forEach(run => run.forEach(p => {
        if (Math.abs(p[1]) > maxAbs) maxAbs = Math.abs(p[1]);
      }));
      let decimals = decimalsOf(xStep);
      if (maxAbs > 0 && maxAbs < 1) {
        decimals = Math.max(decimals, Math.ceil(-Math.log10(maxAbs) - 1e-9));
      }
      const opts = {
        decimals: item.decimals != null ? Number(item.decimals) : decimals,
        auto: item.decimals == null
      };
      const unit = plain(item.unit || '');
      if (unit) opts.unit = unit;
      return opts;
    });
    const seriesText = (yv, i) => {
      const opts = seriesOpts[i];
      let d = opts.decimals;
      if (opts.auto && yv !== 0 && d != null) {
        while (d < 12 && Number(yv.toFixed(d)) === 0) d++;
      }
      return numberText(yv, d === opts.decimals ? opts : {...opts, decimals: d});
    };
    const noValue = plain(W.chartNoValue || 'no value');

    const svg = $('.cht', el), knob = $('.knb', el), read = $('.read', el);
    const track = $('.trk', el), fill = $('.fil', el), sv = $('.sv', el);
    const sl = $('.sl', el), hit = $('.hit', el);
    track.setAttribute('dir', 'ltr');

    const live = document.createElement('span');
    live.className = 'live';
    live.setAttribute('role', 'status');
    live.setAttribute('aria-live', 'polite');
    live.setAttribute('aria-atomic', 'true');
    sl.append(live);

    let graph = null, graphPaths = [], drawable = [], value = endValue;
    let announceTimer = null, announcePending = false;

    const clearAnnounce = () => {
      if (announceTimer) clearTimeout(announceTimer);
      announceTimer = null;
    };
    const flushAnnounce = () => {
      clearAnnounce();
      announcePending = false;
      if (!el.classList.contains('on')) return;
      live.textContent = (read.innerText || read.textContent || '').trim();
    };
    const announceLater = (delay = 500) => {
      clearAnnounce();
      announcePending = true;
      announceTimer = setTimeout(() => { announceTimer = null; flushAnnounce(); }, delay);
    };

    const insertMark = (run, markValue, markY) => {
      if (!Number.isFinite(markY) || !run.length) return run;
      if (markValue < run[0][0] - 1e-9 ||
          markValue > run[run.length - 1][0] + 1e-9) return run;
      const out = [];
      let done = false;
      for (const p of run) {
        if (!done && p[0] > markValue + 1e-9) { out.push([markValue, markY]); done = true; }
        if (!done && Math.abs(p[0] - markValue) <= 1e-9) {
          out.push([p[0], markY]);
          done = true;
          continue;
        }
        out.push(p);
      }
      if (!done) out.push([markValue, markY]);
      return out;
    };
    const pathData = (item, markValue, markY) => {
      let d = '';
      item.runs.forEach(run => {
        const pts = insertMark(run, markValue, markY);
        pts.forEach((pt, k) => {
          d += `${k ? 'L' : 'M'}${graph.X(pt[0]).toFixed(1)} ${graph.Y(pt[1]).toFixed(1)}`;
        });
      });
      return d;
    };

    const render = v => {
      value = clamp(v, min, max);
      const values = series.map(item => item.evalAt(value));
      const percent = span > 0 ? (value - min) / span * 100 : 0;
      // While the handle glides between two steps, the words speak of the nearest step.
      const step = snap(value);
      const xText = numberText(step, xOpts);
      const resultText = series.map(item => item.evalAt(step)).map((yv, i) =>
        Number.isFinite(yv) ? seriesText(yv, i) : noValue);
      if (graph && typeof graph.X === 'function') {
        const X = graph.X(value);
        drawable.forEach((item, j) => {
          const path = graphPaths[j];
          if (!path) return;
          const idx = series.indexOf(item);
          const yv = idx >= 0 ? values[idx] : item.evalAt(value);
          path.setAttribute('d', pathData(item, value, Number.isFinite(yv) ? yv : NaN));
        });
        const circles = series.map((item, i) => {
          const yv = values[i];
          if (!Number.isFinite(yv)) return '';
          const k = item.shownAt >= 0 ? item.shownAt : i;
          return `<circle cx="${X}" cy="${graph.Y(yv)}" r="${chMarkR() + 3}" ` +
            `fill="${item.hi ? 'var(--hi)' : `var(--c${k + 1},var(--ink))`}" ` +
            'stroke="var(--panel,var(--bg))" stroke-width="5"/>';
        }).join('');
        const mk = $('.mk', svg);
        if (mk) {
          mk.innerHTML =
            `<path d="M${X} ${graph.top}V${graph.bot}" stroke="var(--ink)" stroke-width="2.5" ` +
            'stroke-dasharray="3 9" stroke-linecap="round"/>' + circles;
        }
      }
      const map = { x: xText };
      const letters = 'abcdefghijklmnopqrstuvwyz';
      series.forEach((item, i) => {
        if (letters[i]) map[letters[i]] = resultText[i];
      });
      read.innerHTML = tx(slide.say || '').replace(/\{(\w)\}/g, (match, c) =>
        map[c] != null ? `<b class="lv l${c}">${esc(map[c])}</b>` : match);
      sv.textContent = xText;
      knob.style.insetInlineStart = percent + '%';
      fill.style.width = percent + '%';
      knob.setAttribute('aria-valuenow',
        String(Number(step.toFixed(Math.min(places, 10)))));
      knob.setAttribute('aria-valuemin', String(min));
      knob.setAttribute('aria-valuemax', String(top));
      const parts = [xText];
      series.forEach((item, i) => {
        const name = item.name ? plain(item.name) + ' ' : '';
        parts.push(name + resultText[i]);
      });
      knob.setAttribute('aria-valuetext',
        parts.join(W.practiceListSep != null ? W.practiceListSep : ', '));
    };

    const set = (v, mode = 'none') => {
      const snapped = snap(v);
      value = snapped;
      render(snapped);
      if (mode === 'instant') flushAnnounce();
      else if (mode === 'debounce') announceLater();
      return snapped;
    };

    const setIndex = (index, mode = 'none') => {
      const snapped = clean(min + clamp(index, 0, stepCount) * xStep);
      value = snapped;
      render(snapped);
      if (mode === 'instant') flushAnnounce();
      else if (mode === 'debounce') announceLater();
      return snapped;
    };

    const drawGraph = () => {
      drawable = series.filter(item => item.points.length > 0);
      series.forEach(item => { item.shownAt = -1; });
      drawable.forEach((item, j) => { item.shownAt = j; });
      graph = null;
      graphPaths = [];
      if (!drawable.length) {
        const dir = /[\p{Script=Arabic}\p{Script=Hebrew}]/u.test(noValue) ? 'rtl' : 'ltr';
        svg.innerHTML = `<text x="50%" y="52%" text-anchor="middle" font-size="30" ` +
          `fill="var(--sub)" style="direction:${dir}">${esc(noValue)}</text>`;
        return;
      }
      graph = lines(svg, {
        ...slide, series: drawable, xunit: xUnit, xdomain: [min, top]
      });
      if (!graph || typeof graph.X !== 'function') return;
      graphPaths = $$('path.dr', svg);
    };

    const dragTo = event => {
      const box = track.getBoundingClientRect();
      if (!box.width) return;
      const q = clamp((event.clientX - box.left) / box.width, 0, 1);
      set(min + q * span, 'none');
    };

    const stopIntro = () => {
      stop();
      settle();
    };

    const nudge = d => {
      stopIntro();
      setIndex(indexOf(value) + d, 'debounce');
    };

    const key = event => {
      if (event.ctrlKey || event.metaKey || event.altKey) return false;
      if (event.target !== knob && !knob.contains(event.target)) return false;
      const k = event.key;
      if (k === ' ' || k === 'Enter') {
        event.preventDefault();
        next();
        return true;
      }
      let delta = null, target = null;
      if (k === 'ArrowLeft') delta = -1;
      else if (k === 'ArrowRight') delta = 1;
      else if (k === 'ArrowUp') delta = 1;
      else if (k === 'ArrowDown') delta = -1;
      else if (k === 'Home') target = 0;
      else if (k === 'End') target = stepCount;
      else return false;
      event.preventDefault();
      stopIntro();
      if (delta != null) setIndex(indexOf(value) + delta, 'debounce');
      else setIndex(target, 'debounce');
      return true;
    };

    const onKeyUp = event => {
      if (!announcePending) return;
      if (event.target === knob || knob.contains(event.target) ||
          ['+', '=', '-'].includes(event.key)) {
        flushAnnounce();
      }
    };
    let listening = false;
    const listen = () => {
      if (!listening) { addEventListener('keyup', onKeyUp); listening = true; }
    };
    listen();

    [knob, hit].forEach(node => {
      node.addEventListener('click', event => {
        event.stopPropagation();
        if (event.detail > 0 && document.activeElement === knob) knob.blur();
      });
      node.addEventListener('pointerdown', event => {
        if (event.button != null && event.button !== 0) return;
        if (event.isPrimary === false) return;
        event.preventDefault();
        if (document.activeElement === knob) knob.blur();
        stopIntro();
        clearAnnounce();
        announcePending = false;
        try { node.setPointerCapture(event.pointerId); } catch (_) {}
        dragTo(event);
        const move = q => dragTo(q);
        const done = () => {
          node.removeEventListener('pointermove', move);
          node.removeEventListener('pointerup', done);
          node.removeEventListener('pointercancel', done);
          node.removeEventListener('lostpointercapture', done);
          flushAnnounce();
        };
        node.addEventListener('pointermove', move);
        node.addEventListener('pointerup', done);
        node.addEventListener('pointercancel', done);
        node.addEventListener('lostpointercapture', done);
      });
    });

    return {
      draw() {
        drawGraph();
        render(value);
      },
      reset() {
        listen();
        clearAnnounce();
        announcePending = false;
        live.textContent = '';
        set(startValue, 'none');
      },
      intro(done) {
        later(900, () => tween(startValue, endValue, 2200, v => render(v), () => {
          set(endValue, 'instant');
          done && done();
        }));
      },
      end() { set(endValue, 'instant'); },
      nudge,
      key,
      leave() {
        clearAnnounce();
        announcePending = false;
        if (listening) { removeEventListener('keyup', onKeyUp); listening = false; }
      }
    };
  };
})();
