/* Extra slide types: table, quote, break, code, callouts, and photos without custom.js.
   Adds T entries, wraps T entries for image, and live parts for break, table and callouts. */
{
if (W.showStartBreak == null) W.showStartBreak = 'Start the break timer';
const PHOTO = '__types_photo__';
const photoTypes = ['cover', 'statement', 'picture', 'thanks'];
const img = slide => photoTag(slide);

/* A photo field behaves like the style's own art slot, so wrap the existing T entries. */
const KIT_ART = window.KIT_ART || (window.KIT_ART = {});
KIT_ART[PHOTO] = (w, h, slide) => img(slide);
photoTypes.forEach(type => {
  const base = T[type];
  T[type] = slide => {
    if (slide.image) slide.art = PHOTO;
    let html = base(slide);
    if (slide.image && ST.name === 'stage' && (type === 'cover' || type === 'thanks')) {
      html = html.replace(' data-fit', '');
    }
    return html;
  };
});

/* 50-build checks slide.art before T runs; mark the deck source during build, then restore it. */
const restore = [];
const prepare = slide => {
  if (!slide || !slide.image || !photoTypes.includes(slide.type)) return;
  restore.push([slide, Object.prototype.hasOwnProperty.call(slide, 'art'), slide.art]);
  slide.art = PHOTO;
};
(D.sections || []).forEach(section => (section.slides || []).forEach(prepare));
(D.backup || []).forEach(prepare);
Promise.resolve().then(() => restore.forEach(([slide, had, old]) => {
  if (had) slide.art = old;
  else delete slide.art;
}));

/* Quote marks follow the language, not the direction of the page. */
const quoteMarks = () => {
  const lang = String(D.lang || 'en').toLowerCase();
  if (lang.startsWith('ar')) return ['«', '»'];
  if (lang.startsWith('fr')) return ['«\u00a0', '\u00a0»'];
  if (lang.startsWith('de')) return ['„', '“'];
  if (lang.startsWith('ja') || lang.startsWith('zh')) return ['「', '」'];
  return ['“', '”'];
};

const DIGIT = '0-9\u0660-\u0669\u06F0-\u06F9';
const NUMBER_RE = new RegExp('^([^' + DIGIT + ']*?)' +
  '([+\\-\\u2212]?[' + DIGIT + '](?:[' + DIGIT + '\\u066B\\u066C.,\'\\u00A0\\u202F ]*[' +
  DIGIT + '])?)([^' + DIGIT + ']*)$');
let decimalSep = null;
const decimal = () => {
  if (decimalSep) return decimalSep;
  decimalSep = '.';
  try {
    const part = new Intl.NumberFormat(D.locale || 'en-US')
      .formatToParts(1.1).find(item => item.type === 'decimal');
    if (part) decimalSep = part.value;
  } catch (_) { /* use the plain point */ }
  return decimalSep;
};
const splitNumber = token => {
  const sep = decimal();
  let at = token.lastIndexOf(sep);
  if (at < 1 && sep !== '.') at = token.lastIndexOf('.');
  if (at < 1 && token.includes('\u066B')) at = token.lastIndexOf('\u066B');
  if (at < 1 && sep !== ',') {
    const parts = token.split(',');
    if (parts.length === 2 && parts[1].length && parts[1].length !== 3) at = token.lastIndexOf(',');
  }
  if (at < 1) return {whole: token, frac: ''};
  return {whole: token.slice(0, at), frac: token.slice(at)};
};
const readCell = value => {
  const raw = String(fill(value) ?? '').trim();
  if (!raw || raw.includes('**') || raw.includes('\n')) return null;
  const match = NUMBER_RE.exec(raw);
  if (!match) return null;
  if (/[\p{L}]/u.test(match[1]) || /[\p{L}]/u.test(match[3])) return null;
  const split = splitNumber(match[2]);
  return {pre: match[1], whole: split.whole, frac: split.frac, tail: match[3]};
};

T.table = slide => {
  const columns = (Array.isArray(slide.columns) ? slide.columns : []).map(col => fill(col));
  const rows = (Array.isArray(slide.rows) ? slide.rows : [])
    .map(row => (Array.isArray(row) ? row : [row]));
  const width = Math.max(columns.length, ...rows.map(row => row.length), 0);
  const cells = rows.map(row => Array.from({length: width}, (_, i) =>
    i < row.length ? row[i] : ''));
  const nums = cells.map(row => row.map(readCell));
  const cols = Array.from({length: width}, (_, c) => {
    let iw = 0, fw = 0, any = false;
    nums.forEach(row => {
      const item = row[c];
      if (!item) return;
      any = true;
      iw = Math.max(iw, (item.pre + item.whole).length);
      fw = Math.max(fw, item.frac.length);
    });
    return {iw: iw || 1, fw, any};
  });
  const rowHead = width > 0 && !cols[0].any;
  const hi = slide.hi && typeof slide.hi === 'object' ? slide.hi : {};
  const hiRow = Number.isInteger(hi.row) ? hi.row : -1;
  const hiCol = Number.isInteger(hi.column) ? hi.column : -1;
  const over = rows.length === 0 || rows.length > 8 || width === 0 || width > 6 ||
    columns.length > 6 || rows.some(row => row.length > 6);
  const cellsCount = rows.length * width;
  const small = cellsCount > 0 && cellsCount <= 6 ? ' small' : '';
  const headCells = Array.from({length: width}, (_, c) => {
    const cls = [cols[c].any ? 'numh' : '', hiCol === c ? 'hi' : ''].filter(Boolean).join(' ');
    return `<th scope="col"${cls ? ` class="${cls}"` : ''}>${tx(columns[c] ?? '')}</th>`;
  }).join('');
  const body = rows.map((row, r) => {
    const cellsHtml = Array.from({length: width}, (_, c) => {
      const item = nums[r] ? nums[r][c] : null;
      const isHead = rowHead && c === 0;
      let html;
      if (item) {
        html = `<span class="nv" style="--iw:${cols[c].iw};--fw:${cols[c].fw}">` +
          `<span class="whole">${esc(item.pre + item.whole)}</span>` +
          `<span class="frac">${esc(item.frac)}</span>` +
          `<span class="tail">${pctWrap(esc(item.tail))}</span></span>`;
      } else {
        html = tx(cells[r][c] ?? '');
      }
      const cls = [item ? 'num' : '', hiCol === c ? 'hi' : '',
        isHead ? 'rh' : ''].filter(Boolean).join(' ');
      const tag = isHead ? 'th' : 'td';
      const scope = isHead ? ' scope="row"' : '';
      return `<${tag}${scope}${cls ? ` class="${cls}"` : ''}>${html}</${tag}>`;
    }).join('');
    return `<tr class="fx${hiRow === r ? ' hi' : ''}" data-s="${r + 1}">${cellsHtml}</tr>`;
  }).join('');
  return head(slide) +
    `<div class="b tbl${small}"${over ? ' data-over="1" data-limit="1"' : ''}>` +
    `<table><thead><tr>${headCells}</tr></thead><tbody>${body}</tbody></table></div>`;
};

const stageScale = () => (stage.getBoundingClientRect().width / 1920) || 1;
const textWidth = span => {
  if (!span || !span.firstChild) return 0;
  const range = document.createRange();
  range.selectNodeContents(span);
  return range.getBoundingClientRect().width / stageScale();
};

PART.table = (slide, el) => ({
  draw() {
    const wrap = $('.tbl', el);
    const table = wrap && $('table', wrap);
    if (!table) return;
    const style = getComputedStyle(wrap);
    const small = wrap.classList.contains('small');
    const parent = wrap.parentElement;
    const padX = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight);
    const padY = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom);
    const availW = small
      ? (parent.clientWidth || 1920) * .86 - padX
      : wrap.clientWidth - padX;
    const availH = small
      ? (parent.clientHeight || 1080) * .68 - padY
      : wrap.clientHeight - padY;
    const fits = () => table.scrollWidth <= availW + 1 && table.offsetHeight <= availH + 1 &&
      $$('td, th', table).every(cell => cell.scrollWidth <= cell.clientWidth + 1);
    const measureCols = () => {
      const cols = new Map();
      $$('tbody tr', table).forEach(row => $$('td, th', row).forEach(cell => {
        const nv = $('.nv', cell);
        if (!nv) return;
        const entry = cols.get(cell.cellIndex) || {w: 0, f: 0, list: []};
        entry.w = Math.max(entry.w, textWidth($('.whole', nv)));
        entry.f = Math.max(entry.f, textWidth($('.frac', nv)));
        entry.list.push(nv);
        cols.set(cell.cellIndex, entry);
      }));
      cols.forEach(entry => entry.list.forEach(nv => {
        nv.style.setProperty('--w', Math.ceil(entry.w) + 'px');
        nv.style.setProperty('--f', Math.ceil(entry.f) + 'px');
      }));
    };
    const rows = $$('tbody tr', table).length;
    const cols = $$('thead th', table).length;
    const cells = rows * cols;
    const start = cells <= 2 ? 96 : cells <= 4 ? 72 : cells <= 6 ? 62 :
      rows <= 2 ? 52 : rows <= 4 ? 48 : rows === 5 ? 42 :
      rows === 6 ? 38 : rows === 7 ? 34 : 31;
    let size = Math.max(30, start);
    const apply = value => {
      table.style.setProperty('--ts', value + 'px');
      measureCols();
    };
    apply(size);
    while (size > 30 && !fits()) {
      size--;
      apply(size);
    }
    const over = wrap.dataset.limit === '1' || !fits();
    if (over) wrap.dataset.over = '1';
    else delete wrap.dataset.over;
  }
});

