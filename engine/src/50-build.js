/* Build the talk from the deck source: slide list L, slide elements els, live parts and timeline.
   Offers stage, L, MAIN, count, els, parts, timeline; custom KIT_PARTS override built-in parts here. */
const customParts = safely(-1, 'KIT_PARTS', () => window.KIT_PARTS || {});
if (customParts && typeof customParts === 'object' && !Array.isArray(customParts)) {
  safely(-1, 'KIT_PARTS', () => { Object.assign(PART, customParts); });
}

const stage = document.getElementById('stage');
if (!Array.isArray(D.sections)) D.sections = [];
const sections = D.sections;
const needsItems = type => type === 'points' || type === 'steps';
const slideCopy = (slide, k) => {
  const copy = {...(slide && typeof slide === 'object' ? slide : {}), k};
  if (needsItems(copy.type) && !Array.isArray(copy.items)) copy.items = [];
  return copy;
};
const handoverOf = section => {
  const s = section && typeof section === 'object' ? section : {};
  const line = s.handover_line != null && s.handover_line !== ''
    ? s.handover_line
    : (typeof s.handover === 'string' ? s.handover : '');
  return line == null ? '' : String(line);
};
const L = [];
sections.forEach((raw, k) => {
  const section = raw && typeof raw === 'object' ? raw : {};
  if (k && D.handover !== false) {
    L.push({
      type: 'section', title: section.title, speaker: section.speaker,
      k, auto: true, notes: handoverOf(sections[k - 1])
    });
  }
  const list = Array.isArray(section.slides) ? section.slides : [];
  list.forEach(slide => L.push(slideCopy(slide, k)));
});
const MAIN = L.length;
const backup = Array.isArray(D.backup) ? D.backup : [];
backup.forEach(slide => L.push(slideCopy(slide, -1)));
const count = L.filter((slide, i) => i < MAIN && !slide.auto).length;
let nextNumber = 0;
const seen = {};
L.forEach((slide, i) => {
  if (i < MAIN && !slide.auto) slide.n = ++nextNumber;
  slide.j = seen[slide.k] = (seen[slide.k] ?? -1) + 1;
});

const RESERVED_IDS = new Set([
  'note', 'tl', 'stage', 'deck-source', 'glow', 'nl-hatch', 'nl-mark', 'cr-hi',
  'turn-hint', 'panel', 'curtain', 'pr-start-root', 'pr-summary-root', 'pr-hud',
  'pr-clock', 'pr-state', 'pr-notes', 'sr-live', 'live-region'
]);
const SAFE_ID = /^[A-Za-z0-9][A-Za-z0-9_-]*$/;
const AUTO_ID = /^s\d+$/;
const unsafeId = raw => !raw || !SAFE_ID.test(raw) || RESERVED_IDS.has(raw)
  || AUTO_ID.test(raw) || raw.startsWith('chart-data-');
const explicitIds = new Set();
L.forEach(slide => {
  const raw = slide.id == null ? '' : String(slide.id);
  if (!unsafeId(raw)) explicitIds.add(raw);
});
const usedIds = new Set(RESERVED_IDS);
function elementId(slide, i) {
  const raw = slide.id == null ? '' : String(slide.id);
  if (!unsafeId(raw) && !usedIds.has(raw) && !usedIds.has(raw + '-h')) {
    usedIds.add(raw);
    usedIds.add(raw + '-h');
    return raw;
  }
  const base = 'slide-' + (i + 1);
  let id = base, n = 1;
  const clash = value => usedIds.has(value) || usedIds.has(value + '-h')
    || explicitIds.has(value) || explicitIds.has(value + '-h')
    || RESERVED_IDS.has(value) || AUTO_ID.test(value);
  while (clash(id)) id = base + '-' + (++n);
  usedIds.add(id);
  usedIds.add(id + '-h');
  return id;
}

setSafeDeck([], L);
const els = L.map((slide, i) => {
  const e = document.createElement('section');
  e.className =
    `slide t-${slide.type} ${slide.art && slide.type === 'statement' ? 'drawn ' : ''}${slide.class || ''}`;
  e.id = elementId(slide, i);
  e.dataset.i = i;
  try {
    e.setAttribute('aria-label', plain(slide.title || slide.question || slide.text || D.title));
  } catch (error) {
    recordProblem(i, 'title', error);
    e.setAttribute('aria-label', '');
  }
  if (stage) stage.append(e);
  return e;
});
setSafeDeck(els, L);

