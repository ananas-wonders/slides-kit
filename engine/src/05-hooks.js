/* Shared hooks, so that a feature can live in its own file.
   Offers: on(), emit(), bindKey(), keyFor(), safely(), plainSlideHTML(), recordProblem(). */
const listeners = {};
/* events: 'ready'; 'leave' and 'show' with the slide index; 'change' (anything the presenter window shows) */
const on = (name, fn) => { (listeners[name] ||= []).push(fn); };
const emit = (name, detail) => (listeners[name] || []).forEach(fn => fn(detail));

/* one list of keys: bindKey('g', 'Jump to a slide', openJump). The help card reads the same list. */
const boundKeys = new Map();
const bindKey = (keys, help, action) =>
  [].concat(keys).forEach((k, i) => boundKeys.set(k.toLowerCase(), {help: i ? '' : help, action}));

/* Typed keys on other layouts: Arabic-Indic digits and the Arabic question mark
   stand for their Latin twins. A Latin letter always wins over its physical key. */
const keyChar = value => {
  const s = String(value ?? '');
  if (s === '؟') return '?';
  if (s === '،') return ',';
  if (/^[\u0660-\u0669]$/.test(s)) return String(s.charCodeAt(0) - 0x0660);
  if (/^[\u06F0-\u06F9]$/.test(s)) return String(s.charCodeAt(0) - 0x06F0);
  return s.toLowerCase();
};
const keyCode = event => {
  const code = String(event.code || '');
  if (/^Key[A-Z]$/.test(code)) return code.slice(3).toLowerCase();
  if (/^(?:Digit|Numpad)[0-9]$/.test(code)) return code.slice(-1);
  if (code === 'Period' || code === 'NumpadDecimal') return '.';
  if (code === 'Slash' || code === 'NumpadDivide') return event.shiftKey ? '?' : '/';
  if (code === 'Comma' || code === 'NumpadComma') return event.shiftKey ? '<' : ',';
  if (code === 'Minus' || code === 'NumpadSubtract') return '-';
  if (code === 'Equal' || code === 'NumpadAdd') return event.shiftKey ? '+' : '=';
  return '';
};
const keyName = event => {
  const typed = String(event.key ?? '');
  const low = keyChar(typed);
  if (boundKeys.has(low)) return low;
  if (/^[a-z]$/i.test(typed)) return low;
  const physical = keyCode(event);
  return physical && boundKeys.has(physical) ? physical : low;
};
const keyFor = event => boundKeys.get(keyName(event));

/* Technical problem log: each entry holds the slide id, the field or hook and the error. */
if (!Array.isArray(KIT.problems)) KIT.problems = [];
let safeEls = [];
let safeL = [];
const brokenSlides = new Set();
const problemKeys = new Set();
KIT.problems.forEach(entry => {
  if (entry && typeof entry === 'object') {
    problemKeys.add(String(entry.slide) + '\u0000' + String(entry.what) + '\u0000'
      + String(entry.error));
  }
});

function setSafeDeck(slideEls, slides) {
  safeEls = slideEls || [];
  safeL = slides || [];
}

const isBroken = i => brokenSlides.has(i);
const errorText = error => {
  if (error && typeof error.message === 'string') {
    const name = error.name && error.name !== 'Error' ? error.name + ': ' : '';
    return name + error.message;
  }
  try { return String(error); } catch (_) { return 'Unknown error'; }
};

function slideLabel(i) {
  if (i < 0) return '-';
  const slide = safeL[i];
  if (slide && slide.id != null && slide.id !== '') return String(slide.id);
  const el = safeEls[i];
  return el ? el.id : '#' + (i + 1);
}

function recordProblem(i, what, error) {
  const problem = {
    slide: slideLabel(i), index: i, what: String(what || 'slide'), error: errorText(error)
  };
  const key = problem.slide + '\u0000' + problem.what + '\u0000' + problem.error;
  if (!problemKeys.has(key)) {
    problemKeys.add(key);
    KIT.problems.push(problem);
  }
  return problem;
}