T.quote = slide => {
  const marks = quoteMarks();
  const text = slide.text || slide.title || '';
  return `<div class="b quo${slide.image ? ' has-img' : ''}">` +
    `<div ${fx(0, 'qmain')}>` +
      `<blockquote class="qbody"><p class="qtext" data-fit>` +
        `<span class="qm open" aria-hidden="true">${marks[0]}</span>` +
        `<span class="qsay">${tx(text)}</span>` +
        `<span class="qm close" aria-hidden="true">${marks[1]}</span>` +
      `</p></blockquote>` +
      `<footer class="qwho">` +
        (slide.who ? `<cite>${tx(slide.who)}</cite>` : '') +
        (slide.role ? `<span class="qrole">${tx(slide.role)}</span>` : '') +
      `</footer>` +
    `</div>` +
    (slide.image ? `<figure ${fx(1, 'qfig')}>${img(slide)}</figure>` : '') +
    `</div>`;
};

const clockText = total => {
  const m = Math.floor(total / 60), s = total % 60;
  if (m < 60) return localDigits(m + ':' + String(s).padStart(2, '0'));
  const h = Math.floor(m / 60);
  return localDigits(h + ':' + String(m % 60).padStart(2, '0') +
    ':' + String(s).padStart(2, '0'));
};
const timeOfDay = ms => {
  const when = new Date(Date.now() + ms);
  try {
    return when.toLocaleTimeString(D.locale || 'en-US',
      {hour: '2-digit', minute: '2-digit'});
  } catch (_) {
    return localDigits(String(when.getHours()).padStart(2, '0') + ':' +
      String(when.getMinutes()).padStart(2, '0'));
  }
};

