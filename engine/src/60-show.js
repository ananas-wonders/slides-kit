/* Move through the talk: show a slide, animate its parts, finish, next, back and progress.
   Offers show(), next(), prev(), finish(), nextSays(), setShort(), backupSlides() and KIT.state(). */
let current = -1, token = 0, step = 0, maxStep = 0, playing = false, returnTo = 0;
let lastChange = '';
const visited = [];
let shortOn = shortFromAddress();
const pace = () => L[current].pace ?? ST.pace ?? 900;
const effects = () => current >= 0 && els[current] ? $$('.fx', els[current]) : [];
/* a drawing made after the slide opened brings its own steps: show them as far as the slide has come */
const refreshEffects = el => {
  if (current < 0 || els[current] !== el) return;
  maxStep = Math.max(0, ...effects().map(node => +(node.dataset.s || 0)));
  if (!playing) step = maxStep;
  revealUpTo(step);
};
const revealUpTo = n => {
  const fresh = [];
  effects().forEach(el => {
    const on = !!el._early || +(el.dataset.s || 0) <= n;
    if (on && !el.classList.contains('in')) fresh.push(el);
    el.classList.toggle('in', on);
  });
  moveIn(fresh);
  fresh.forEach(el => [el, ...$$('[data-morph], img.photo', el)].forEach(node => node._free && node._free()));
};