const escText = value => {
  try { return esc(value); } catch (_) { return String(value ?? ''); }
};
const txText = value => {
  try { return tx(value); } catch (_) { return escText(value); }
};
const plainText = value => {
  try { return plain(value); } catch (_) { return String(value ?? ''); }
};
const numberText = (value, decimals) => {
  if (value == null || value === '') return '';
  if (typeof value === 'number') {
    try { return fmt(value, decimals); } catch (_) { return String(value); }
  }
  return String(value);
};

/* Readable text for a slide whose own drawing failed: no technical words, no error card. */
function plainSlideHTML(slide, deck) {
  const s = slide && typeof slide === 'object' ? slide : {};
  const d = deck && typeof deck === 'object' ? deck : (D || {});
  const lines = [];
  const add = html => { if (html && String(html).trim()) lines.push(String(html)); };
  const addText = value => {
    const text = value == null ? '' : String(value);
    if (text.trim()) add(txText(text));
  };
  const addBold = (head, rest) => {
    const h = head == null ? '' : String(head).trim();
    const r = rest == null ? '' : String(rest).trim();
    if (!h && !r) return;
    add((h ? '<b>' + txText(h) + '</b>' : '') + (h && r ? ' ' : '') + (r ? txText(r) : ''));
  };
  const withUnit = (value, unit) => {
    const v = value == null ? '' : String(value);
    const u = unit == null ? '' : String(unit);
    return v && u ? v + ' ' + u : (v || u);
  };
  const htmlText = html => {
    if (!html) return '';
    try {
      const doc = new DOMParser().parseFromString(String(html), 'text/html');
      return (doc.body.textContent || '').replace(/\s+/g, ' ').trim();
    } catch (_) { return ''; }
  };
  let title = '';
  const type = s.type || '';
  if (type === 'cover' || type === 'thanks') {
    const words = W;
    const main = s.title || (type === 'thanks' ? words.thanks || 'Thank you' : '') || d.title;
    title = main == null ? '' : String(main);
    addText(s.subtitle || d.subtitle);
    addText(s.left || d.event);
    addText(s.right);
    const names = Array.isArray(d.names) ? d.names : [];
    addText(names.join(', '));
    if (type === 'thanks') addText(s.text);
  } else if (type === 'section') {
    title = s.title == null ? '' : String(s.title);
    addText(s.speaker);
  } else if (type === 'statement') {
    title = String(s.text || s.title || '');
    addText(s.sub);
    if (s.text && s.title) addText(s.title);
  } else if (type === 'points') {
    title = String(s.title || s.text || '');
    (Array.isArray(s.items) ? s.items : []).forEach(item => {
      if (!item || typeof item !== 'object') return;
      addBold(item.head, item.text);
    });
  } else if (type === 'steps') {
    title = String(s.title || '');
    (Array.isArray(s.items) ? s.items : []).forEach(item => {
      if (!item || typeof item !== 'object') return;
      const when = item.when == null ? '' : String(item.when);
      const head = when && item.head ? when + ': ' + item.head : item.head || when;
      addBold(head, item.text);
    });
  } else if (type === 'number') {
    title = String(s.title || '');
    addText(withUnit(numberText(s.number), s.unit));
    addText(s.text);
  } else if (type === 'compare') {
    title = String(s.title || '');
    ['a', 'b'].forEach(key => {
      const side = s[key] && typeof s[key] === 'object' ? s[key] : {};
      const value = withUnit(numberText(side.value), side.unit);
      addBold(side.head, [value, side.text].filter(Boolean).join(' - '));
    });
    addText(s.verdict);
  } else if (type === 'chart') {
    title = String(s.title || '');
    addText(s.caption);
    addText(s.say);
    if (Array.isArray(s.series)) {
      s.series.forEach(series => {
        if (!series || typeof series !== 'object') return;
        const points = (Array.isArray(series.points) ? series.points : []).map(point => {
          if (!Array.isArray(point)) return numberText(point);
          return numberText(point[0]) + ': ' + numberText(point[1]);
        }).join(', ');
        addBold(series.name, points);
      });
    } else if (Array.isArray(s.data)) {
      s.data.forEach(row => {
        if (!row || typeof row !== 'object') return;
        const shown = row.show != null
          ? numberText(row.show)
          : withUnit(numberText(row.value, s.decimals), s.unit);
        addBold(row.label, shown);
      });
    }
  } else if (type === 'explore') {
    title = String(s.title || '');
    addText(s.caption);
    if (s.say != null && !/\{[^}]*\}/.test(String(s.say))) addText(s.say);
    const x = s.x && typeof s.x === 'object' ? s.x : {};
    addText(x.label);
    (Array.isArray(s.series) ? s.series : []).forEach(series => {
      if (series && typeof series === 'object') addText(series.name);
    });
  } else if (type === 'quiz') {
    title = String(s.question || s.title || '');
    (Array.isArray(s.options) ? s.options : []).forEach((option, i) => {
      const letter = String.fromCharCode(65 + i);
      addBold(letter + '.', option);
    });
    addText(s.why);
  } else if (type === 'vote') {
    title = String(s.title || '');
    (Array.isArray(s.options) ? s.options : []).forEach(option => {
      if (option && typeof option === 'object') addText(option.head);
      else addText(option);
    });
    addText(s.verdict);
  } else if (type === 'picture') {
    title = String(s.title || '');
    addText(s.say);
  } else if (type === 'custom') {
    title = String(s.title || '');
    addText(s.text);
    addText(htmlText(s.html));
  } else {
    title = String(s.title || s.question || s.text || '');
    addText(s.text);
    addText(s.sub);
    addText(s.say);
    addText(s.caption);
    addText(s.verdict);
    addText(s.code);
    addBold(s.who, s.role);
    if (Array.isArray(s.columns)) addText(s.columns.join(' | '));
    (Array.isArray(s.rows) ? s.rows : []).forEach(row => {
      addText(Array.isArray(row) ? row.join(' | ') : row);
    });
    (Array.isArray(s.items) ? s.items : []).forEach(item => {
      if (item && typeof item === 'object') addBold(item.head || item.when, item.text);
      else addText(item);
    });
    (Array.isArray(s.options) ? s.options : []).forEach(option => {
      addText(option && typeof option === 'object' ? option.head : option);
    });
  }
  const titleLen = plainText(title).length;
  const classNames = ['plain', titleLen > 48 ? 'pn-long' : '', lines.length > 8 ? 'pn-many' : '']
    .filter(Boolean).join(' ');
  const head = title.trim() ? `<h1 class="pn-title">${txText(title)}</h1>` : '';
  const body = lines.length
    ? '<div class="pn-body">' + lines.map(line => `<p class="pn-line">${line}</p>`).join('') + '</div>'
    : '';
  return `<div class="${classNames}" dir="auto">${head}${body}</div>`;
}