T.break = slide => {
  const minutes = Number(slide.minutes);
  const total = Number.isFinite(minutes) && minutes > 0 ? Math.round(minutes * 60) : 300;
  return head(slide) +
    `<div class="b brk${slide.title ? '' : ' no-title'}" data-total="${total}">` +
      `<div class="bclock"><b class="clock num" role="timer" aria-label="${esc(W.breakTime)}">` +
      `${clockText(total)}</b><p class="state" aria-live="polite">${esc(W.breakReady)}</p></div>` +
      `<div class="bside">` +
        (slide.text ? `<p class="btext">${tx(slide.text)}</p>` : '') +
        `<p class="cont"><span>${esc(W.breakBack)}</span> <b class="at num"></b></p>` +
        `<div class="bbtns"><button type="button" class="go">${esc(W.breakStart)}</button>` +
        `<button type="button" class="plus">${esc(W.breakPlus)}</button></div>` +
      `</div>` +
    `</div>`;
};

PART.break = (slide, el) => {
  const root = $('.brk', el);
  const clock = $('.clock', el), at = $('.at', el), state = $('.state', el);
  const go = $('.go', el), plus = $('.plus', el);
  const total = +(root && root.dataset.total) || 300;
  let remaining = total * 1000, mode = 'idle', endsAt = 0, timer = null;
  let fresh = true, inLeave = false;
  const clear = () => {
    if (timer) clearInterval(timer);
    timer = null;
  };
  const paint = () => {
    clock.textContent = clockText(Math.ceil(remaining / 1000));
    at.textContent = timeOfDay(remaining);
    const label = mode === 'running' ? W.breakRunning : mode === 'paused' ? W.breakPaused
      : mode === 'done' ? W.breakDone : W.breakReady;
    if (state.textContent !== label) state.textContent = label;
    if (root) root.dataset.state = mode;
    const action = mode === 'running' ? 'breakPause' : mode === 'paused' ? 'breakResume'
      : mode === 'done' ? 'breakAgain' : 'breakStart';
    go.textContent = W[action];
    el.classList.toggle('done', mode === 'done');
  };
  const tick = () => {
    if (mode !== 'running') return;
    remaining = Math.max(0, endsAt - Date.now());
    if (remaining <= 0) {
      remaining = 0;
      mode = 'done';
      clear();
    }
    paint();
  };
  const start = () => {
    if (mode === 'running') return;
    if (mode === 'done') remaining = total * 1000;
    mode = 'running';
    endsAt = Date.now() + remaining;
    el.classList.add('rev');
    clear();
    timer = setInterval(tick, 200);
    paint();
  };
  const pause = () => {
    if (mode !== 'running') return;
    remaining = Math.max(0, endsAt - Date.now());
    mode = remaining > 0 ? 'paused' : 'done';
    if (!remaining) remaining = 0;
    clear();
    paint();
  };
  const resetAll = () => {
    clear();
    remaining = total * 1000;
    mode = 'idle';
    el.classList.remove('rev', 'done');
    paint();
  };
  go.addEventListener('click', () => (mode === 'running' ? pause() : start()));
  plus.addEventListener('click', () => {
    remaining += 60000;
    if (mode === 'done') mode = 'paused';
    if (mode === 'running') endsAt += 60000;
    paint();
  });
  paint();
  return {
    says() { return mode === 'idle' ? 'showStartBreak' : ''; },
    next() {
      if (mode === 'idle') {
        start();
        return true;
      }
      return false;
    },
    reset() {
      if (fresh) { fresh = false; resetAll(); return; }
      if (inLeave) { resetAll(); return; }
      paint();
    },
    leave() {
      inLeave = true;
      Promise.resolve().then(() => { inLeave = false; });
    },
    draw() { paint(); }
  };
};

