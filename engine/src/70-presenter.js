/* Presenter window: notes, time left, next press, next slide, handover and lists.
   Offers presenter() and tell(). Talks to the deck by postMessage from file://. */
const PR_CH = 'kit-pres';
const PR_NAME = 'slides-kit-presenter';
const PR_WORDS = {
  showStartBreak: 'start the break timer',
  presenterShort: 'Short version',
  presenterFull: 'Full version',
  presenterShortSaves: '{n} slides left out, {time} saved',
  presenterKeyElsewhere: 'This key works in the deck window.',
  presenterJump: 'Jump to a slide'
};
function prWords() {
  const words = Object.assign({}, W);
  Object.keys(PR_WORDS).forEach(key => {
    if (words[key] == null || words[key] === '') words[key] = PR_WORDS[key];
  });
  return words;
}
const PR_CODE_KEYS = {
  Space: ' ', Enter: 'Enter', PageDown: 'PageDown', PageUp: 'PageUp',
  Backspace: 'Backspace', ArrowLeft: 'ArrowLeft', ArrowRight: 'ArrowRight',
  ArrowUp: 'ArrowUp', ArrowDown: 'ArrowDown', Home: 'Home', End: 'End',
  Escape: 'Escape', Period: '.', NumpadDecimal: '.', NumpadAdd: '+',
  Minus: '-', NumpadSubtract: '-', Slash: '/'
};
for (let i = 0; i < 26; i++) {
  const letter = String.fromCharCode(65 + i);
  PR_CODE_KEYS['Key' + letter] = letter.toLowerCase();
}
for (let i = 0; i < 10; i++) {
  PR_CODE_KEYS['Digit' + i] = String(i);
  PR_CODE_KEYS['Numpad' + i] = String(i);
}
function prDigitKey(key) {
  const text = String(key == null ? '' : key);
  if (/^[0-9]$/.test(text)) return text;
  const cp = text.charCodeAt(0);
  if (cp >= 0x0660 && cp <= 0x0669) return String(cp - 0x0660);
  if (cp >= 0x06f0 && cp <= 0x06f9) return String(cp - 0x06f0);
  return '';
}
function prCanonKey(key, code, shift) {
  const raw = String(key == null ? '' : key);
  const lower = raw.toLowerCase();
  if ([' ', 'Enter', 'PageDown', 'PageUp', 'Backspace', 'ArrowLeft', 'ArrowRight',
    'ArrowUp', 'ArrowDown', 'Home', 'End', 'Escape'].includes(raw)) return raw;
  if (['.', '+', '-', '='].includes(raw)) return raw;
  if (raw === '?' || raw === '؟') return '?';
  if (/^[a-zA-Z]$/.test(raw)) return lower;
  const digit = prDigitKey(raw);
  if (digit) return digit;
  const codeText = String(code || '');
  if (codeText === 'Slash' || codeText === 'NumpadDivide') return shift ? '?' : '/';
  const mapped = PR_CODE_KEYS[codeText];
  if (mapped === '=' || codeText === 'Equal') return shift ? '+' : '=';
  if (mapped) return mapped;
  return lower;
}
function prTpl(text, vars) {
  return String(text == null ? '' : text).replace(/\{(\w+)\}/g, (m, key) =>
    vars && vars[key] != null ? String(vars[key]) : m);
}
function prRich(text) {
  const value = fill(text || '').replace(/\r\n?/g, '\n').trim();
  if (!value) return '';
  return value.split(/\n{2,}/).map(block =>
    '<p>' + esc(block)
      .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
      .replace(/\n/g, '<br>') + '</p>'
  ).join('');
}
function prSlideTitle(slide) {
  if (!slide) return '';
  const item = slide.items && slide.items[0];
  const raw = slide.title || slide.question || slide.text ||
    (item && (item.head || item.text)) || '';
  return plain(raw) || '';
}
function prClockText(sec) {
  const s = Math.max(0, Math.floor(Number(sec) || 0));
  return localDigits(Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'));
}
function prLeftText(sec) {
  const s = Math.max(0, Math.ceil(Number(sec) || 0));
  return localDigits(Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0'));
}
function prBehindWords(sec) {
  const words = prWords();
  if (sec < 60) {
    const n = Math.max(1, Math.round(sec));
    return n === 1 ? words.presenterBehindOneSec
      : localDigits(prTpl(words.presenterBehindSec, {n}));
  }
  const n = Math.max(1, Math.round(sec / 60));
  return n === 1 ? words.presenterBehindOneMin
    : localDigits(prTpl(words.presenterBehindMin, {n}));
}

/* Time plan: deck.minutes, or deck.short_minutes in the short version. A section
   can set section.minutes; the rest is shared by the number of slides. */
function prState() {
  try {
    if (KIT && typeof KIT.state === 'function') {
      const state = KIT.state();
      return state && typeof state === 'object' ? state : null;
    }
  } catch (_) {}
  return null;
}
function prShortActive() {
  const state = prState();
  return !!(state && state.short === true);
}

function prPlanData(short) {
  const raw = D && D.plan;
  if (!raw || typeof raw !== 'object') return null;
  const pick = short ? raw.short : raw.full;
  if (!pick || typeof pick !== 'object') return null;
  const total = Number(pick.total);
  return {
    slides: pick.slides && typeof pick.slides === 'object' ? pick.slides : null,
    sections: pick.sections && typeof pick.sections === 'object' ? pick.sections : null,
    total: Number.isFinite(total) ? total : null
  };
}
function prPlanSec() {
  const data = prPlanData(prShortActive());
  return data && data.total != null ? data.total : null;
}
function prSectionBudget(data, k) {
  if (!data || !data.sections) return null;
  const value = Number(data.sections[k]);
  return Number.isFinite(value) ? value : null;
}
function prShortInfo() {
  const optional = [];
  L.forEach((slide, i) => {
    if (i < MAIN && !slide.auto && slide.optional) optional.push({slide, i});
  });
  const count = optional.length;
  const full = prPlanData(false), shortPlan = prPlanData(true);
  let saved = null;
  if (full && shortPlan && full.total != null && shortPlan.total != null
      && full.total > shortPlan.total) {
    saved = full.total - shortPlan.total;
  }
  if (saved == null && count) {
    const map = full && full.slides;
    if (map) {
      let sum = 0, all = true;
      optional.forEach(item => {
        const el = els[item.i];
        const value = el && map[el.id] != null ? Number(map[el.id]) : NaN;
        if (Number.isFinite(value) && value > 0) sum += value;
        else all = false;
      });
      if (all && sum > 0) saved = sum;
    }
  }
  if (saved == null) saved = 0;
  return {
    on: prShortActive(), show: count > 0, count, saved,
    savedText: prClockText(Math.round(saved))
  };
}

/* Clock: starts on the first move away from the cover, keeps section time per section. */
let prInPractice = false;
const prClock = {
  started: false, paused: false, elapsed: 0, last: Date.now(), span: {}
};
let prAdoptedClock = false;
function prReadClock() {
  const now = Date.now();
  if (prClock.started && !prClock.paused && !prInPractice) {
    const dt = Math.max(0, (now - prClock.last) / 1000);
    prClock.elapsed += dt;
    const slide = current >= 0 ? L[current] : null;
    if (slide && slide.k >= 0) {
      prClock.span[slide.k] = (prClock.span[slide.k] || 0) + dt;
    }
  }
  prClock.last = now;
}
function prClockSnapshot() {
  return {
    started: prClock.started, paused: prClock.paused || prInPractice,
    elapsed: prClock.elapsed, span: Object.assign({}, prClock.span)
  };
}
function prAdoptClock(snapshot) {
  if (!snapshot || !snapshot.started) return;
  prClock.started = true;
  prClock.paused = !!snapshot.paused;
  prClock.elapsed = Math.max(0, Number(snapshot.elapsed) || 0);
  prClock.span = {};
  if (snapshot.span && typeof snapshot.span === 'object') {
    Object.keys(snapshot.span).forEach(key => {
      prClock.span[key] = Number(snapshot.span[key]) || 0;
    });
  }
  prClock.last = Date.now();
  prAdoptedClock = true;
}
function prStartClock() {
  if (prClock.started || prInPractice) return;
  prClock.started = true;
  prClock.last = Date.now();
}
function prResetClock() {
  prClock.started = false;
  prClock.paused = false;
  prClock.elapsed = 0;
  prClock.span = {};
  prClock.last = Date.now();
}
function prResetTalk() {
  prResetClock();
  if (current >= 0 && typeof show === 'function') {
    show(0, {full: true, history: 'replace'});
  }
  tell();
}
function prClockMeta() {
  const data = prPlanData(prShortActive());
  const plan = data && data.total != null ? data.total : null;
  const slide = current >= 0 ? L[current] : null;
  const sectionOn = !!(slide && slide.k >= 0);
  return {
    planSec: plan,
    sectionOn,
    sectionKey: sectionOn ? slide.k : -1,
    sectionBudgetSec: sectionOn ? prSectionBudget(data, slide.k) : null
  };
}
function prClockView() {
  prReadClock();
  const words = prWords();
  const rawPlan = prPlanSec();
  const plan = rawPlan != null ? Math.round(rawPlan) : null;
  const elapsed = prClock.elapsed;
  const hasPlan = plan != null;
  const view = {
    hasPlan, started: prClock.started, paused: prClock.paused || prInPractice,
    elapsedText: prClockText(elapsed),
    timeLabel: hasPlan ? words.presenterTimeLeft : words.presenterElapsed,
    timeLeftText: hasPlan ? prLeftText(Math.max(0, plan - elapsed)) : prClockText(elapsed),
    paceText: '', paceLate: false, clockVisible: hasPlan,
    pauseLabel: prClock.paused ? words.presenterResume : words.presenterPause,
    sectionOn: false, sectionHasTime: false, sectionTitle: '', sectionWho: '',
    sectionLeftText: '', sectionLeftLate: false, sectionLeftWords: false,
    sectionPaceText: ''
  };
  if (hasPlan) {
    const behind = elapsed - plan;
    if (behind > 0) {
      view.paceText = prBehindWords(behind);
      view.paceLate = true;
    } else {
      view.paceText = prTpl(words.presenterPlan, {time: prClockText(plan)});
    }
  }
  const slide = current >= 0 ? L[current] : null;
  if (slide && slide.k >= 0) {
    const sec = D.sections[slide.k];
    view.sectionOn = true;
    view.sectionTitle = plain((sec && sec.title) || '');
    view.sectionWho = plain((sec && sec.speaker) || '');
    if (hasPlan) {
      const budget = Math.round(prSectionBudget(prPlanData(prShortActive()), slide.k) || 0);
      const spent = prClock.span[slide.k] || 0;
      const remaining = budget - spent;
      view.sectionHasTime = true;
      if (remaining >= 0) {
        view.sectionLeftText = prLeftText(remaining);
        view.sectionPaceText = words.presenterLeft;
      } else {
        view.sectionLeftText = prBehindWords(-remaining);
        view.sectionLeftLate = true;
        view.sectionLeftWords = true;
        view.sectionPaceText = prTpl(words.presenterPlan, {time: prClockText(budget)});
      }
    }
  }
  return view;
}

/* Handover: the outgoing line on the last slide of a section and the title slide after it. */
function prHandoverFor(i) {
  const slide = L[i];
  if (!slide || slide.k < 0) return null;
  const sections = D.sections || [];
  if (slide.auto) {
    if (slide.k <= 0) return null;
    const prev = sections[slide.k - 1], currentSec = sections[slide.k];
    const line = handoverOf(prev);
    const who = (currentSec && currentSec.speaker) || '';
    return line || who ? {line, who} : null;
  }
  const inSection = L.filter((item, j) => j < MAIN && !item.auto && item.k === slide.k);
  if (!inSection.length || inSection[inSection.length - 1] !== slide) return null;
  const currentSec = sections[slide.k], nextSec = sections[slide.k + 1];
  if (!nextSec) return null;
  const line = handoverOf(currentSec);
  const who = nextSec.speaker || nextSec.title || '';
  return line || who ? {line, who} : null;
}

/* Lists: backup slides, optional slides, prepared questions, problems. */
function prProblemList() {
  let raw = null;
  try { raw = KIT.problems; } catch (_) {}
  if (!raw) return [];
  let items;
  if (Array.isArray(raw)) {
    items = raw;
  } else if (typeof raw === 'object') {
    items = Object.keys(raw).map(key => {
      const value = raw[key];
      return value && typeof value === 'object' && value.slide == null
        ? Object.assign({slide: key}, value) : value;
    });
  } else {
    items = [raw];
  }
  return items.map(item => {
    if (item == null) return null;
    if (typeof item === 'string' || typeof item === 'number') return {text: plain(item)};
    const parts = [];
    const where = item.slide != null ? item.slide : (item.id != null ? item.id : item.where);
    if (where != null && where !== '') parts.push(String(where));
    const detail = [];
    if (item.what != null && item.what !== '') detail.push(String(item.what));
    const problem = item.problem != null ? item.problem
      : (item.message != null ? item.message
        : (item.error != null ? item.error : (item.text != null ? item.text : null)));
    if (problem != null) detail.push(problem instanceof Error ? problem.message : String(problem));
    if (detail.length) parts.push(detail.join(': '));
    if (!parts.length) {
      try { parts.push(JSON.stringify(item)); } catch (_) { parts.push(String(item)); }
    }
    return {text: plain(parts.join(': '))};
  }).filter(Boolean);
}
function prProblemsSig() {
  try { return JSON.stringify(prProblemList()); } catch (_) { return '[]'; }
}
function prLists() {
  const qa = (Array.isArray(D.qa) ? D.qa : []).filter(item => item && item.q).map(item => ({
    q: plain(item.q),
    aHtml: prRich(item.a || '')
  }));
  const optional = [], backups = [];
  L.forEach((slide, i) => {
    const fallback = localDigits(i + 1);
    if (i >= MAIN) backups.push({i, title: prSlideTitle(slide) || fallback});
    else if (slide.optional) optional.push({i, title: prSlideTitle(slide) || fallback});
  });
  return {qa, backups, optional, problems: prProblemList()};
}

/* Next slide picture: a sanitized clone in its finished state, no scripts, no sound. */
let prPreviewIdx = -2, prPreviewHtml = '', prPreviewGen = 0;
function prNextIndex() {
  if (current < 0) return -1;
  return nextSlideIndex(current);
}

function prSnapNode(node) {
  if (!node) return null;
  if (node.nodeType === 3) return document.createTextNode(node.textContent);
  if (node.nodeType !== 1) return null;
  const tag = node.tagName.toUpperCase();
  if (/^(SCRIPT|IFRAME|OBJECT|EMBED|AUDIO|VIDEO|SOURCE|TRACK|LINK|META|BASE)$/.test(tag)) {
    return null;
  }
  if (tag === 'CANVAS') {
    const img = document.createElement('img');
    img.className = node.className;
    try { img.src = node.toDataURL(); } catch (_) {}
    if (node.width) img.width = node.width;
    if (node.height) img.height = node.height;
    return img;
  }
  const el = node.namespaceURI && node.namespaceURI !== 'http://www.w3.org/1999/xhtml'
    ? document.createElementNS(node.namespaceURI, node.tagName)
    : document.createElement(tag.toLowerCase());
  Array.from(node.attributes || []).forEach(attr => {
    if (/^on/i.test(attr.name) || attr.name.toLowerCase() === 'autoplay') return;
    el.setAttribute(attr.name, attr.value);
  });
  Array.from(node.childNodes || []).forEach(child => {
    const copy = prSnapNode(child);
    if (copy) el.appendChild(copy);
  });
  return el;
}
function prCloneSlide(i) {
  const source = els[i];
  if (!source) return '';
  const copy = prSnapNode(source);
  if (!copy || !copy.classList) return '';
  copy.classList.remove('rev', 'ex', 'still');
  copy.classList.add('on');
  copy.setAttribute('aria-hidden', 'true');
  $$('.fx', copy).forEach(node => node.classList.add('in'));
  return copy.outerHTML;
}
function prPreviewCheck() {
  const idx = prNextIndex();
  if (idx === prPreviewIdx) return;
  prPreviewIdx = idx;
  prPreviewHtml = idx >= 0 ? prCloneSlide(idx) : '';
  prPreviewGen++;
}
function prDeckCss() {
  if (prDeckCssCache != null) return prDeckCssCache;
  const css = $$('style').map(node => node.textContent || '').join('\n')
    .replace(/@font-face\s*\{[^}]*\}/g, '');
  prDeckCssCache = css;
  return css;
}
function prDeckFonts() {
  if (prDeckFontsCache != null) return prDeckFontsCache;
  const raw = $$('style').map(node => node.textContent || '').join('\n');
  const fonts = [];
  raw.replace(/@font-face\s*\{[^{}]*\}/g, block => { fonts.push(block); return ''; });
  prDeckFontsCache = fonts.join('\n');
  return prDeckFontsCache;
}
let prDeckCssCache = null, prDeckFontsCache = null;

/* Main side state and messages. */
let prWin = null, prPeer = null, prNotesSize = 0;
let prOpenedAt = 0, prLastHelloAt = 0, prByeAt = 0, prRecoverTimer = 0, prTellTimer = 0;
let prGen = 0, prProblemsSigLast = '[]';
const prSession = Math.random().toString(36).slice(2, 10);
function prJumpSlides() {
  const words = prWords();
  return L.map((slide, i) => {
    const num = slideNumber(i);
    let title = prSlideTitle(slide);
    if (!title) {
      if (i >= MAIN) title = words.presenterBackupTitle || '';
      else if (slide.auto) title = words.presenterSectionTitle || '';
      else title = plain(D.title || '') || String(i + 1);
    }
    return {i, n: num, title: title || String(i + 1),
      optional: !!slide.optional, backup: i >= MAIN, auto: !!slide.auto};
  });
}
function prBuildState() {
  if (current < 0 || !L[current]) return null;
  const slide = L[current], words = prWords();
  let whereText;
  if (slide.k < 0) {
    whereText = prTpl(words.presenterBackupOf, {
      n: localDigits(current - MAIN + 1),
      total: localDigits(Math.max(1, L.length - MAIN))
    });
  } else if (slide.auto) {
    whereText = words.presenterSectionTitle + (slide.title ? ': ' + plain(slide.title) : '');
  } else {
    const state = prState();
    const n = state && state.n != null ? state.n : (slide.n || current + 1);
    const total = state && state.total != null ? state.total : count;
    whereText = localDigits(prTpl(words.presenterSlideOf, {n, total}));
  }
  const handover = prHandoverFor(current);
  const nextIdx = prNextIndex();
  return {
    whereText,
    titleText: prSlideTitle(slide) || plain(D.title || ''),
    i: current,
    type: slide.type,
    notesHtml: prRich(slide.notes) ||
      '<p class="muted">' + esc(words.presenterNoNotes) + '</p>',
    notesSize: prNotesSize,
    nextSaysText: nextSays(),
    nextHas: nextIdx >= 0,
    nextEndText: words.presenterEndTalk,
    handover: handover ? {
      lineHtml: prRich(handover.line),
      whoText: handover.who
        ? prTpl(words.presenterNextSpeaker, {who: plain(handover.who)}) : ''
    } : null,
    lists: prLists(),
    slides: prJumpSlides(),
    shortInfo: prShortInfo(),
    view: prClockView(),
    clock: prClockSnapshot(),
    meta: prClockMeta()
  };
}
function prPost(win, msg) {
  if (!win) return false;
  try { win.postMessage(msg, '*'); return true; } catch (_) { return false; }
}
function prSendStateTo(win) {
  if (!win || current < 0) return;
  const state = prBuildState();
  if (!state) return;
  const msg = {kit: PR_CH, kind: 'state', session: prSession, gen: prGen, state};
  const needPreview = !prPeer || prPeer.session !== prSession ||
    prPeer.previewGen !== prPreviewGen;
  if (needPreview) msg.preview = {gen: prPreviewGen, html: prPreviewHtml};
  if (prPost(win, msg) && prPeer) {
    prPeer.session = prSession;
    prPeer.gen = prGen;
    if (needPreview) prPeer.previewGen = prPreviewGen;
  }
}
function prSendTickTo(win) {
  if (!win || current < 0) return;
  const view = prClockView();
  prPost(win, {
    kit: PR_CH, kind: 'tick', view, clock: prClockSnapshot(), meta: prClockMeta()
  });
}
function tell() {
  if (current < 0 || prTellTimer) return;
  prTellTimer = setTimeout(() => {
    prTellTimer = 0;
    if (current < 0) return;
    prGen++;
    prPreviewCheck();
    if (prWin && !prWin.closed) prSendStateTo(prWin);
  }, 0);
}
function prAdoptMessageClock(clock) {
  if (prAdoptedClock || !clock || !clock.started || !(clock.elapsed > 0.5)) return;
  prAdoptClock(clock);
}
function prScheduleRecover() {
  clearTimeout(prRecoverTimer);
  prRecoverTimer = setTimeout(() => {
    prRecoverTimer = 0;
    if (!prWin || prWin.closed) return;
    if (prLastHelloAt > prByeAt) return;
    const win = prOpenBlob();
    if (win) prWin = win;
  }, 900);
}
function prOnMessage(event) {
  const data = event.data;
  if (!data || data.kit !== PR_CH || !event.source) return;
  const source = event.source;
  if (data.kind === 'bye') {
    prByeAt = Date.now();
    prScheduleRecover();
    return;
  }
  if (data.kind === 'hello') {
    prWin = source;
    prLastHelloAt = Date.now();
    if (!prPeer) prPeer = {session: null, gen: null, previewGen: null};
    prPeer.session = data.session;
    prPeer.gen = data.gen;
    prPeer.previewGen = data.previewGen;
    prAdoptMessageClock(data.clock);
    if (!prNotesSize && Number(data.notesSize) > 0) {
      prNotesSize = Math.max(18, Math.min(64, Math.round(Number(data.notesSize))));
    }
    if (current < 0) {
      prPost(source, {kit: PR_CH, kind: 'wait'});
      return;
    }
    if (data.session !== prSession || data.gen !== prGen ||
        data.previewGen !== prPreviewGen) {
      prSendStateTo(source);
    }
    prSendTickTo(source);
    return;
  }
  if (data.kind === 'cmd') {
    prWin = source;
    prHandleCmd(data);
  }
}
function prMove(direction) {
  if (panelOpen()) return;
  if (curtainUp()) { revealCurtain(); return; }
  if (direction === 'next') next(); else prev();
}
function prHandleCmd(data) {
  const cmd = data.cmd;
  if (cmd === 'next') { prMove('next'); return; }
  if (cmd === 'prev') { prMove('prev'); return; }
  if (cmd === 'short') { setShort(!shortOn); tell(); return; }
  if (cmd === 'black') { prBlack(); return; }
  if (cmd === 'pause') {
    prReadClock();
    prClock.paused = !prClock.paused;
    prClock.last = Date.now();
    tell();
    return;
  }
  if (cmd === 'reset') {
    prClock.elapsed = 0;
    prClock.span = {};
    prClock.last = Date.now();
    if (!prClock.started && current > 0) prClock.started = true;
    tell();
    return;
  }
  if (cmd === 'fontSize') {
    const value = Math.round(Number(data.value));
    if (Number.isFinite(value)) {
      prNotesSize = Math.max(18, Math.min(64, value));
      tell();
    }
    return;
  }
  if (cmd === 'key') {
    prPressKey(data.key, data);
    return;
  }
  if (cmd === 'show' && Number.isInteger(data.i) && data.i >= 0 && data.i < L.length) {
    if (panelOpen()) return;
    if (curtainUp()) { revealCurtain(); return; }
    if (data.i === current) return;
    if (data.i >= MAIN && current < MAIN) {
      try { returnTo = current; } catch (_) {}
    }
    revisit(data.i);
  }
}
let prAllowedActions = null;
function prTalkActions() {
  if (prAllowedActions) return prAllowedActions;
  const set = new Set();
  const names = [' ', 'Enter', 'PageDown', 'PageUp', 'Backspace', 'ArrowLeft',
    'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'r', 'f', 'x', 'b',
    '.', '+', '=', '-'];
  names.forEach(name => {
    const entry = boundKeys.get(name.toLowerCase());
    if (entry && entry.action && entry.action !== inputNothing) set.add(entry.action);
  });
  prAllowedActions = set;
  return set;
}
function prTalkKey(key, options) {
  if (current < 0 || !L[current]) return '';
  const vote = L[current].type === 'vote';
  const code = String(options && options.code || '');
  const shift = !!(options && options.shiftKey);
  const canon = prCanonKey(key, code, shift);
  if (canon === '=') return '';
  const raw = String(key == null ? '' : key);
  const allowed = prTalkActions();
  if (typeof keyFor === 'function') {
    for (const probeKey of [raw, canon]) {
      const entry = keyFor({key: probeKey, code: code, shiftKey: shift});
      if (entry && entry.action && entry.action !== inputNothing &&
          allowed.has(entry.action)) return canon;
    }
  }
  if (vote) {
    const digit = prDigitKey(key) || prDigitKey(canon);
    if (digit && /^[1-4]$/.test(digit)) return digit;
  }
  return '';
}
function prPressKey(key, options) {
  const allowed = prTalkKey(key, options);
  if (!allowed) return;
  const target = document.querySelector('.slide.on') || document.body;
  if (!target) return;
  const event = new KeyboardEvent('keydown', {
    key: allowed, code: String(options && options.code || ''), bubbles: true, cancelable: true,
    shiftKey: !!(options && options.shiftKey),
    repeat: !!(options && options.repeat)
  });
  target.dispatchEvent(event);
}
function prBlack() {
  toggleCurtain();
}

/* Popup blocked notice on the audience screen: only this sentence, never notes. */
let prNotice = null, prNoticeTimer = 0;
function prShowBlocked() {
  if (!prNotice) {
    prNotice = document.createElement('div');
    prNotice.id = 'popup-notice';
    prNotice.setAttribute('role', 'alert');
    prNotice.style.cssText =
      'position:fixed;inset-block-end:16px;inset-inline-end:16px;z-index:99999;' +
      'max-width:min(360px,calc(100vw - 32px));background:#1b2430;color:#fff;' +
      'border:1px solid #4a5a70;border-radius:10px;padding:10px 14px;' +
      'text-align:start;box-shadow:0 6px 24px rgba(0,0,0,.35);' +
      'font:600 15px/1.35 system-ui,sans-serif;' +
      'direction:' + (RTL ? 'rtl' : 'ltr');
    document.body.appendChild(prNotice);
  }
  prNotice.textContent = W.presenterPopupBlocked;
  prNotice.style.display = 'block';
  clearTimeout(prNoticeTimer);
  prNoticeTimer = setTimeout(prHideBlocked, 4000);
}
function prHideBlocked() {
  clearTimeout(prNoticeTimer);
  prNoticeTimer = 0;
  if (prNotice && prNotice.parentNode) prNotice.parentNode.removeChild(prNotice);
  prNotice = null;
}

/* Presenter window: open, reuse, recover. */
let prBlobUrl = null;
function prDeckFontFamily() {
  try {
    const slide = document.querySelector('.slide');
    return slide ? getComputedStyle(slide).fontFamily || '' : '';
  } catch (_) {
    return '';
  }
}
function prPageConfig() {
  return {
    lang: D.lang || 'en',
    rtl: RTL,
    styleName: D.style || 'bureau',
    css: prDeckCss(),
    fontFamily: prDeckFontFamily(),
    codeKeys: PR_CODE_KEYS,
    words: prWords(),
    digits: Array.from({length: 10}, (_, i) => localDigits(String(i))),
    presenterTitle: W.presenterTitle
  };
}
function prOpenBlob() {
  const html = prPresenterHtml();
  const url = URL.createObjectURL(new Blob([html], {type: 'text/html'}));
  let win = null;
  try { win = window.open(url, PR_NAME, 'width=960,height=700'); } catch (_) {}
  if (!win) { URL.revokeObjectURL(url); return null; }
  const old = prBlobUrl;
  prBlobUrl = url;
  if (old && old !== url) setTimeout(() => URL.revokeObjectURL(old), 4000);
  prOpenedAt = Date.now();
  prPeer = null;
  return win;
}
function presenter() {
  if (KIT.shared) return;
  try {
    if (prWin && prWin.closed) prWin = null;
    if (prWin) {
      const connected = !!(prPeer && Date.now() - prLastHelloAt < 3000);
      if (connected) {
        try { prWin.focus(); } catch (_) {}
        prHideBlocked();
        prGen++;
        prPreviewCheck();
        prSendStateTo(prWin);
        prSendTickTo(prWin);
        return;
      }
      if (prOpenedAt && Date.now() - prOpenedAt < 2000) {
        try { prWin.focus(); } catch (_) {}
        prHideBlocked();
        return;
      }
      const renamed = prOpenBlob();
      if (renamed) { prWin = renamed; prHideBlocked(); return; }
      prShowBlocked();
      return;
    }
    const win = prOpenBlob();
    if (win) { prWin = win; prHideBlocked(); return; }
    prShowBlocked();
  } catch (_) {
    prShowBlocked();
  }
}

/* Presenter page CSS and boot script, stringified for the popup document. */
const PR_PAGE_CSS = `
*{box-sizing:border-box}
html,body{margin:0;height:100%;background:#0f1318;color:#f3f5f8;
  font:16px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;overflow:hidden}
#app{display:flex;flex-direction:column;height:100vh;padding:12px 16px;gap:10px}
header{display:flex;align-items:center;gap:8px 14px;flex-wrap:wrap;flex:none}
.where{font-size:14px;color:#b8c2cf;white-space:nowrap}
.say-title{font-size:16px;font-weight:700;color:#f3f5f8;overflow:hidden;
  text-overflow:ellipsis;white-space:nowrap;max-width:48vw}
.controls{margin-inline-start:auto;display:flex;gap:6px;flex-wrap:wrap}
button{font:inherit;font-size:14px;background:#222b35;color:#f3f5f8;
  border:1px solid #3a4757;border-radius:8px;padding:6px 10px;min-height:34px;cursor:pointer}
button:hover{background:#2c3744}
button:focus-visible{outline:2px solid #8fc7ff;outline-offset:2px}
.font-btn{min-width:36px;font-weight:700}
#lost{display:none;background:#3a2a12;color:#ffd166;border:1px solid #8a6a2a;
  padding:8px 12px;border-radius:8px;font-size:15px;line-height:1.35;flex:none}
#lost.on{display:block}
#keyHint{display:none;background:#241d10;color:#ffd166;border:1px solid #6a5626;
  border-radius:8px;padding:6px 10px;font-size:14px;line-height:1.35;flex:none}
#keyHint.on{display:block}
#shortBtn.off,#shortInfo.off{display:none}
.short-info{font-size:13px;color:#b8c2cf;align-self:center}
#main{display:grid;grid-template-columns:minmax(0,1fr) clamp(210px,30vw,300px);
  gap:12px;min-height:0;flex:1}
.notes-pane{display:flex;flex-direction:column;min-height:0;background:#151b22;
  border:1px solid #2a3542;border-radius:10px;padding:8px 14px 12px}
.label{font-size:12px;text-transform:uppercase;letter-spacing:.08em;
  color:#9aa8b8;font-weight:600}
#notes{flex:1;overflow-y:auto;overscroll-behavior:contain;padding-inline-end:4px;
  line-height:1.4;overflow-wrap:break-word;font-size:clamp(24px,5.4vh,44px)}
#notes p{margin:0 0 .65em}
#notes p:last-child{margin-bottom:0}
#notes strong{color:#fff;font-weight:700}
.muted{color:#9aa8b8}
.side{display:flex;flex-direction:column;gap:8px;min-height:0;overflow-y:auto;
  padding-inline-end:2px}
.card{background:#151b22;border:1px solid #2a3542;border-radius:10px;padding:8px 11px}
.card.off{display:none}
#timeLabel{margin-bottom:1px}
#timeLeft{font-size:clamp(26px,4.6vh,36px);font-weight:700;line-height:1.15;
  font-variant-numeric:tabular-nums;color:#fff}
#timeLeft.late{color:#ffd166}
#pace{margin-top:2px;font-size:14px;color:#b8c2cf}
#pace.late{color:#ffd166;font-weight:600}
.clock-row{display:flex;align-items:center;gap:8px;margin-top:7px;font-size:14px;
  color:#b8c2cf;flex-wrap:wrap}
#clockLabel{font-size:12px;color:#9aa8b8;text-transform:uppercase;letter-spacing:.06em;
  font-weight:600}
#clockLabel.off{display:none}
#clock{font-size:15px;color:#f3f5f8;font-variant-numeric:tabular-nums;font-weight:600}
#clock.off{display:none}
.clock-row button{min-height:28px;padding:3px 8px;font-size:13px}
#sectionTitle{font-size:14px;color:#e8edf3;margin-top:2px;font-weight:600}
#sectionWho{font-size:13px;color:#9aa8b8}
#sectionLeft{font-size:24px;font-weight:700;font-variant-numeric:tabular-nums;
  margin-top:3px;line-height:1.2}
#sectionLeft.late{color:#ffd166}
#sectionLeft.words{font-size:17px}
#sectionLeft.off,#sectionPace.off{display:none}
#sectionPace{font-size:13px;color:#9aa8b8;margin-top:1px}
.handover{display:none;border-color:#38506a;background:#141e2a}
.handover.on{display:block}
#handoverLine{font-size:16px;line-height:1.35;margin-top:4px}
#handoverLine p{margin:0 0 .35em}
#handoverLine p:last-child{margin-bottom:0}
#handoverWho{font-size:14px;color:#9fd3ff;margin-top:4px;font-weight:600}
#nextSays{font-size:17px;font-weight:600;line-height:1.3;margin-top:2px}
#previewBox{margin-top:8px;max-width:220px}
#previewBox.off,#nextEnd.off{display:none}
#nextEnd{font-size:15px;color:#b8c2cf;margin-top:6px}
#preview{position:relative;overflow:hidden;width:100%;aspect-ratio:16/9;
  background:#000;border-radius:4px;pointer-events:none;user-select:none}
#tray{display:flex;gap:6px;flex-wrap:wrap;align-items:center;flex:none}
#tray.off{display:none}
#tabs{display:flex;gap:6px;flex-wrap:wrap}
.tab{min-height:30px;padding:4px 10px;font-size:13px}
.tab[aria-pressed="true"]{background:#2f4258;border-color:#5b86b5}
#panel{display:none;position:fixed;inset-inline:16px;bottom:52px;max-height:42vh;
  overflow:auto;background:#151b22;border:1px solid #3a4757;border-radius:10px;
  padding:10px 12px;z-index:5;box-shadow:0 8px 30px rgba(0,0,0,.5)}
#panel.on{display:block}
.qa-item{margin:0 0 7px}
.qa-q{width:100%;text-align:start;font-weight:600;background:#1e2833}
.qa-a{display:none;margin:4px 0 0;padding:8px 10px;background:#10151b;
  border-radius:6px;font-size:15px;line-height:1.45}
.qa-a p{margin:0 0 .5em}
.qa-a p:last-child{margin-bottom:0}
.qa-item.open .qa-a{display:block}
.jump{display:block;width:100%;text-align:start;margin:0 0 6px}
.problem{padding:6px 8px;margin:0 0 6px;background:#10151b;border-radius:6px;
  color:#ffd166;font-size:15px}
#jumpPanel{display:none;position:fixed;inset:0;z-index:8;background:rgba(0,0,0,.55);
  align-items:center;justify-content:center;padding:16px}
#jumpPanel.on{display:flex}
.jump-card{width:min(520px,100%);max-height:80vh;display:flex;flex-direction:column;
  gap:8px;background:#151b22;border:1px solid #3a4757;border-radius:10px;padding:12px 14px;
  box-shadow:0 10px 36px rgba(0,0,0,.55)}
.jump-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
.jump-title{font-size:16px;font-weight:700}
.jump-input{font:inherit;font-size:15px;background:#0f1318;color:#f3f5f8;
  border:1px solid #3a4757;border-radius:8px;padding:7px 9px;min-height:36px}
.jump-input:focus-visible{outline:2px solid #8fc7ff;outline-offset:2px}
.jump-list{display:flex;flex-direction:column;gap:4px;overflow:auto;min-height:0}
.jump-row{display:flex;align-items:baseline;gap:8px;width:100%;text-align:start;
  font-size:14px;padding:6px 8px;min-height:32px;background:#1b2430;border-color:#2f3b4a}
.jump-row.on{background:#2f4258;border-color:#5b86b5}
.jump-num{min-width:2.2ch;color:#b8c2cf;font-variant-numeric:tabular-nums}
.jump-tag{font-size:11px;color:#9aa8b8;margin-inline-start:auto}
.jump-empty{color:#b8c2cf;font-size:14px;margin:6px 2px}
@media (max-height:620px){#app{padding:7px 12px;gap:6px}#notes{font-size:clamp(22px,5vh,34px)}
  #main{gap:9px}.side{gap:4px}.card{padding:5px 9px}#previewBox{max-width:155px}
  .clock-row{margin-top:5px}#sectionLeft{font-size:21px}}
@media (max-width:620px){
  #main{display:flex;flex-direction:column;gap:8px}
  .notes-pane{order:1;flex:1;min-height:0}
  .side{order:2;flex:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));
    gap:8px;overflow:visible;padding-inline-end:0}
  .side .card{min-width:0}
  #notes{font-size:clamp(20px,4.4vh,34px)}
  #previewBox{max-width:100%}
}
`;

function prPageBoot(cfg) {
  var CH = 'kit-pres';
  var W = cfg.words;
  var DIGITS = cfg.digits || ['0', '1', '2', '3', '4', '5', '6', '7', '8', '9'];
  function localDigits(text) {
    return String(text == null ? '' : text)
      .replace(/\d/g, function (d) { return DIGITS[+d] || d; });
  }
  var $ = function (id) { return document.getElementById(id); };
  var notes = $('notes');
  var previewBox = $('previewBox');
  var previewHost = $('preview');
  var tabsEl = $('tabs');
  var panelEl = $('panel');
  var shortBtn = $('shortBtn');
  var shortInfo = $('shortInfo');
  var keyHint = $('keyHint');
  var jumpPanel = $('jumpPanel');
  var jumpInput = $('jumpInput');
  var jumpList = $('jumpList');
  var jumpEmpty = $('jumpEmpty');
  var jumpClose = $('jumpClose');
  var lastHeard = Date.now();
  var lostShown = false;
  var session = null, stateGen = null, previewGen = null;
  var lastClock = null, lastView = null, lastMeta = null, lastBaseAt = 0, mainWin = null;
  var notesSize = 0;
  var lists = {qa: [], backups: [], optional: [], problems: []};
  var listSig = '', tabDefs = [], openTab = null;
  var lastState = null, stateSlides = [];
  var jumpOpen = false, jumpActive = -1, jumpMatches = [];
  var keyHintTimer = 0;
  var previewRoot = null, previewStage = null;
  var CODE_KEYS = cfg.codeKeys || {};
  var PREVIEW_CSS = ':host{position:relative;display:block;width:100%;height:100%;' +
    'overflow:hidden;background:#000}' +
    '#stage{position:absolute!important;inset:auto auto auto 0!important;' +
    'left:0!important;top:0!important;width:1920px!important;height:1080px!important;' +
    'transform-origin:0 0!important;overflow:hidden!important;display:block!important}' +
    '#stage *{transition:none!important;animation:none!important}' +
    '#stage .slide{visibility:hidden!important;opacity:0!important}' +
    '#stage .slide.on{visibility:visible!important;opacity:1!important}' +
    '#stage .fx{opacity:var(--o,1)!important;transform:none!important}' +
    '#stage .dr{stroke-dashoffset:0!important}' +
    '#stage .gx,#stage .gy{transform:none!important}' +
    '#stage .la{opacity:1!important}';

  function send(obj) {
    obj.kit = CH;
    var target = window.opener || mainWin;
    try { if (target) target.postMessage(obj, '*'); } catch (e) {}
  }
  function tpl(text, vars) {
    return String(text == null ? '' : text).replace(/\{(\w+)\}/g, function (m, key) {
      return vars && vars[key] != null ? String(vars[key]) : m;
    });
  }
  function digitKey(key) {
    var text = String(key == null ? '' : key);
    if (/^[0-9]$/.test(text)) return text;
    var cp = text.charCodeAt(0);
    if (cp >= 0x0660 && cp <= 0x0669) return String(cp - 0x0660);
    if (cp >= 0x06f0 && cp <= 0x06f9) return String(cp - 0x06f0);
    return '';
  }
  function asciiDigits(text) {
    return String(text == null ? '' : text)
      .replace(/[\u0660-\u0669\u06f0-\u06f9]/g, function (ch) {
        return digitKey(ch);
      });
  }
  function canonKey(key, code, shift) {
    var raw = String(key == null ? '' : key);
    var lower = raw.toLowerCase();
    if ([' ', 'Enter', 'PageDown', 'PageUp', 'Backspace', 'ArrowLeft', 'ArrowRight',
      'ArrowUp', 'ArrowDown', 'Home', 'End', 'Escape'].indexOf(raw) >= 0) return raw;
    if (['.', '+', '-', '='].indexOf(raw) >= 0) return raw;
    if (raw === '?' || raw === '\u061f') return '?';
    if (/^[a-zA-Z]$/.test(raw)) return lower;
    var digit = digitKey(raw);
    if (digit) return digit;
    var codeText = String(code || '');
    if (codeText === 'Slash' || codeText === 'NumpadDivide') return shift ? '?' : '/';
    var mapped = CODE_KEYS[codeText];
    if (mapped === '=' || codeText === 'Equal') return shift ? '+' : '=';
    if (mapped) return mapped;
    return lower;
  }
  function voteSlide() {
    return !!(lastState && lastState.type === 'vote');
  }
  function talkKey(key, code, shift) {
    var k = canonKey(key, code, shift);
    if ([' ', 'Enter', 'PageDown', 'PageUp', 'Backspace', 'ArrowLeft', 'ArrowRight',
      'ArrowUp', 'ArrowDown', 'Home', 'End'].indexOf(k) >= 0) return k;
    if (k === 'b' || k === '.' || k === 'x' || k === 'r' || k === 'f' ||
        k === '+' || k === '-') return k;
    if (voteSlide() && /^[1-4]$/.test(k)) return k;
    return '';
  }
  function clockText(sec) {
    var s = Math.max(0, Math.floor(Number(sec) || 0));
    var r = s % 60;
    return localDigits(Math.floor(s / 60) + ':' + (r < 10 ? '0' : '') + r);
  }
  function leftClock(sec) {
    var s = Math.max(0, Math.ceil(Number(sec) || 0));
    var r = s % 60;
    return localDigits(Math.floor(s / 60) + ':' + (r < 10 ? '0' : '') + r);
  }
  function behindWords(sec) {
    if (sec < 60) {
      var n = Math.max(1, Math.round(sec));
      return n === 1 ? W.presenterBehindOneSec
        : localDigits(tpl(W.presenterBehindSec, {n: n}));
    }
    var m = Math.max(1, Math.round(sec / 60));
    return m === 1 ? W.presenterBehindOneMin
      : localDigits(tpl(W.presenterBehindMin, {n: m}));
  }
  function clockDelta() {
    if (!lastClock || !lastClock.started || lastClock.paused) return 0;
    return Math.max(0, (Date.now() - lastBaseAt) / 1000);
  }
  function localClock() {
    if (!lastClock) return null;
    var dt = clockDelta();
    var copy = {started: lastClock.started, paused: lastClock.paused,
      elapsed: (Number(lastClock.elapsed) || 0) + dt, span: {}};
    Object.keys(lastClock.span || {}).forEach(function (key) {
      copy.span[key] = Number(lastClock.span[key]) || 0;
    });
    if (dt && lastMeta && lastMeta.sectionOn) {
      var key = String(lastMeta.sectionKey);
      copy.span[key] = (copy.span[key] || 0) + dt;
    }
    return copy;
  }
  function hello() {
    send({kind: 'hello', session: session, gen: stateGen, notesSize: notesSize,
      previewGen: previewGen, clock: localClock()});
  }
  function setupLabels() {
    $('back').textContent = W.presenterBack;
    $('nextBtn').textContent = W.presenterNextButton;
    $('blackBtn').textContent = W.presenterBlackScreen;
    $('fontDown').textContent = '\u2212';
    $('fontUp').textContent = '+';
    $('fontDown').setAttribute('aria-label', W.presenterSmallerNotes);
    $('fontUp').setAttribute('aria-label', W.presenterLargerNotes);
    $('notesLabel').textContent = W.presenterNotes;
    $('thisSection').textContent = W.presenterThisSection;
    $('handoverLabel').textContent = W.presenterHandover;
    $('nextPressLabel').textContent = W.presenterNextPress;
    $('nextSlideLabel').textContent = W.presenterNextSlide;
    $('nextEnd').textContent = W.presenterEndTalk;
    $('reset').textContent = W.presenterReset;
    $('pause').textContent = W.presenterPause;
    $('timeLabel').textContent = W.presenterTimeLeft;
    $('clockLabel').textContent = W.presenterElapsed;
    $('lost').textContent = W.presenterConnectionLost;
    $('shortBtn').textContent = W.presenterShort;
    $('jumpTitle').textContent = W.presenterJump;
    $('jumpInput').setAttribute('aria-label', W.presenterJump);
    $('jumpInput').setAttribute('placeholder', W.presenterJump);
    $('jumpClose').textContent = '\u00d7';
    $('jumpClose').setAttribute('aria-label', W.jumpClose || W.helpClose);
    notes.setAttribute('aria-label', W.presenterNotes);
  }
  function setupPreview() {
    previewRoot = previewHost.attachShadow
      ? previewHost.attachShadow({mode: 'open'}) : previewHost;
    var style = document.createElement('style');
    var fontStyle = document.getElementById('deck-fonts');
    var fontCss = fontStyle ? fontStyle.textContent || '' : '';
    style.textContent = fontCss + '\n' + cfg.css + '\n' + PREVIEW_CSS;
    previewRoot.appendChild(style);
    previewStage = document.createElement('div');
    previewStage.id = 'stage';
    previewStage.className = 'style-' + cfg.styleName;
    if (cfg.rtl) previewStage.setAttribute('dir', 'rtl');
    if (cfg.lang) previewStage.setAttribute('lang', cfg.lang);
    previewRoot.appendChild(previewStage);
    window.addEventListener('resize', resizePreview);
  }
  function resizePreview() {
    if (!previewStage) return;
    var width = previewHost.clientWidth || previewBox.clientWidth;
    if (width > 0) previewStage.style.transform = 'scale(' + (width / 1920) + ')';
  }
  function setPreview(html) {
    if (!previewRoot) setupPreview();
    if (html) {
      previewStage.innerHTML = html;
      resizePreview();
      requestAnimationFrame(resizePreview);
    } else {
      previewStage.innerHTML = '';
    }
  }
  function renderPanel() {
    var buttons = tabsEl.querySelectorAll('[role="tab"]');
    var selected = false;
    for (var i = 0; i < buttons.length; i++) {
      var on = buttons[i].dataset.tab === openTab;
      buttons[i].setAttribute('aria-selected', String(on));
      buttons[i].tabIndex = on ? 0 : -1;
      if (on) selected = true;
    }
    if (!selected && buttons.length) buttons[0].tabIndex = 0;
    panelEl.textContent = '';
    if (!openTab) {
      panelEl.classList.remove('on');
      panelEl.removeAttribute('aria-labelledby');
      return;
    }
    panelEl.classList.add('on');
    panelEl.setAttribute('aria-labelledby', 'tab-' + openTab);
    if (openTab === 'qa') {
      lists.qa.forEach(function (item) {
        var wrap = document.createElement('div');
        wrap.className = 'qa-item';
        var q = document.createElement('button');
        q.type = 'button';
        q.className = 'qa-q';
        q.setAttribute('aria-expanded', 'false');
        q.textContent = item.q;
        var a = document.createElement('div');
        a.className = 'qa-a';
        a.innerHTML = item.aHtml;
        q.addEventListener('click', function () {
          var open = wrap.classList.toggle('open');
          q.setAttribute('aria-expanded', String(open));
        });
        wrap.appendChild(q);
        wrap.appendChild(a);
        panelEl.appendChild(wrap);
      });
    } else if (openTab === 'backups' || openTab === 'optional') {
      (lists[openTab] || []).forEach(function (item) {
        var b = document.createElement('button');
        b.type = 'button';
        b.className = 'jump';
        b.textContent = item.title;
        b.addEventListener('click', function () {
          send({kind: 'cmd', cmd: 'show', i: item.i});
          openTab = null;
          renderPanel();
        });
        panelEl.appendChild(b);
      });
    } else if (openTab === 'problems') {
      lists.problems.forEach(function (item) {
        var p = document.createElement('div');
        p.className = 'problem';
        p.textContent = item.text;
        panelEl.appendChild(p);
      });
    }
  }
  function renderLists() {
    var sig = JSON.stringify(lists);
    if (sig === listSig) return;
    listSig = sig;
    tabsEl.textContent = '';
    tabDefs = [];
    if (lists.qa && lists.qa.length) {
      tabDefs.push({id: 'qa', label: W.presenterQaTitle, count: lists.qa.length});
    }
    if (lists.backups && lists.backups.length) {
      tabDefs.push({id: 'backups', label: W.presenterBackupTitle, count: lists.backups.length});
    }
    if (lists.optional && lists.optional.length) {
      tabDefs.push({id: 'optional', label: W.presenterOptionalTitle, count: lists.optional.length});
    }
    if (lists.problems && lists.problems.length) {
      tabDefs.push({id: 'problems', label: W.presenterProblemsTitle, count: lists.problems.length});
    }
    $('tray').classList.toggle('off', !tabDefs.length);
    var stillThere = tabDefs.some(function (def) { return def.id === openTab; });
    if (!stillThere) openTab = null;
    var labels = tabDefs.map(function (def) { return def.label; });
    if (labels.length) tabsEl.setAttribute('aria-label', labels.join(', '));
    else tabsEl.removeAttribute('aria-label');
    tabDefs.forEach(function (def) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'tab';
      b.id = 'tab-' + def.id;
      b.dataset.tab = def.id;
      b.setAttribute('role', 'tab');
      b.setAttribute('aria-controls', 'panel');
      b.setAttribute('aria-selected', String(openTab === def.id));
      var labelSpan = document.createElement('span');
      labelSpan.className = 'tab-label';
      labelSpan.textContent = def.label;
      var countSpan = document.createElement('span');
      countSpan.className = 'tab-count';
      countSpan.textContent = localDigits(def.count);
      b.appendChild(labelSpan);
      b.appendChild(document.createTextNode(' '));
      b.appendChild(countSpan);
      b.addEventListener('click', function () {
        openTab = openTab === def.id ? null : def.id;
        renderPanel();
      });
      tabsEl.appendChild(b);
    });
    renderPanel();
  }
  function paintJump() {
    var rows = jumpList.querySelectorAll('.jump-row');
    for (var i = 0; i < rows.length; i++) {
      var on = i === jumpActive;
      rows[i].classList.toggle('on', on);
      rows[i].setAttribute('aria-current', on ? 'true' : 'false');
      if (on && rows[i].scrollIntoView) rows[i].scrollIntoView({block: 'nearest'});
    }
  }
  function renderJumpList(resetActive) {
    if (!jumpOpen) return;
    var q = asciiDigits(jumpInput.value).trim().toLowerCase();
    jumpMatches = stateSlides.filter(function (item) {
      if (!q) return true;
      var num = asciiDigits(item.n != null ? String(item.n) : '');
      return (num && num.indexOf(q) === 0) ||
        String(item.title || '').toLowerCase().indexOf(q) >= 0;
    });
    if (resetActive !== false) jumpActive = jumpMatches.length ? 0 : -1;
    if (jumpActive >= jumpMatches.length) jumpActive = jumpMatches.length - 1;
    jumpList.textContent = '';
    jumpMatches.forEach(function (item, idx) {
      var b = document.createElement('button');
      b.type = 'button';
      b.className = 'jump-row';
      b.dataset.index = String(idx);
      b.setAttribute('aria-current', 'false');
      var num = document.createElement('span');
      num.className = 'jump-num';
      num.textContent = item.n != null ? localDigits(item.n) : '';
      var title = document.createElement('span');
      title.className = 'jump-name';
      title.textContent = item.title;
      b.appendChild(num);
      b.appendChild(title);
      if (item.optional) {
        var tag = document.createElement('span');
        tag.className = 'jump-tag';
        tag.textContent = W.jumpOptional || '';
        b.appendChild(tag);
      } else if (item.backup) {
        var tag2 = document.createElement('span');
        tag2.className = 'jump-tag';
        tag2.textContent = W.jumpBackupSlide || '';
        b.appendChild(tag2);
      }
      jumpList.appendChild(b);
    });
    jumpEmpty.hidden = jumpMatches.length > 0;
    jumpEmpty.textContent = jumpMatches.length ? '' : (W.jumpNone || '');
    paintJump();
  }
  function openJump() {
    jumpOpen = true;
    jumpPanel.classList.add('on');
    jumpInput.value = '';
    jumpActive = -1;
    var here = lastState && lastState.i != null ? lastState.i : -1;
    renderJumpList(false);
    jumpMatches.forEach(function (item, idx) {
      if (item.i === here) jumpActive = idx;
    });
    if (jumpActive < 0 && jumpMatches.length) jumpActive = 0;
    paintJump();
    try { jumpInput.focus(); } catch (_) {}
  }
  function closeJump() {
    jumpOpen = false;
    jumpActive = -1;
    jumpPanel.classList.remove('on');
  }
  function toggleJump() {
    if (jumpOpen && !jumpInput.value.trim()) { closeJump(); return; }
    openJump();
  }
  function jumpTo(index) {
    if (!Number.isInteger(index) || index < 0) return;
    closeJump();
    send({kind: 'cmd', cmd: 'show', i: index});
  }
  function moveJump(delta) {
    if (!jumpMatches.length) return;
    jumpActive = (jumpActive + delta + jumpMatches.length) % jumpMatches.length;
    paintJump();
  }
  function applyClock(clock, view, meta) {
    lastClock = clock;
    lastView = view;
    if (meta) lastMeta = meta;
    lastBaseAt = Date.now();
    drawClock();
  }
  function drawClock() {
    if (!lastClock || !lastView) return;
    var dt = clockDelta();
    var elapsed = (Number(lastClock.elapsed) || 0) + dt;
    var meta = lastMeta || {planSec: null, sectionOn: lastView.sectionOn,
      sectionKey: -1, sectionBudgetSec: null};
    var plan = meta.planSec != null ? Math.round(meta.planSec) : null;
    var hasPlan = plan != null;
    var late = false, pace = '';
    if (hasPlan) {
      var behind = elapsed - plan;
      if (behind > 0) { late = true; pace = behindWords(behind); }
      else pace = tpl(W.presenterPlan, {time: clockText(plan)});
    }
    $('timeLabel').textContent = hasPlan ? W.presenterTimeLeft : W.presenterElapsed;
    $('timeLeft').textContent = localDigits(hasPlan
      ? leftClock(Math.max(0, plan - elapsed)) : clockText(elapsed));
    $('timeLeft').classList.toggle('late', late);
    $('pace').textContent = localDigits(pace);
    $('pace').classList.toggle('late', late);
    $('clock').textContent = localDigits(clockText(elapsed));
    $('clock').classList.toggle('off', !hasPlan);
    $('clockLabel').classList.toggle('off', !hasPlan);
    $('pause').textContent = lastClock.paused ? W.presenterResume : W.presenterPause;
    if (lastView.sectionOn) {
      $('sectionCard').classList.remove('off');
      $('sectionTitle').textContent = lastView.sectionTitle || '';
      $('sectionWho').textContent = lastView.sectionWho || '';
      var leftEl = $('sectionLeft');
      var budget = meta.sectionBudgetSec != null ? Math.round(meta.sectionBudgetSec) : null;
      var sectionHasTime = hasPlan && meta.sectionOn && budget != null;
      var wordsClass = '', lateClass = '', leftText = '', paceText = '';
      if (sectionHasTime) {
        var spent = Number((lastClock.span || {})[String(meta.sectionKey)]) || 0;
        if (dt) spent += dt;
        var remaining = budget - spent;
        if (remaining >= 0) {
          leftText = leftClock(remaining);
          paceText = W.presenterLeft;
        } else {
          leftText = behindWords(-remaining);
          lateClass = ' late';
          wordsClass = ' words';
          paceText = tpl(W.presenterPlan, {time: clockText(budget)});
        }
      }
      leftEl.textContent = localDigits(leftText);
      leftEl.className = 'num' + lateClass + wordsClass + (sectionHasTime ? '' : ' off');
      $('sectionPace').textContent = localDigits(paceText);
      $('sectionPace').classList.toggle('off', !sectionHasTime);
    } else {
      $('sectionCard').classList.add('off');
    }
  }
  function renderState(state) {
    lastState = state;
    stateSlides = state.slides || [];
    $('where').textContent = localDigits(state.whereText);
    $('sayTitle').textContent = state.titleText;
    notes.innerHTML = state.notesHtml;
    notesSize = state.notesSize || 0;
    notes.style.fontSize = notesSize > 0 ? notesSize + 'px' : '';
    $('nextSays').textContent = state.nextSaysText;
    previewBox.classList.toggle('off', !state.nextHas);
    $('nextEnd').classList.toggle('off', !!state.nextHas);
    if (!state.nextHas) $('nextEnd').textContent = state.nextEndText;
    var shortData = state.shortInfo || {};
    shortBtn.textContent = shortData.on ? W.presenterFull : W.presenterShort;
    shortBtn.classList.toggle('off', !shortData.show);
    shortInfo.classList.toggle('off', !shortData.show);
    shortInfo.textContent = shortData.show
      ? tpl(W.presenterShortSaves, {n: localDigits(shortData.count),
        time: localDigits(shortData.savedText || '0:00')})
      : '';
    if (jumpOpen) renderJumpList(false);
    var hand = $('handoverCard');
    if (state.handover) {
      hand.classList.add('on');
      $('handoverLine').innerHTML = state.handover.lineHtml || '';
      $('handoverWho').textContent = state.handover.whoText || '';
      $('handoverWho').classList.toggle('off', !state.handover.whoText);
    } else {
      hand.classList.remove('on');
    }
    if (state.lists) {
      lists = state.lists;
      renderLists();
    }
    applyClock(state.clock, state.view, state.meta);
    if (state.nextHas) resizePreview();
  }
  function isTyping(target) {
    return !!(target && target.closest &&
      target.closest('input,textarea,select,[contenteditable]'));
  }

  if (cfg.fontFamily) document.body.style.fontFamily = cfg.fontFamily;
  setupLabels();
  $('back').addEventListener('click', function () { send({kind: 'cmd', cmd: 'prev'}); });
  $('nextBtn').addEventListener('click', function () { send({kind: 'cmd', cmd: 'next'}); });
  $('blackBtn').addEventListener('click', function () { send({kind: 'cmd', cmd: 'black'}); });
  $('pause').addEventListener('click', function () { send({kind: 'cmd', cmd: 'pause'}); });
  $('reset').addEventListener('click', function () { send({kind: 'cmd', cmd: 'reset'}); });
  shortBtn.addEventListener('click', function () { send({kind: 'cmd', cmd: 'short'}); });
  function resizeNotes(delta) {
    var now = parseFloat(getComputedStyle(notes).fontSize) || 32;
    var next = Math.max(18, Math.min(64, Math.round(now + delta * 3)));
    notesSize = next;
    notes.style.fontSize = next + 'px';
    send({kind: 'cmd', cmd: 'fontSize', value: next});
  }
  $('fontDown').addEventListener('click', function () { resizeNotes(-1); });
  $('fontUp').addEventListener('click', function () { resizeNotes(1); });
  jumpClose.addEventListener('click', closeJump);
  jumpList.addEventListener('click', function (e) {
    var row = e.target && e.target.closest ? e.target.closest('.jump-row') : null;
    if (!row) return;
    var item = jumpMatches[+row.dataset.index];
    if (item) jumpTo(item.i);
  });
  jumpInput.addEventListener('input', function () { renderJumpList(true); });
  tabsEl.addEventListener('keydown', function (e) {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft' &&
        e.key !== 'Home' && e.key !== 'End') return;
    var tabs = tabsEl.querySelectorAll('[role="tab"]');
    if (!tabs.length) return;
    var at = Array.prototype.indexOf.call(tabs, document.activeElement);
    if (at < 0) return;
    var next = at;
    if (e.key === 'Home') next = 0;
    else if (e.key === 'End') next = tabs.length - 1;
    else if (e.key === 'ArrowRight') next = (at + 1) % tabs.length;
    else next = (at - 1 + tabs.length) % tabs.length;
    e.preventDefault();
    e.stopPropagation();
    tabs[next].focus();
    openTab = tabs[next].dataset.tab;
    renderPanel();
  });
  function showKeyHint(label) {
    keyHint.textContent = tpl(W.presenterKeyElsewhere, {key: label});
    keyHint.classList.add('on');
    clearTimeout(keyHintTimer);
    keyHintTimer = setTimeout(function () { keyHint.classList.remove('on'); }, 4000);
  }

  document.addEventListener('click', function (e) {
    var button = e.target && e.target.closest ? e.target.closest('button') : null;
    if (button) button.blur();
  }, true);

  window.addEventListener('keydown', function (e) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.defaultPrevented) return;
    if (jumpOpen) {
      if (e.key === 'Escape') {
        closeJump();
        e.preventDefault();
        return;
      }
      if (e.target === jumpInput) {
        if (e.key === 'Enter') {
          e.preventDefault();
          if (jumpMatches.length && jumpActive >= 0) jumpTo(jumpMatches[jumpActive].i);
          return;
        }
        if (e.key === 'ArrowDown') {
          e.preventDefault();
          moveJump(1);
          return;
        }
        if (e.key === 'ArrowUp') {
          e.preventDefault();
          moveJump(-1);
          return;
        }
        return;
      }
    }
    if (isTyping(e.target)) return;
    if (e.repeat) return;
    if (e.key === 'Escape') {
      if (openTab) {
        openTab = null;
        renderPanel();
        e.preventDefault();
      }
      return;
    }
    if (e.target && e.target.closest && e.target.closest('button') &&
        (e.key === ' ' || e.key === 'Enter')) return;
    if (e.key === 'Tab' || /^F\d+$/.test(e.key)) return;
    var raw = e.key;
    var canon = canonKey(raw, e.code, e.shiftKey);
    var label = raw === '\u061f' || raw === '?' ? raw : canon.toUpperCase();
    if (canon === 'e' || canon === 't' || canon === '?') {
      e.preventDefault();
      showKeyHint(label);
      return;
    }
    if (canon === 'g') {
      e.preventDefault();
      toggleJump();
      return;
    }
    var key = talkKey(raw, e.code, e.shiftKey);
    if (!key) return;
    e.preventDefault();
    send({kind: 'cmd', cmd: 'key', key: key, code: e.code,
      shiftKey: e.shiftKey, repeat: e.repeat});
  });

  function bye() {
    var target = window.opener || mainWin;
    try { if (target) target.postMessage({kit: CH, kind: 'bye'}, '*'); } catch (e) {}
  }
  window.addEventListener('pagehide', bye);
  window.addEventListener('beforeunload', bye);
  window.addEventListener('message', function (e) {
    var data = e.data;
    if (!data || data.kit !== CH) return;
    lastHeard = Date.now();
    if (e.source) mainWin = e.source;
    if (lostShown) {
      lostShown = false;
      $('lost').classList.remove('on');
    }
    if (data.kind === 'wait') return;
    if (data.kind === 'tick') {
      applyClock(data.clock, data.view, data.meta);
      return;
    }
    if (data.kind === 'preview') {
      previewGen = data.gen;
      setPreview(data.html);
      return;
    }
    if (data.kind === 'state') {
      session = data.session;
      stateGen = data.gen;
      if (data.preview) {
        previewGen = data.preview.gen;
        setPreview(data.preview.html);
      }
      renderState(data.state);
    }
  });

  setInterval(hello, 500);
  setInterval(drawClock, 200);
  setInterval(function () {
    var lost = Date.now() - lastHeard > 1800;
    if (lost !== lostShown) {
      lostShown = lost;
      $('lost').classList.toggle('on', lost);
    }
  }, 300);
  hello();
}