function showPlain(i) {
  const el = safeEls[i];
  if (!el) return;
  [...el.classList].forEach(name => {
    if (name === 'slide' || name === 'broken' || name === 'on') return;
    if (name.startsWith('t-') || ['drawn', 'rev', 'ex', 'still'].includes(name)) {
      el.classList.remove(name);
    }
  });
  el.classList.add('broken');
  el.dataset.broken = '1';
  try {
    el.innerHTML = plainSlideHTML(safeL[i], D);
  } catch (_) {
    try { el.textContent = ''; } catch (__) {}
  }
  try {
    const slide = safeL[i] || {};
    const label = slide.title || slide.question || slide.text || (D && D.title) || '';
    el.setAttribute('aria-label', plainText(label));
    el.removeAttribute('aria-labelledby');
  } catch (_) {}
}

function markBroken(i, what, error) {
  recordProblem(i, what, error);
  if (i >= 0) {
    brokenSlides.add(i);
    showPlain(i);
  }
}

/* run code that belongs to slide i; an error in one slide must not stop the talk */
const safely = (i, what, fn) => {
  try {
    const result = fn();
    if (result && typeof result.then === 'function') {
      return result.then(
        value => value,
        error => { markBroken(i, what, error); return undefined; }
      );
    }
    return result;
  } catch (error) {
    markBroken(i, what, error);
    return undefined;
  }
};