let styleGuarded = false;
function guardStyle() {
  if (styleGuarded || !ST || typeof ST !== 'object') return;
  styleGuarded = true;
  const fromArgs = args => {
    for (const arg of args) {
      if (typeof arg === 'number' && Number.isInteger(arg) && arg >= 0 && arg < L.length) {
        return arg;
      }
      if (arg && typeof arg === 'object' && arg.nodeType === 1) {
        if (arg.dataset && arg.dataset.i != null && arg.dataset.i !== '') return +arg.dataset.i;
        if (arg.closest) {
          const el = arg.closest('.slide');
          if (el && el.dataset.i != null) return +el.dataset.i;
        }
      }
      if (arg && typeof arg === 'object' && arg.nodeType == null) {
        const at = L.indexOf(arg);
        if (at >= 0) return at;
      }
    }
    return -1;
  };
  ['cover', 'section', 'mark', 'fit', 'each', 'enter'].forEach(name => {
    const orig = ST[name];
    if (typeof orig !== 'function') return;
    ST[name] = function(...args) {
      return safely(fromArgs(args), name, () => orig.apply(this, args));
    };
  });
  if (ST.art && typeof ST.art === 'object') {
    Object.keys(ST.art).forEach(name => {
      const orig = ST.art[name];
      if (typeof orig !== 'function') return;
      ST.art[name] = function(...args) {
        return safely(fromArgs([args[2]]), 'art', () => orig.apply(this, args));
      };
    });
  }
}
guardStyle();

const own = (obj, key) => obj && typeof key === 'string'
  && Object.prototype.hasOwnProperty.call(obj, key) ? obj[key] : undefined;

/* Style drawings and slider knobs are decoration: hide them from screen readers. */
function hideArt(root) {
  if (!root || !root.querySelectorAll) return;
  const boxes = root.matches && root.matches('.art,.va,.knb') ? [root]
    : $$('.art,.va,.knb', root);
  boxes.forEach(box => $$('svg', box).forEach(svg => {
    if (svg.hasAttribute('role') || svg.hasAttribute('aria-label') || $('title', svg)) return;
    svg.setAttribute('aria-hidden', 'true');
    svg.setAttribute('focusable', 'false');
  }));
}

els.forEach((e, i) => {
  const slide = L[i];
  const html = safely(i, 'slide', () => {
    const builder = own(T, slide.type);
    const build = typeof builder === 'function' ? builder : T.custom;
    return build(slide) + src(slide);
  });
  if (!isBroken(i)) {
    e.innerHTML = html == null ? '' : html;
    hideArt(e);
  }
});

const PART_METHODS = ['draw', 'reset', 'ready', 'intro', 'end', 'next', 'full', 'leave', 'nudge', 'key'];
function guardPart(i, part) {
  if (!part || typeof part !== 'object') return {};
  const wrapped = {};
  Object.keys(part).forEach(key => { wrapped[key] = part[key]; });
  PART_METHODS.forEach(name => {
    const orig = part[name];
    if (typeof orig !== 'function') return;
    wrapped[name] = (...args) => {
      if (isBroken(i)) {
        if (name === 'leave') return safely(i, name, () => orig.apply(wrapped, args));
        if (name === 'intro' && typeof args[args.length - 1] === 'function') {
          return args[args.length - 1]();
        }
        return name === 'next' || name === 'key' ? false : undefined;
      }
      const result = safely(i, name, () => orig.apply(wrapped, args));
      return (name === 'next' || name === 'key') && result
        && typeof result.then === 'function' ? false : result;
    };
  });
  return wrapped;
}

const rawParts = L.map((slide, i) => {
  if (isBroken(i)) return {};
  const made = safely(i, 'part', () => {
    const maker = own(PART, slide.type) || own(PART, slide.part);
    return typeof maker === 'function' ? maker(slide, els[i]) : {};
  });
  if (isBroken(i)) return {};
  if (made && typeof made.then === 'function') {
    safely(i, 'part', () => made);
    return {};
  }
  const guarded = safely(i, 'part', () => guardPart(i, made));
  return guarded || {};
});
const EMPTY_PART = Object.freeze({});
const parts = new Proxy(rawParts, {
  get(target, prop, receiver) {
    if (typeof prop === 'string' && /^-?\d+$/.test(prop) && !(prop in target)) return EMPTY_PART;
    return Reflect.get(target, prop, receiver);
  }
});

const timeline = document.createElement('nav');
timeline.id = 'tl';
timeline.setAttribute('aria-label', W.progress);
safely(-1, 'timeline', () => {
  timeline.innerHTML =
    `<div class="rail"><i class="fill"></i><i class="mark"></i></div><ol>` +
    sections.map((raw, k) => {
      const section = raw && typeof raw === 'object' ? raw : {};
      return `<li>${tx(section.short || section.title)}<span class="dots">` +
        L.filter((slide, i) => i < MAIN && slide.k === k && !slide.auto)
          .map(() => '<i></i>').join('') +
        `</span></li>`;
    }).join('') +
    `</ol><span class="cnt num"></span>`;
});
if (stage) stage.append(timeline);