const CODE_KW = {
  js: new Set(('const let var function return if else for while class extends new this ' +
    'import export from default async await try catch finally throw typeof in of true false ' +
    'null undefined switch case break continue').split(' ')),
  py: new Set(('def class return if elif else for while in not and or import from as with try ' +
    'except finally True False None pass break continue lambda yield async await').split(' ')),
  sql: new Set(('select from where join on group by order having limit as and or not null insert ' +
    'into values update set delete create table distinct count sum avg case when then else end')
    .split(' '))
};
const keywordsFor = language => {
  const lang = String(language || '').toLowerCase();
  if (/^(py|python)/.test(lang)) return CODE_KW.py;
  if (/^(sql|postgres|sqlite|mysql)/.test(lang)) return CODE_KW.sql;
  if (/^(html|css|json|xml|yaml|yml|markdown|md|text|txt)/.test(lang)) return null;
  return CODE_KW.js;
};
const codeText = slide => fillRaw(String(slide.code ?? '')).replace(/\r\n?/g, '\n');
const codeLine = (line, keywords) => {
  if (!keywords || !keywords.size) return esc(line);
  let out = '', last = 0;
  const re = /[A-Za-z_][A-Za-z0-9_]*/g;
  let match;
  while ((match = re.exec(line))) {
    if (!keywords.has(match[0])) continue;
    out += esc(line.slice(last, match.index)) + `<span class="kw">${esc(match[0])}</span>`;
    last = match.index + match[0].length;
  }
  return out + esc(line.slice(last));
};