function prJson(value) {
  return JSON.stringify(value).replace(/</g, '\\u003c')
    .replace(/\u2028/g, '\\u2028').replace(/\u2029/g, '\\u2029');
}
function prPresenterHtml() {
  const cfg = prPageConfig();
  const fonts = prDeckFonts();
  const body =
    '<div id="app">' +
    '<header>' +
    '<span class="where" id="where" dir="auto"></span>' +
    '<span class="say-title" id="sayTitle" dir="auto"></span>' +
    '<div class="controls">' +
    '<button id="back" type="button"></button>' +
    '<button id="nextBtn" type="button"></button>' +
    '<button id="blackBtn" type="button"></button>' +
    '<button id="fontDown" type="button" class="font-btn"></button>' +
    '<button id="fontUp" type="button" class="font-btn"></button>' +
    '<button id="shortBtn" type="button" class="short-btn off"></button>' +
    '<span id="shortInfo" class="short-info off"></span>' +
    '</div></header>' +
    '<div id="lost" role="alert"></div>' +
    '<div id="keyHint" role="status" aria-live="polite"></div>' +
    '<main id="main">' +
    '<section class="notes-pane"><div class="label" id="notesLabel"></div>' +
    '<div id="notes" tabindex="0"></div></section>' +
    '<aside class="side">' +
    '<section class="card" id="timeCard"><div class="label" id="timeLabel"></div>' +
    '<div id="timeLeft" class="num"></div><div id="pace"></div>' +
    '<div class="clock-row"><span id="clockLabel"></span>' +
    '<span id="clock" class="num"></span>' +
    '<button id="pause" type="button"></button>' +
    '<button id="reset" type="button"></button></div></section>' +
    '<section class="card" id="sectionCard"><div class="label" id="thisSection"></div>' +
    '<div id="sectionTitle" dir="auto"></div><div id="sectionWho" dir="auto"></div>' +
    '<div id="sectionLeft" class="num"></div><div id="sectionPace"></div></section>' +
    '<section class="card handover" id="handoverCard">' +
    '<div class="label" id="handoverLabel"></div>' +
    '<div id="handoverLine" dir="auto"></div><div id="handoverWho" dir="auto"></div></section>' +
    '<section class="card next-card"><div class="label" id="nextPressLabel"></div>' +
    '<div id="nextSays" dir="auto"></div>' +
    '<div id="previewBox"><div class="label" id="nextSlideLabel"></div>' +
    '<div id="preview" aria-hidden="true" inert></div></div>' +
    '<div id="nextEnd" class="off"></div></section>' +
    '</aside></main>' +
    '<footer id="tray" class="off"><div id="tabs" role="tablist"></div></footer>' +
    '</div><div id="panel" role="tabpanel" tabindex="0"></div>' +
    '<div id="jumpPanel" role="dialog" aria-modal="true" aria-labelledby="jumpTitle">' +
    '<div class="jump-card"><div class="jump-head">' +
    '<span class="jump-title" id="jumpTitle"></span>' +
    '<button id="jumpClose" type="button"></button></div>' +
    '<input id="jumpInput" class="jump-input" type="text" autocomplete="off" spellcheck="false">' +
    '<div id="jumpList" class="jump-list"></div>' +
    '<p id="jumpEmpty" class="jump-empty" hidden></p></div></div>';
  return '<!DOCTYPE html><html lang="' + esc(cfg.lang) + '" dir="' +
    (cfg.rtl ? 'rtl' : 'ltr') + '"><head><meta charset="utf-8">' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">' +
    '<title>' + esc(cfg.presenterTitle) + '</title>' +
    '<style id="deck-fonts">' + fonts + '</style>' +
    '<style>' + PR_PAGE_CSS + '</style></head><body>' + body +
    '<script type="application/json" id="cfg">' + prJson(cfg) + '<\/script>' +
    '<script>(' + prPageBoot.toString() +
    ')(JSON.parse(document.getElementById("cfg").textContent));<\/script>' +
    '</body></html>';
}

/* Hooks: clock, messages and the period tick for the clock and problems. */
window.addEventListener('message', prOnMessage);
on('leave', () => prReadClock());
on('show', i => {
  if (!prInPractice && !prClock.started && i !== 0) prStartClock();
  tell();
});
on('change', tell);
on('ready', () => {
  tell();
  if (prWin && !prWin.closed && current >= 0) prSendTickTo(prWin);
});
setInterval(() => {
  if (prWin && prWin.closed) prWin = null;
  prReadClock();
  const sig = prProblemsSig();
  if (sig !== prProblemsSigLast) {
    prProblemsSigLast = sig;
    tell();
  }
  if (current >= 0 && prWin && !prWin.closed) prSendTickTo(prWin);
}, 400);