function shortFromAddress() {
  try {
    const params = new URLSearchParams(location.search);
    if (!params.has('short')) return false;
    return !/^(0|false|no|off)$/i.test(params.get('short') || '');
  } catch (_) {
    return /[?&]short(?:&|#|$)/.test(location.search + location.hash);
  }
}

function writeShortAddress(on) {
  try {
    const url = new URL(location.href);
    const rest = [...url.searchParams.entries()].filter(([key]) => key !== 'short');
    const query = rest.map(([key, value]) =>
      encodeURIComponent(key) + (value === '' ? '' : '=' + encodeURIComponent(value))).join('&');
    url.search = on ? (query ? '?' + query + '&short' : '?short') : (query ? '?' + query : '');
    history.replaceState(null, '', url.href);
  } catch (_) {}
}

const hideInShort = i => shortOn && !!(L[i] && L[i].optional);

function slideNumber(i = current) {
  if (i < 0 || i >= MAIN || !L[i]) return null;
  const slide = L[i];
  if (slide.auto || hideInShort(i)) return null;
  if (!shortOn) return slide.n || null;
  let n = 0;
  for (let k = 0; k <= i; k++) {
    if (k < MAIN && L[k] && !L[k].auto && !hideInShort(k)) n++;
  }
  return n;
}

function slideTotal() {
  let n = 0;
  for (let i = 0; i < MAIN; i++) {
    if (L[i] && !L[i].auto && !hideInShort(i)) n++;
  }
  return n;
}

function nextSlideIndex(from = current) {
  if (from < 0) return -1;
  const end = from < MAIN ? MAIN : L.length;
  for (let i = from + 1; i < end; i++) if (!hideInShort(i)) return i;
  return -1;
}

function returnIndex() {
  if (returnTo >= 0 && returnTo < MAIN && els[returnTo]) return returnTo;
  return 0;
}

function prevSlideIndex(from = current) {
  if (from < 0) return -1;
  if (from >= MAIN) {
    for (let i = from - 1; i >= MAIN; i--) if (!hideInShort(i)) return i;
    return returnIndex();
  }
  for (let i = from - 1; i >= 0; i--) if (!hideInShort(i)) return i;
  return -1;
}

function lastMainSlide() {
  for (let i = MAIN - 1; i >= 0; i--) if (!hideInShort(i)) return i;
  return -1;
}

function slideAtId(id) {
  let i = els.findIndex(el => el.id === id);
  if (i < 0) i = L.findIndex(slide => slide && slide.id != null && String(slide.id) === id);
  return i;
}

function slideFromHash(raw = location.hash) {
  let text = String(raw || '').replace(/^#/, '');
  if (!text) return null;
  let fromText = '';
  const cut = text.indexOf('?from=');
  if (cut >= 0) {
    fromText = text.slice(cut + 6);
    text = text.slice(0, cut);
  }
  const decode = value => { try { return decodeURIComponent(value); } catch (_) { return value; } };
  const i = slideAtId(decode(text));
  if (i < 0) return null;
  const out = {i};
  if (fromText) {
    const from = slideAtId(decode(fromText));
    if (from >= 0 && from < MAIN) out.from = from;
  }
  return out;
}

function slideHash(i) {
  let hash = '#' + encodeURIComponent(els[i].id);
  if (i >= MAIN && returnTo >= 0 && returnTo < MAIN && els[returnTo]) {
    hash += '?from=' + encodeURIComponent(els[returnTo].id);
  }
  return hash;
}

function writeHash(i, mode) {
  if (mode === 'none') return;
  const url = slideHash(i);
  try {
    if (mode === 'replace' || location.hash === url) history.replaceState(null, '', url);
    else history.pushState(null, '', url);
  } catch (_) {}
}

function nextLeaves() {
  if (current < 0 || playing) return false;
  const broken = isBroken(current);
  const part = parts[current] || {};
  if (!broken && part.gate && !els[current].classList.contains('rev')) return false;
  if (!broken && partSays(part, current)) return false;
  return nextSlideIndex(current) >= 0;
}

function changeKey() {
  if (current < 0 || !els[current]) return 'none';
  const slide = L[current], section = D.sections[slide.k];
  return [current, playing, step, shortOn ? 1 : 0, slideTotal(), slideNumber(current),
    els[current].classList.contains('rev') ? 1 : 0,
    effects().filter(node => node.classList.contains('in')).length,
    section && section.title ? section.title : '',
    section && section.speaker ? section.speaker : '',
    nextSays()].join('|');
}

const changed = (force = false) => {
  const key = changeKey();
  if (!force && key === lastChange) return;
  lastChange = key;
  tell();
  emit('change');
};

function settle() {
  if (current < 0 || !els[current]) return;
  playing = false;
  step = maxStep;
  revealUpTo(maxStep);
  const part = parts[current] || {};
  if (part.ready && !els[current].classList.contains('rev') && !part._r) {
    part._r = 1;
    safely(current, 'ready', () => part.ready());
  }
  changed();
}

function run() {
  playing = true;
  step = 0;
  const part = parts[current] || {};
  const go = () => {
    if (current < 0) return;
    revealUpTo(step);
    if (step < maxStep) later(pace(), () => { step++; go(); });
    else if (part.intro) {
      let ran = false;
      safely(current, 'intro', () => { part.intro(settle); ran = true; });
      const broken = isBroken(current);
      if (!ran || broken) settle();
    } else later(calm ? 0 : Math.max(600, moveLeft()), settle);
  };
  go();
}

function finish() {
  if (current < 0) return;
  clearMoves();
  stop();
  token++;
  els[current].classList.remove('still');
  playing = false;
  revealUpTo(maxStep);
  clearMoves();
  step = maxStep;
  const part = parts[current] || {};
  if (part.end) safely(current, 'end', () => part.end());
  settle();
}

function showFullSame() {
  stop();
  clearMoves();
  token++;
  const el = els[current];
  el.classList.add('still');
  playing = false;
  revealUpTo(maxStep);
  step = maxStep;
  const part = parts[current] || {};
  if (part.end) safely(current, 'end', () => part.end());
  if (!el.classList.contains('rev')) {
    if (part.gate && part.next) safely(current, 'next', () => part.next());
    else if (part.full) safely(current, 'full', () => part.full());
  }
  void el.offsetWidth;
  requestAnimationFrame(() => el.classList.remove('still'));
  progress();
  changed();
}

function show(i, o = {}) {
  if (i < 0 || i >= L.length) return;
  const first = current < 0;
  if (first && i === 0 && !o.exact) {
    const start = slideFromHash();
    if (start && start.i !== 0) {
      i = start.i;
      if (start.from != null) returnTo = start.from;
      o = {...o, replace: true};
    }
  }
  if (current >= 0 && i === current && o.full) {
    showFullSame();
    return;
  }
  const restore = !!(o.revisit && visited[i]);
  visited[i] = true;
  const was = current, old = els[was];
  stop();
  clearMoves();
  const lively = was >= 0 && was !== i && !o.full && o.turn !== false && !calm;
  const along = lively && !restore ? takeAlong(gather(old), els[i]) : null;
  if (current >= 0) {
    emit('leave', current);
    const leaving = parts[current] || {};
    if (leaving.leave) safely(current, 'leave', () => leaving.leave());
    els[current].classList.remove('on');
  }
  if (o.from != null) returnTo = o.from;
  else if (i >= MAIN && was >= 0 && was < MAIN) returnTo = was;
  current = i;
  playing = true;
  token++;
  const my = token, el = els[current], part = parts[current] || {};
  el.classList.add('still');
  maxStep = Math.max(0, ...effects().map(node => +(node.dataset.s || 0)));
  revealUpTo(-1);
  part._r = 0;
  if (part.reset && !restore) safely(current, 'reset', () => part.reset());
  void el.offsetWidth;
  el.classList.add('on');
  timeline.classList.toggle('back', i < was);
  if (lively) safely(current, 'movement', () => {
    let shares = false;
    if (along && (along.shared.size || along.rows.size)) {
      revealUpTo(maxStep);
      shares = travel(along, el);
      revealUpTo(-1);
    }
    turnPage(old, i < was, shares);
  });
  if (ST.enter) safely(current, 'enter', () => ST.enter(el, L[current], stage));
  stage.dataset.type = L[current].type;
  progress();
  if (o.full) {
    revealUpTo(maxStep);
    if (part.end) safely(current, 'end', () => part.end());
    if (part.full) safely(current, 'full', () => part.full());
    playing = false;
    step = maxStep;
    void el.offsetWidth;
    requestAnimationFrame(() => el.classList.remove('still'));
    changed();
  } else if (restore) {
    if (part.revisit) safely(current, 'revisit', () => part.revisit());
    settle();
    void el.offsetWidth;
    requestAnimationFrame(() => el.classList.remove('still'));
  } else {
    requestAnimationFrame(() => requestAnimationFrame(() => {
      if (token !== my) return;
      el.classList.remove('still');
      run();
      changed();
    }));
  }
  writeHash(current, o.history === 'none' ? 'none'
    : (first || o.replace || o.history === 'replace' ? 'replace' : 'push'));
  emit('show', current);
}

function progress() {
  if (current < 0 || !L[current]) return;
  const slide = L[current], sections = D.sections.length, main = current < MAIN;
  const last = lastMainSlide();
  timeline.style.display = main ? '' : 'none';
  let p = 0;
  if (main) {
    if (current === last) p = 1;
    else {
      const active = [];
      for (let i = 0; i < MAIN; i++) {
        if (L[i] && L[i].k === slide.k && !hideInShort(i)) active.push(i);
      }
      const at = Math.max(0, active.indexOf(current));
      p = (slide.k + (at + .5) / Math.max(1, active.length)) / sections;
    }
  }
  timeline.style.setProperty('--p', p);
  $$('ol>li', timeline).forEach((el, k) => {
    el.className = k < slide.k ? 'done' : k === slide.k ? 'now' : '';
    const slides = [];
    for (let i = 0; i < MAIN; i++) {
      if (L[i] && L[i].k === k && !L[i].auto) slides.push(i);
    }
    $$('.dots i', el).forEach((dot, m) => {
      const idx = slides[m];
      const hidden = idx != null && hideInShort(idx);
      dot.hidden = hidden;
      dot.style.display = hidden ? 'none' : '';
      dot.className = hidden ? ''
        : k < slide.k || (k === slide.k && idx < current && !hideInShort(idx)) ? 'done'
          : k === slide.k && idx === current && !slide.auto ? 'now' : '';
    });
  });
  const cnt = $('.cnt', timeline);
  if (!cnt) return;
  const n = slideNumber(current), total = slideTotal();
  cnt.setAttribute('dir', 'ltr');
  cnt.textContent = n ? localDigits(n + ' / ' + total) : '';
}

function next() {
  if (current < 0) return;
  if (playing) return finish();
  const part = parts[current] || {};
  if (part.next) {
    const used = safely(current, 'next', () => part.next());
    if (used) { changed(true); return; }
  }
  const j = nextSlideIndex(current);
  if (j >= 0) show(j);
}

/* Back and jumps: an answered quiz or vote comes back as it was left, an open one as the question. */
function revisit(i) {
  if (i < 0 || i >= L.length) return;
  if (i === current) return;
  show(i, {revisit: true});
}

function prev() {
  if (current < 0) return;
  const j = prevSlideIndex(current);
  if (j < 0) return;
  if (visited[j] || (parts[j] && parts[j].gate)) revisit(j);
  else show(j, {full: true});
}

function backupSlides() {
  if (current < 0) return;
  if (current < MAIN) {
    let first = MAIN;
    while (first < L.length && hideInShort(first)) first++;
    if (first >= L.length) return;
    returnTo = current;
    show(first);
  } else {
    revisit(returnIndex());
  }
}

function setShort(on) {
  on = !!on;
  if (on === shortOn) return;
  shortOn = on;
  writeShortAddress(on);
  if (current < 0) return;
  if (on && L[current] && L[current].optional) {
    let target = nextSlideIndex(current);
    if (target < 0 || target >= MAIN) target = prevSlideIndex(current);
    if (target < 0 || hideInShort(target)) {
      target = -1;
      for (let i = 0; i < MAIN; i++) if (!hideInShort(i)) { target = i; break; }
    }
    if (target >= 0) { revisit(target); return; }
  }
  progress();
  changed(true);
}

const SHOW_WORDS = {showStartBreak: 'start the break timer'};
const showWord = key => {
  const value = W[key];
  if (value != null && value !== '') return String(value);
  return SHOW_WORDS[key] != null ? SHOW_WORDS[key] : String(key);
};
function partSays(part, index) {
  if (!part || typeof part.says !== 'function') return '';
  const value = safely(index, 'says', () => part.says());
  if (value == null || value === '') return '';
  const text = String(value);
  const table = W[text];
  return table != null && table !== '' ? String(table) : showWord(text);
}

const nextSays = () => {
  if (current < 0 || !L[current]) return '';
  if (playing) return String(W.showFinishAnim);
  const broken = isBroken(current);
  const part = parts[current] || {};
  if (!broken) {
    const said = partSays(part, current);
    if (said) return said;
    if (part.gate && !els[current].classList.contains('rev')) {
      return String(L[current].type === 'quiz' ? W.showRevealAnswer : W.showRevealResult);
    }
  }
  const j = nextSlideIndex(current);
  if (j < 0) return String(current < MAIN ? W.showEndTalk : W.showEndBackup);
  const nextSlide = L[j];
  return (nextSlide.auto ? String(W.showSectionNext) : '')
    + plain(nextSlide.title || nextSlide.question || nextSlide.text || '');
};

function showState() {
  if (current < 0 || !L[current] || !els[current]) {
    return {i: current, type: null, id: null, playing: false, rev: false,
      shown: 0, all: 0, says: '', section: '', speaker: '', n: null,
      total: slideTotal(), leaves: false, short: shortOn};
  }
  const slide = L[current], el = els[current], section = D.sections[slide.k];
  return {
    i: current, type: slide.type, id: el.id, playing,
    rev: el.classList.contains('rev'),
    shown: effects().filter(node => node.classList.contains('in')).length,
    all: effects().length,
    says: safely(current, 'state', () => nextSays()) || '',
    section: section && section.title ? section.title : '',
    speaker: section && section.speaker ? section.speaker : '',
    n: slideNumber(current),
    total: slideTotal(),
    leaves: nextLeaves(),
    short: shortOn
  };
}

function syncLocation() {
  if (current < 0) return;
  const target = slideFromHash();
  if (!target) return;
  if (target.i === current) {
    if (current >= MAIN && target.from != null) returnTo = target.from;
    return;
  }
  show(target.i, {history: 'none', from: target.from});
}

addEventListener('popstate', syncLocation);
addEventListener('hashchange', syncLocation);

const relayout = () => safely(-1, 'layout', () => layout());
addEventListener('resize', relayout);
document.addEventListener('fullscreenchange', relayout);
if (document.fonts && document.fonts.addEventListener) {
  document.fonts.addEventListener('loadingdone', relayout);
}

Object.assign(KIT, {setShort, backupSlides, revisit});