T.code = slide => {
  const raw = codeText(slide);
  const lines = raw.split('\n');
  if (lines.length > 1 && lines[lines.length - 1] === '') lines.pop();
  const marked = new Set((Array.isArray(slide.lines) ? slide.lines : [])
    .map(Number).filter(n => Number.isInteger(n)));
  const keywords = keywordsFor(fill(slide.language));
  const items = lines.map((line, i) => {
    const n = i + 1, hl = marked.has(n);
    return `<li class="ln${hl ? ' hl' : ''}">` +
      `<span class="no num" aria-hidden="true">${n}</span>` +
      `<span class="mk" aria-hidden="true"></span>` +
      `<span class="tx">${codeLine(line, keywords) || ' '}</span></li>`;
  }).join('');
  const short = lines.length <= 3 ? ' small' : '';
  return head(slide) +
    `<div class="b codewrap${short}">` +
      (slide.language ? `<span class="clang" dir="ltr">${esc(fill(slide.language))}</span>` : '') +
      `<pre class="code" dir="ltr" tabindex="0" ` +
      `aria-label="${esc(plain(slide.title || slide.language || 'Code'))}">` +
      `<code><ol class="lines">${items || '<li class="ln"><span class="tx"> </span></li>'}</ol></code>` +
      `</pre>` +
    `</div>`;
};

PART.code = (slide, el) => ({
  draw() {
    const wrap = $('.codewrap', el);
    const pre = wrap && $('.code', wrap);
    if (!pre) return;
    const fits = () => pre.scrollWidth <= pre.clientWidth + 1 &&
      pre.scrollHeight <= pre.clientHeight + 1;
    const lines = $$('.ln', pre).length;
    let size = lines <= 1 ? 72 : lines <= 2 ? 60 : lines <= 3 ? 52 : 40;
    const apply = value => pre.style.setProperty('--cs', value + 'px');
    apply(size);
    while (size > 26 && !fits()) {
      size--;
      apply(size);
    }
    const over = !fits();
    if (over) wrap.dataset.over = '1';
    else delete wrap.dataset.over;
  }
});

const point = (value, fallback) => {
  const n = Number(value);
  return Number.isFinite(n) ? clamp(n, 0, 100) : fallback;
};

T.callouts = slide => {
  const all = Array.isArray(slide.items) ? slide.items : [];
  const items = all.slice(0, 6);
  const marks = items.map((item, i) => {
    const x = point(item.x, 50), y = point(item.y, 50);
    const dx = x > 78 ? -38 : 38;
    const dy = y < 18 ? 38 : -38;
    const len = Math.hypot(dx, dy);
    const ang = Math.atan2(dy, dx) * 180 / Math.PI;
    return `<li class="mark fx" data-s="${i + 1}" style="left:${x}%;top:${y}%;` +
      `--mx:${dx}px;--my:${dy}px;--lead-len:${len.toFixed(1)}px;` +
      `--lead-a:${ang.toFixed(2)}deg">` +
      `<i class="lead" aria-hidden="true"></i>` +
      `<b class="pin" aria-hidden="true">${esc(localDigits(i + 1))}</b></li>`;
  }).join('');
  const list = items.map((item, i) =>
    `<li class="citem fx" data-s="${i + 1}">` +
      `<span class="cn" aria-hidden="true">${esc(localDigits(i + 1))}</span>` +
      `<p class="ctext">${tx(item.text || '')}</p></li>`).join('');
  const few = items.length <= 2 ? ' few' : '';
  return head(slide) +
    `<div class="b cal${few}"` +
      (all.length > 6 ? ' data-over="1" data-limit="1"' : '') + `>` +
      `<div class="cal-cell"><figure class="cal-fig"><div class="frame">` +
        photoTag(slide, 'shotimg') +
        `<ol class="marks" aria-hidden="true">${marks}</ol>` +
      `</div></figure></div>` +
      `<ol class="cal-list">${list}</ol>` +
    `</div>`;
};

PART.callouts = (slide, el) => {
  const cal = $('.cal', el);
  const cell = $('.cal-cell', el);
  const fig = $('.cal-fig', el);
  const frame = $('.frame', el);
  const shot = $('.cal-fig .shotimg', el);
  const list = $('.cal-list', el);
  const limit = (Array.isArray(slide.items) ? slide.items : []).length > 6;
  const fitFrame = () => {
    if (!cell || !fig || !frame || !shot || !shot.naturalWidth) return;
    const style = getComputedStyle(fig);
    const padX = parseFloat(style.paddingLeft) + parseFloat(style.paddingRight) +
      parseFloat(style.borderLeftWidth) + parseFloat(style.borderRightWidth);
    const padY = parseFloat(style.paddingTop) + parseFloat(style.paddingBottom) +
      parseFloat(style.borderTopWidth) + parseFloat(style.borderBottomWidth);
    const width = cell.clientWidth - padX;
    const height = cell.clientHeight - padY;
    if (width <= 0 || height <= 0) return;
    const nw = shot.naturalWidth, nh = shot.naturalHeight;
    const k = Math.min(width / nw, height / nh);
    frame.style.width = Math.max(1, Math.floor(nw * k)) + 'px';
    frame.style.height = Math.max(1, Math.floor(nh * k)) + 'px';
  };
  const fitList = () => {
    if (!cal || !list) return;
    const items = $$('.citem', list);
    const texts = $$('.ctext', list);
    if (!items.length) return;
    list.style.gap = '';
    items.forEach(item => { item.style.paddingTop = ''; item.style.paddingBottom = ''; });
    texts.forEach(text => { text.style.fontSize = ''; restoreSoftWords(text); });
    const gap = parseFloat(getComputedStyle(list).rowGap) || 0;
    const pads = items.map(item => [
      parseFloat(getComputedStyle(item).paddingTop) || 0,
      parseFloat(getComputedStyle(item).paddingBottom) || 0
    ]);
    const bases = texts.map(text => parseFloat(getComputedStyle(text).fontSize) || 16);
    const boost = items.length <= 2 ? 1.3 : 1;
    const apply = k => {
      texts.forEach((text, i) => {
        text.style.fontSize = (bases[i] * boost * k) + 'px';
      });
      list.style.gap = (gap * k) + 'px';
      items.forEach((item, i) => {
        item.style.paddingTop = (pads[i][0] * k) + 'px';
        item.style.paddingBottom = (pads[i][1] * k) + 'px';
      });
    };
    const fits = () => {
      const gapNow = parseFloat(getComputedStyle(list).rowGap) || 0;
      const total = items.reduce((sum, item) => sum + item.offsetHeight, 0) +
        gapNow * (items.length - 1);
      if (total > list.clientHeight + 1) return false;
      if (!items.every(item => item.scrollWidth <= item.clientWidth + 1)) return false;
      return texts.every(text => !wordTooWide(text));
    };
    let k = 1;
    apply(k);
    while (!fits() && k > .5) {
      k = Math.max(.5, k - .03);
      apply(k);
    }
    if (!fits()) breakLongWords(texts.filter(text => wordTooWide(text)));
    const over = limit || !fits();
    if (over) cal.dataset.over = '1';
    else delete cal.dataset.over;
  };
  const draw = () => { fitFrame(); fitList(); };
  if (shot) shot.addEventListener('load', () => { fitFrame(); });
  return { draw };
};
}
