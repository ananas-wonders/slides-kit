/* Edit text and notes on the current slide and save a new HTML file.
   Uses openPanel/closePanel from 81-panel.js; offers KIT.source(). */

const edClone = value => JSON.parse(JSON.stringify(value));
const edStr = value => value == null ? '' : String(value);
const edLetter = i => {
  const letters = W.letters != null ? W.letters : 'ABCD';
  return Array.isArray(letters) ? String(letters[i] ?? '') : String(letters).charAt(i);
};
const edStateKey = () => JSON.stringify({d: D, f: F});
const edSlotFrom = (deck, slot) => {
  if (slot.kind === 'auto') return (deck.sections || [])[slot.k] || {};
  if (slot.kind === 'slide') {
    const sec = (deck.sections || [])[slot.k] || {};
    return (sec.slides || [])[slot.s] || {};
  }
  return (deck.backup || [])[slot.s] || {};
};

const edCapturePage = () => {
  const scripts = [];
  let node = document.currentScript;
  while (node && node !== document.body) {
    if (node.tagName === 'SCRIPT') scripts.unshift(node);
    if (node.id === 'deck-source') break;
    node = node.previousElementSibling;
  }
  if (!scripts.some(s => s.id === 'deck-source')) {
    scripts.length = 0;
    $$('body > script').forEach(s => scripts.push(s));
  }
  const base = ED_BASE_SOURCE || {};
  const customCss = typeof base.custom_css === 'string' ? base.custom_css.trim() : '';
  const headNodes = [];
  let seenEngineStyle = false;
  for (const child of document.head.childNodes) {
    if (child.nodeType === 8) {
      if (child.textContent.includes('licence notices')) {
        headNodes.push({kind: 'comment', text: child.textContent});
      }
      continue;
    }
    if (child.nodeType !== 1) continue;
    const tag = child.tagName.toLowerCase();
    if (tag === 'meta') {
      const name = child.getAttribute('name');
      if (child.hasAttribute('charset') || name === 'viewport' || name === 'generator') {
        headNodes.push({kind: 'html', html: child.outerHTML});
      }
    } else if (tag === 'title') {
      headNodes.push({kind: 'title'});
    } else if (tag === 'style') {
      if (seenEngineStyle) continue;
      const text = child.textContent || '';
      if (customCss && text.trim() === customCss) continue;
      const hasFonts = text.includes('@font-face');
      const hasEngine = text.includes('#stage') && text.includes('.slide');
      if (hasFonts || hasEngine) {
        if (hasEngine) seenEngineStyle = true;
        headNodes.push({kind: 'style', text});
      }
    } else if (tag === 'script') {
      const text = child.textContent || '';
      if (text.includes('window.KIT_LETTERS=')) {
        headNodes.push({kind: 'script', text});
      }
    }
  }
  const glow = document.getElementById('glow');
  const svg = glow ? glow.closest('svg') : $('body > svg');
  const attrs = el => el ? [...el.attributes].map(a => ({name: a.name, value: a.value})) : [];
  const styleClass = (stage.getAttribute('class') || '').split(/\s+/)
    .filter(name => name.startsWith('style-')).join(' ');
  const stageAttrs = [{name: 'id', value: stage.id || 'stage'}];
  if (styleClass) stageAttrs.push({name: 'class', value: styleClass});
  return {
    lang: document.documentElement.getAttribute('lang') || 'en',
    dir: document.documentElement.getAttribute('dir') || 'ltr',
    headNodes,
    svg: svg ? svg.outerHTML : '',
    stageAttrs,
    scripts: scripts.map(s => ({
      id: s.id || '', attrs: attrs(s), text: s.textContent || ''
    }))
  };
};

const ED_BASE_SOURCE = (() => {
  try {
    if (KIT && typeof KIT.source === 'function') {
      const base = KIT.source();
      if (base && typeof base === 'object') return base;
    }
  } catch (_) {}
  return edClone(SRC);
})();
const ED_PAGE = edCapturePage();
const ED_SLOTS = [];
D.sections.forEach((section, k) => {
  if (k && D.handover !== false) ED_SLOTS.push({kind: 'auto', k});
  (section.slides || []).forEach((slide, s) => ED_SLOTS.push({kind: 'slide', k, s}));
});
(D.backup || []).forEach((slide, s) => ED_SLOTS.push({kind: 'backup', s}));
let ED_ORIG_D = null, ED_ORIG_F = null;
let edUndo = [], edRedo = [], edLastGroup = null, edLastAt = 0;
let edSavedKey = null, edStatus = '', edFactId = null, edFields = [], edNotesShown = false;
const edFontCache = new Map();

function edEnsureInit() {
  if (ED_ORIG_D) return;
  ED_ORIG_D = edClone(D);
  ED_ORIG_F = edClone(F || {});
  edSavedKey = edStateKey();
}
let edCanvas = null, edFontStack = null, edFallback = null;

function edRestoreAssets(value, assets) {
  if (!Array.isArray(assets) || !assets.length) return value;
  let text = JSON.stringify(value);
  const inner = item => JSON.stringify(item).slice(1, -1);
  assets.forEach(asset => {
    if (!asset || typeof asset.data !== 'string' || typeof asset.path !== 'string') return;
    text = text.split(inner(asset.data)).join(inner(asset.path));
  });
  return JSON.parse(text);
}

function edDeckForSource() {
  const base = ED_BASE_SOURCE || {};
  let deck = edRestoreAssets(edClone(D), base.assets);
  const baseDeck = base.deck && typeof base.deck === 'object' ? base.deck : {};
  if (Object.prototype.hasOwnProperty.call(deck, 'plan') &&
      !Object.prototype.hasOwnProperty.call(baseDeck, 'plan')) delete deck.plan;
  if (Object.prototype.hasOwnProperty.call(deck, 'brand')) {
    if (Object.prototype.hasOwnProperty.call(baseDeck, 'brand')) {
      deck.brand = edClone(baseDeck.brand);
    } else {
      delete deck.brand;
    }
  }
  return deck;
}

function edFactsForSource() {
  const base = ED_BASE_SOURCE || {};
  return edRestoreAssets(edClone(F || {}), base.assets);
}

const edSourceObject = () => {
  const base = ED_BASE_SOURCE || {};
  const out = Object.assign({}, base);
  if (!('kit' in out) && 'kit' in SRC) out.kit = SRC.kit;
  if (!('custom_js' in out)) out.custom_js = SRC.custom_js || '';
  if (!('custom_css' in out)) out.custom_css = SRC.custom_css || '';
  out.deck = edDeckForSource();
  out.facts = edFactsForSource();
  return out;
};
KIT.source = () => edSourceObject();
const edSourceText = () =>
  JSON.stringify(edSourceObject()).replace(/</g, '\\u003c');

function edGuardScript(text) {
  return String(text).replace(/<\/script/gi, '<\\/script');
}

const ED_SCRIPT_END = '</scr' + 'ipt>';

function edPageHtml() {
  const attrs = list => list.map(a => ` ${a.name}="${esc(a.value)}"`).join('');
  const scripts = ED_PAGE.scripts.map(s => {
    const text = s.id === 'deck-source' ? edSourceText() : edGuardScript(s.text);
    const attrsText = s.attrs.map(a => ` ${a.name}="${esc(a.value)}"`).join('');
    return `<script${attrsText}>${text}${ED_SCRIPT_END}\n`;
  }).join('');
  const title = esc(edStr(fill(D.title)).replace(/\*\*/g, '')).replace(/\n/g, ' ');
  const head = ED_PAGE.headNodes.map(node => {
    if (node.kind === 'title') return `<title>${title}</title>\n`;
    if (node.kind === 'comment') return ['<', '!--', node.text, '--', '>', '\n'].join('');
    if (node.kind === 'style') return `<style>${node.text}</style>\n`;
    if (node.kind === 'script') {
      return `<script>${edGuardScript(node.text)}${ED_SCRIPT_END}\n`;
    }
    return `${node.html}\n`;
  }).join('') || ('<meta charset="utf-8"><meta name="viewport" '
    + `content="width=device-width, initial-scale=1"><title>${title}</title>\n`);
  return '<!DOCTYPE html>\n'
    + `<html lang="${esc(ED_PAGE.lang)}" dir="${esc(ED_PAGE.dir)}"><head>${head}</head><body>\n`
    + `${ED_PAGE.svg}\n<main${attrs(ED_PAGE.stageAttrs)}></main>\n`
    + `${scripts}</body></html>`;
}

const edEditingOn = () => {
  if (KIT.shared) return false;
  const lists = [];
  (D.sections || []).forEach(sec => (sec.slides || []).forEach(slide => lists.push(slide)));
  (D.backup || []).forEach(slide => lists.push(slide));
  return lists.some(slide =>
    slide && typeof slide.notes === 'string' && slide.notes.trim() !== '');
};

const edSlideName = index => {
  const slide = L[index];
  if (!slide) return '';
  const title = plain(slide.title || slide.question || slide.text || '').trim();
  const short = title.length > 42 ? title.slice(0, 42) + '...' : title;
  const tail = short ? ': ' + short : '';
  if (slide.auto) return W.announceSection + tail;
  if (index >= MAIN) {
    return wordFill(W.practiceBackupSlide, {n: localDigits(index - MAIN + 1)}) + tail;
  }
  return wordFill(W.readSlide, {n: localDigits(slide.n || index + 1)}) + tail;
};

function edFactShown(id) {
  const fact = F[id] || {};
  const value = fact.show ?? fact.value;
  return value == null || String(value) === '' ? id : String(value);
}

function edRichHtml(value) {
  const chip = id => {
    const shown = edFactShown(id);
    return `<span class="edit-fact-tag" contenteditable="false" role="button" tabindex="0" `
      + `data-fact="${esc(id)}" title="${esc(W.editFactTag)}" `
      + `aria-label="${esc(wordFill(W.editFactTagValue, {value: shown}))}">`
      + `${esc(shown)}</span>`;
  };
  let out = '', last = 0;
  String(value).replace(/\{\{([\w-]+)\}\}/g, (match, id, offset) => {
    out += esc(String(value).slice(last, offset)) + chip(id);
    last = offset + match.length;
    return '';
  });
  return out + esc(String(value).slice(last));
}

function edText(obj, key, label, prop) {
  return {
    key, label,
    value: () => edStr(obj[prop]),
    set: value => { obj[prop] = value; return true; }
  };
}

function edAddText(out, key, label, obj, prop) {
  out.push(edText(obj, key, label, prop));
}

function edAddValue(out, key, label, obj, prop, shownProp) {
  out.push({
    key, label,
    value: () => edStr(obj[prop]),
    set: raw => {
      const text = edStr(raw).trim();
      if (!text) return false;
      const fact = /^\{\{[\w-]+\}\}$/.test(text);
      let number = null;
      if (!fact) {
        number = readNumber(text);
      }
      if (!fact && (number == null || !Number.isFinite(number))) return false;
      obj[prop] = fact ? text : number;
      if (shownProp && obj[shownProp] != null) obj[shownProp] = text;
      return true;
    }
  });
}

function edAddTail(out, slide) {
  edAddText(out, 'notes', W.readNotes, slide, 'notes');
  edAddText(out, 'source', W.editSource, slide, 'source');
}

function edAddNames(out, deck) {
  (deck.names || []).forEach((name, i) => {
    edAddText(out, `name.${i}`,
      wordFill(W.editName, {n: localDigits(i + 1)}), deck.names, i);
  });
}

function edFieldsFor(slot, deck) {
  const source = edSlotFrom(deck, slot);
  const out = [];
  const num = n => localDigits(n);
  if (slot.kind === 'auto') {
    edAddText(out, 'title', W.editTitle, source, 'title');
    edAddText(out, 'speaker', W.editSpeaker, source, 'speaker');
    const previous = (deck.sections || [])[slot.k - 1] || {};
    const noteKey = previous.handover_line ? 'handover_line'
      : (previous.handover ? 'handover' : 'handover_line');
    edAddText(out, 'notes', W.readNotes, previous, noteKey);
    return out;
  }
  const slide = source;
  const type = slide.type || 'custom';
  if (type === 'cover') {
    const titleObj = slide.title ? slide : deck;
    edAddText(out, 'title', W.editTitle, titleObj, 'title');
    const subObj = slide.subtitle ? slide : deck;
    edAddText(out, 'subtitle', W.editSubtitle, subObj, 'subtitle');
    if (slide.left) edAddText(out, 'event', W.editEvent, slide, 'left');
    else edAddText(out, 'event', W.editEvent, deck, 'event');
    edAddText(out, 'right', RTL ? (W.editTopLeft || 'Top left') : W.editTopRight,
      slide, 'right');
    edAddNames(out, deck);
  } else if (type === 'section') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'speaker', W.editSpeaker, slide, 'speaker');
  } else if (type === 'statement') {
    const mainKey = slide.text == null && slide.title != null ? 'title' : 'text';
    edAddText(out, 'main', W.editText, slide, mainKey);
    edAddText(out, 'sub', W.editSubline, slide, 'sub');
  } else if (type === 'points') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    (slide.items || []).forEach((item, i) => {
      edAddText(out, `item.${i}.head`,
        wordFill(W.editPointHead, {n: num(i + 1)}), item, 'head');
      edAddText(out, `item.${i}.text`,
        wordFill(W.editPointText, {n: num(i + 1)}), item, 'text');
    });
  } else if (type === 'number') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'number', W.editNumber, slide, 'number');
    edAddText(out, 'unit', W.editUnit, slide, 'unit');
    edAddText(out, 'text', W.editText, slide, 'text');
  } else if (type === 'compare') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    [[W.editSideA, 'a'], [W.editSideB, 'b']].forEach(([label, which]) => {
      const side = slide[which] || {};
      edAddText(out, `${which}.head`, wordFill(W.editSideHead, {side: label}), side, 'head');
      edAddText(out, `${which}.value`,
        wordFill(W.editSideValue, {side: label}), side, 'value');
      edAddText(out, `${which}.unit`, wordFill(W.editSideUnit, {side: label}), side, 'unit');
      edAddText(out, `${which}.text`, wordFill(W.editSideText, {side: label}), side, 'text');
    });
    edAddText(out, 'verdict', W.editVerdict, slide, 'verdict');
  } else if (type === 'chart') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'caption', W.editCaption, slide, 'caption');
    edAddText(out, 'say', W.editChartText, slide, 'say');
    edAddText(out, 'unit', W.editUnit, slide, 'unit');
    (slide.data || []).forEach((row, i) => {
      edAddText(out, `data.${i}.label`,
        wordFill(W.editBarLabel, {n: num(i + 1)}), row, 'label');
      edAddValue(out, `data.${i}.value`,
        wordFill(W.editBarValue, {n: num(i + 1)}), row, 'value', 'show');
    });
    (slide.series || []).forEach((series, i) => {
      edAddText(out, `series.${i}.name`,
        wordFill(W.editSeriesName, {n: num(i + 1)}), series, 'name');
      (series.points || []).forEach((point, p) => {
        const vars = {n: num(i + 1), p: num(p + 1)};
        edAddValue(out, `series.${i}.point.${p}.label`,
          wordFill(W.editPointLabel, vars), point, 0, null);
        edAddValue(out, `series.${i}.point.${p}.value`,
          wordFill(W.editPointValue, vars), point, 1, null);
      });
    });
    if (slide.series) edAddText(out, 'xunit', W.editXUnit, slide, 'xunit');
    (slide.keys || []).forEach((key, i) => {
      edAddText(out, `key.${i}`, wordFill(W.editKeyLabel, {n: num(i + 1)}), slide.keys, i);
    });
    if (slide.target && typeof slide.target === 'object') {
      edAddValue(out, 'target.value', W.editTargetValue,
        slide.target, 'value', null);
      edAddText(out, 'target.label', W.editTargetLabel, slide.target, 'label');
    }
  } else if (type === 'explore') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'caption', W.editCaption, slide, 'caption');
    edAddText(out, 'say', W.editChartText, slide, 'say');
    const x = slide.x || {};
    edAddText(out, 'x.label', W.editSliderLabel, x, 'label');
    if (x.unit != null) edAddText(out, 'x.unit', W.editSliderUnit, x, 'unit');
    (slide.series || []).forEach((series, i) => {
      edAddText(out, `series.${i}.name`,
        wordFill(W.editSeriesName, {n: num(i + 1)}), series, 'name');
    });
  } else if (type === 'quiz') {
    edAddText(out, 'question', W.editQuestion, slide, 'question');
    (slide.options || []).forEach((option, i) => {
      const label = wordFill(W.editOptionLetter, {letter: edLetter(i)});
      if (option && typeof option === 'object') {
        edAddText(out, `option.${i}`, label, option, 'head');
      } else {
        edAddText(out, `option.${i}`, label, slide.options, i);
      }
    });
    edAddText(out, 'why', W.editExplanation, slide, 'why');
  } else if (type === 'vote') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    (slide.options || []).forEach((option, i) => {
      const label = wordFill(W.editOptionNumber, {n: num(i + 1)});
      if (option && typeof option === 'object') {
        edAddText(out, `option.${i}`, label, option, 'head');
      } else {
        edAddText(out, `option.${i}`, label, slide.options, i);
      }
    });
    edAddText(out, 'verdict', W.editResultLine, slide, 'verdict');
  } else if (type === 'steps') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    (slide.items || []).forEach((item, i) => {
      const n = num(i + 1);
      edAddText(out, `item.${i}.when`, wordFill(W.editStepWhen, {n}), item, 'when');
      edAddText(out, `item.${i}.head`, wordFill(W.editStepHead, {n}), item, 'head');
      edAddText(out, `item.${i}.text`, wordFill(W.editStepText, {n}), item, 'text');
    });
  } else if (type === 'picture') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'say', W.editPictureText, slide, 'say');
    if (slide.image_alt != null) {
      edAddText(out, 'image_alt', W.editPictureAlt, slide, 'image_alt');
    }
  } else if (type === 'thanks') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'text', W.editText, slide, 'text');
    edAddText(out, 'event', W.editEvent, deck, 'event');
    edAddNames(out, deck);
  } else if (type === 'custom') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
  } else if (type === 'table') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    (slide.columns || []).forEach((column, i) => {
      edAddText(out, `column.${i}`, wordFill(W.editColumn, {n: num(i + 1)}),
        slide.columns, i);
    });
    (slide.rows || []).forEach((row, r) => {
      (row || []).forEach((cell, c) => {
        edAddText(out, `row.${r}.${c}`, wordFill(W.editRowColumn,
          {r: num(r + 1), c: num(c + 1)}), row, c);
      });
    });
  } else if (type === 'quote') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'text', W.editQuote, slide, 'text');
    edAddText(out, 'who', W.editWho, slide, 'who');
    edAddText(out, 'role', W.editRole, slide, 'role');
    if (slide.image_alt != null) {
      edAddText(out, 'image_alt', W.editPictureAlt, slide, 'image_alt');
    }
  } else if (type === 'break') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'text', W.editText, slide, 'text');
    edAddValue(out, 'minutes', W.editMinutes, slide, 'minutes', null);
  } else if (type === 'code') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    edAddText(out, 'code', W.editCode, slide, 'code');
  } else if (type === 'callouts') {
    edAddText(out, 'title', W.editTitle, slide, 'title');
    if (slide.image_alt != null) {
      edAddText(out, 'image_alt', W.editPictureAlt, slide, 'image_alt');
    }
    (slide.items || []).forEach((item, i) => {
      edAddText(out, `item.${i}.text`,
        wordFill(W.editCalloutText, {n: num(i + 1)}), item, 'text');
    });
  } else {
    edAddText(out, 'title', W.editTitle, slide, 'title');
  }
  if (slide.image_alt != null && !out.some(field => field.key === 'image_alt')) {
    edAddText(out, 'image_alt', W.editPictureAlt, slide, 'image_alt');
  }
  edAddTail(out, slide);
  return out;
}

function edSlotData(deck, slot) {
  const source = edSlotFrom(deck, slot);
  if (slot.kind !== 'auto') return source;
  const previous = (deck.sections || [])[slot.k - 1];
  return {title: source.title, speaker: source.speaker,
    notes: handoverOf(previous)};
}

function edDeckFieldsFor(type) {
  if (type === 'cover') return [D.title, D.subtitle, D.event, D.names];
  if (type === 'thanks') return [D.event, D.names, D.words && D.words.thanks];
  return [];
}

function edFactSlides(id) {
  const token = '{{' + id + '}}';
  const found = [];
  ED_SLOTS.forEach((slot, i) => {
    let hit = JSON.stringify(edSlotData(D, slot) || {}).includes(token);
    if (!hit) {
      const deckText = JSON.stringify(edDeckFieldsFor(L[i].type));
      hit = deckText.includes(token);
    }
    if (hit) found.push(i);
  });
  return found;
}

function edFactHtml(id) {
  const fact = F[id] || {};
  const shown = fact.show ?? fact.value ?? '';
  const slides = edFactSlides(id);
  const list = slides.length
    ? '<ul class="edit-fact-slides">' + slides.map(i =>
      `<li><button type="button" class="edit-slide-link" data-goto="${i}">`
      + `${esc(edSlideName(i))}</button></li>`).join('') + '</ul>'
    : `<p class="edit-hint">${esc(W.editFactNoSlides)}</p>`;
  return `<h3>${esc(wordFill(W.editFactTitle, {id}))}</h3>`
    + `<p class="edit-hint">${esc(W.editFactHint)}</p>`
    + `<label class="edit-label" for="edit-fact-show">${esc(W.editFactShow)}</label>`
    + `<input id="edit-fact-show" class="edit-fact-input" type="text" `
    + `data-fact="${esc(id)}" value="${esc(String(shown))}" dir="auto" autocomplete="off">`
    + `<p class="edit-label">${esc(W.editFactUsed)}</p>` + list;
}

function edChangesHtml() {
  edEnsureInit();
  const items = [];
  ED_SLOTS.forEach((slot, i) => {
    const current = edFieldsFor(slot, D);
    const original = edFieldsFor(slot, ED_ORIG_D);
    const byKey = new Map(original.map(field => [field.key, field]));
    current.forEach(field => {
      const before = byKey.get(field.key);
      const now = String(field.value());
      const was = before ? String(before.value()) : '';
      if (now !== was) {
        const preview = now.replace(/\n/g, ' ').trim();
        const short = preview.length > 48 ? preview.slice(0, 48) + '...' : preview;
        items.push(wordFill(W.editSlideChange,
          {slide: edSlideName(i), label: field.label, text: short}));
      }
    });
  });
  const ids = new Set([...Object.keys(ED_ORIG_F || {}), ...Object.keys(F || {})]);
  ids.forEach(id => {
    const was = (ED_ORIG_F || {})[id] || {};
    const now = (F || {})[id] || {};
    if (JSON.stringify(was.show ?? null) !== JSON.stringify(now.show ?? null)) {
      const preview = edStr(now.show ?? '').replace(/\n/g, ' ').trim();
      const short = preview.length > 48 ? preview.slice(0, 48) + '...' : preview;
      items.push(wordFill(W.editFactChange, {id, text: short}));
    }
  });
  if (!items.length) return `<p class="edit-none">${esc(W.editNoChanges)}</p>`;
  return '<ul>' + items.map(item => `<li>${esc(item)}</li>`).join('') + '</ul>';
}

function edHasGlyph(ch) {
  if (edFontCache.has(ch)) return edFontCache.get(ch);
  if (window.KIT_LETTERS && typeof window.KIT_LETTERS === 'object') {
    const present = Object.values(window.KIT_LETTERS)
      .some(list => typeof list === 'string' && list.includes(ch));
    edFontCache.set(ch, present);
    return present;
  }
  if (!edCanvas) {
    edCanvas = document.createElement('canvas');
    edCanvas.width = 80;
    edCanvas.height = 80;
    const family = els[0] ? getComputedStyle(els[0]).fontFamily : '';
    edFontStack = family || 'sans-serif';
    const parts = edFontStack.split(',');
    let last = (parts[parts.length - 1] || '').trim().replace(/^["']|["']$/g, '');
    last = last.toLowerCase();
    edFallback = /^(serif|sans-serif|monospace|system-ui|cursive|fantasy)$/.test(last)
      ? last : 'sans-serif';
  }
  const ctx = edCanvas.getContext('2d', {willReadFrequently: true});
  const draw = font => {
    ctx.clearRect(0, 0, 80, 80);
    ctx.font = font;
    ctx.fillStyle = '#000';
    ctx.textBaseline = 'alphabetic';
    ctx.fillText(ch, 8, 62);
    return ctx.getImageData(0, 0, 80, 80).data;
  };
  const a = draw('40px ' + edFontStack);
  const b = draw('40px ' + edFallback);
  let present = false;
  for (let i = 0; i < a.length; i++) {
    if (Math.abs(a[i] - b[i]) > 12) { present = true; break; }
  }
  edFontCache.set(ch, present);
  return present;
}

const ED_RAW_KEYS = new Set(['image', 'logo', 'logo_dark', 'html', 'custom_js',
  'custom_css', 'expr', 'code', 'art', 'icon', 'part']);

function edMissingLetters() {
  const missing = new Set();
  const letter = /\p{L}/u;
  const visit = (value, key) => {
    if (typeof value === 'string') {
      if (key && ED_RAW_KEYS.has(key)) return;
      if (value.startsWith('data:') || value.includes(';base64,')) return;
      for (const ch of value) {
        if (ch.codePointAt(0) <= 126) continue;
        if (!letter.test(ch)) continue;
        if (!edHasGlyph(ch)) missing.add(ch);
      }
    } else if (Array.isArray(value)) {
      value.forEach(item => visit(item, key));
    } else if (value && typeof value === 'object') {
      Object.keys(value).forEach(name => visit(value[name], name));
    }
  };
  visit(D, '');
  visit(F, '');
  return [...missing].sort();
}

function edWarningText() {
  const missing = edMissingLetters();
  if (!missing.length) return '';
  const list = missing.join(' ');
  const short = list.length > 48 ? list.slice(0, 48) + '...' : list;
  return wordFill(W.editWarning, {letters: short});
}

function edPanelHtml() {
  if (current < 0 || !L[current]) return '';
  const slot = ED_SLOTS[current];
  if (!slot) return '';
  edFields = edFieldsFor(slot, D);
  const fieldsHtml = edFields.map((field, index) => {
    const value = edStr(field.value());
    const notes = field.key === 'notes' ? ' edit-notes-field' : '';
    const hidden = notes && !edNotesShown ? ' hidden' : '';
    return `<div class="edit-field${notes}" data-field-wrap="${index}"${hidden}>`
      + `<div class="edit-label" id="edit-l-${index}">${esc(field.label)}</div>`
      + `<div class="edit-text" contenteditable="true" role="textbox" `
      + `aria-label="${esc(field.label)}" aria-labelledby="edit-l-${index}" `
      + `data-field="${index}" dir="auto" spellcheck="true">`
      + `${edRichHtml(value)}</div></div>`;
  }).join('');
  const factHtml = edFactId ? edFactHtml(edFactId) : '';
  const warn = edWarningText();
  const notesWord = edNotesShown ? W.editHideNotes : W.editShowNotes;
  return '<div class="edit-panel">'
    + '<header class="panel-head edit-head"><div>'
    + `<h2>${esc(W.edit)}</h2>`
    + `<p class="panel-sub edit-slide-name">${esc(edSlideName(current))}</p></div>`
    + `<button type="button" class="panel-close" data-close ` +
      `aria-label="${esc(W.editClose)}">×</button>`
    + '</header>'
    + '<div class="edit-tools">'
    + `<button type="button" class="edit-btn" data-act="undo"`
    + `${edUndo.length ? '' : ' disabled'}>${esc(W.editUndo)}</button>`
    + `<button type="button" class="edit-btn" data-act="redo"`
    + `${edRedo.length ? '' : ' disabled'}>${esc(W.editRedo)}</button>`
    + `<button type="button" class="edit-btn" data-act="reset">${esc(W.editReset)}</button>`
    + `<button type="button" class="edit-btn edit-primary" data-act="save">` +
      `${esc(W.editSave)}</button>`
    + `<button type="button" class="edit-btn edit-notes-toggle" data-act="notes" ` +
      `aria-expanded="${edNotesShown ? 'true' : 'false'}">${esc(notesWord)}</button>`
    + `<span class="edit-dot" title="${esc(W.editUnsaved)}" ` +
      `aria-label="${esc(W.editUnsaved)}"${edDirty() ? '' : ' hidden'}></span>`
    + '</div>'
    + `<p class="edit-status" role="status" aria-live="polite">${esc(edStatus)}</p>`
    + `<p class="edit-warning" role="status" aria-live="polite">${esc(warn)}</p>`
    + `<p class="edit-legend">${esc(W.editLegend)}</p>`
    + `<div class="edit-fields">${fieldsHtml}</div>`
    + `<section class="edit-fact-editor"${edFactId ? ` data-fact-editor="${esc(edFactId)}"` : ' hidden'}>`
    + `${factHtml}</section>`
    + `<section class="edit-changes"><h3>${esc(W.editChanges)}</h3>`
    + `<div class="edit-changes-body">${edChangesHtml()}</div></section>`
    + '</div>';
}

function edDirty() {
  edEnsureInit();
  return edStateKey() !== edSavedKey;
}

function edUpdateChips(root) {
  $$('.edit-fact-tag', root).forEach(chip => {
    const id = chip.dataset.fact;
    const shown = edFactShown(id);
    chip.textContent = shown;
    chip.setAttribute('aria-label', wordFill(W.editFactTagValue, {value: shown}));
  });
}

function edUpdateChrome() {
  const panel = document.getElementById('panel');
  if (!panel || !isPanel('edit')) return;
  const root = panel.querySelector('.edit-panel');
  if (!root) return;
  const nameEl = root.querySelector('.edit-slide-name');
  if (nameEl) nameEl.textContent = edSlideName(current);
  const dot = root.querySelector('.edit-dot');
  if (dot) dot.hidden = !edDirty();
  const undo = root.querySelector('[data-act="undo"]');
  if (undo) undo.disabled = !edUndo.length;
  const redo = root.querySelector('[data-act="redo"]');
  if (redo) redo.disabled = !edRedo.length;
  const status = root.querySelector('.edit-status');
  if (status) status.textContent = edStatus;
  const warning = root.querySelector('.edit-warning');
  if (warning) warning.textContent = edWarningText();
  const changes = root.querySelector('.edit-changes-body');
  if (changes) changes.innerHTML = edChangesHtml();
  edUpdateChips(root);
}


function edUpdateL(index) {
  const slot = ED_SLOTS[index], old = L[index], source = edSlotFrom(D, slot);
  let fresh;
  if (slot.kind === 'auto') {
    const previous = (D.sections || [])[slot.k - 1];
    fresh = {
      type: 'section', title: source.title, speaker: source.speaker,
      k: slot.k, auto: true, notes: handoverOf(previous)
    };
  } else {
    fresh = Object.assign({}, source, {k: old.k});
    if ((fresh.type === 'points' || fresh.type === 'steps') && !Array.isArray(fresh.items)) {
      fresh.items = [];
    }
  }
  ['k', 'j', 'n'].forEach(prop => {
    if (old && old[prop] !== undefined) fresh[prop] = old[prop];
  });
  L[index] = fresh;
}

function edLayoutOne(index) {
  const slide = L[index], el = els[index];
  if (ST.each) safely(index, 'layout', () => ST.each(el, slide, index, L));
  $$('[data-fit]', el).forEach(node => safely(index, 'fit', () => fit(node)));
  safely(index, 'sizes', () => sizes(el));
  if (/cover|thanks/.test(slide.type)) safely(index, 'apart', () => apart(el));
  if (parts[index] && parts[index].draw) safely(index, 'draw', () => parts[index].draw());
}

function edRenderSlide(index) {
  const slide = L[index], el = els[index];
  const wasRev = el.classList.contains('rev');
  const wasOn = el.classList.contains('on');
  safely(index, 'render', () => {
    el.innerHTML = (T[slide.type] || T.custom)(slide) + src(slide);
    hideArt(el);
  });
  el.setAttribute('aria-label',
    plain(slide.title || slide.question || slide.text || D.title));
  const part = safely(index, 'part', () => PART[slide.type]
    ? PART[slide.type](slide, el)
    : (slide.part && PART[slide.part] ? PART[slide.part](slide, el) : {})) || {};
  parts[index] = part;
  if (part.reset) safely(index, 'reset', () => part.reset());
  if (index === current && wasRev && part.next) safely(index, 'next', () => part.next());
  edLayoutOne(index);
  if (index === current) {
    if (playing) revealUpTo(Math.min(step, maxStep));
    else {
      revealUpTo(maxStep);
      if (part.end) safely(index, 'end', () => part.end());
    }
    if (wasOn) el.classList.add('on');
    changed(true);
  }
}

function edRenderTimeline() {
  if (!timeline) return;
  timeline.innerHTML =
    '<div class="rail"><i class="fill"></i><i class="mark"></i></div><ol>'
    + D.sections.map((section, k) =>
      `<li>${tx(section.short || section.title)}<span class="dots">`
      + L.filter((slide, i) => i < MAIN && slide.k === k && !slide.auto)
        .map(() => '<i></i>').join('')
      + '</span></li>').join('')
    + '</ol><span class="cnt num"></span>';
  progress();
}

function edRefresh(beforeStr, opts = {}) {
  let before;
  try { before = JSON.parse(beforeStr); } catch (_) { before = {d: {}, f: {}}; }
  const beforeD = before.d || {}, beforeF = before.f || {};
  const changedFacts = new Set();
  const factIds = new Set([...Object.keys(beforeF), ...Object.keys(F || {})]);
  factIds.forEach(id => {
    if (JSON.stringify(beforeF[id]) !== JSON.stringify(F[id])) changedFacts.add(id);
  });
  const deckKeys = ['title', 'subtitle', 'event', 'names', 'words'];
  const deckChanged = deckKeys.some(k =>
    JSON.stringify(beforeD[k]) !== JSON.stringify(D[k]));
  const marked = new Set();
  ED_SLOTS.forEach((slot, i) => {
    const oldSource = edSlotData(beforeD, slot);
    const newSource = edSlotData(D, slot);
    if (JSON.stringify(oldSource) !== JSON.stringify(newSource)) marked.add(i);
    if (changedFacts.size) {
      let text = JSON.stringify(newSource || {});
      if (L[i].type === 'cover' || L[i].type === 'thanks') {
        text += JSON.stringify(edDeckFieldsFor(L[i].type));
      }
      let hit = false;
      changedFacts.forEach(id => { if (text.includes('{{' + id + '}}')) hit = true; });
      if (hit) marked.add(i);
    }
  });
  if (deckChanged) {
    ED_SLOTS.forEach((slot, i) => {
      if (L[i].type === 'cover' || L[i].type === 'thanks') marked.add(i);
    });
  }
  const secBefore = (beforeD.sections || []).map(s => [s.title, s.short, s.speaker]);
  const secNow = (D.sections || []).map(s => [s.title, s.short, s.speaker]);
  const timelineChanged = JSON.stringify(secBefore) !== JSON.stringify(secNow);
  marked.forEach(i => { edUpdateL(i); edRenderSlide(i); });
  if (timelineChanged || changedFacts.size) edRenderTimeline();
  if ((deckChanged || changedFacts.size) && D.title !== undefined) {
    document.title = edStr(fill(D.title)).replace(/\*\*/g, '').replace(/\n/g, ' ');
  }
  if (opts.rebuildFields) {
    if (isPanel('edit')) {
      openPanel('edit', edPanelHtml());
    }
  } else edUpdateChrome();
}

function edPushUndo(before, group) {
  const now = Date.now();
  if (group != null && group === edLastGroup && now - edLastAt < 700) {
    edLastAt = now;
    return;
  }
  edUndo.push(before);
  if (edUndo.length > 100) edUndo.shift();
  edRedo.length = 0;
  edLastGroup = group;
  edLastAt = now;
}

function edFinish(before, group, opts) {
  const after = edStateKey();
  if (after === before) return false;
  edPushUndo(before, group);
  edStatus = '';
  edRefresh(before, opts || {rebuildFields: false});
  return true;
}

function edCommit(before, group, fn, opts) {
  if (fn() === false) return false;
  return edFinish(before, group, opts);
}

function edRestore(key) {
  const snap = JSON.parse(key);
  const replace = (target, next) => {
    Object.keys(target).forEach(k => { delete target[k]; });
    Object.assign(target, next);
  };
  replace(D, snap.d || {});
  replace(F, snap.f || {});
  SRC.deck = D;
  SRC.facts = F;
}

function edUndoNow() {
  if (!edUndo.length) return;
  const now = edStateKey();
  const previous = edUndo.pop();
  edRedo.push(now);
  edRestore(previous);
  edLastGroup = null;
  edStatus = '';
  edRefresh(now, {rebuildFields: true});
}

function edRedoNow() {
  if (!edRedo.length) return;
  const now = edStateKey();
  const next = edRedo.pop();
  edUndo.push(now);
  edRestore(next);
  edLastGroup = null;
  edStatus = '';
  edRefresh(now, {rebuildFields: true});
}

function edResetSlide() {
  edEnsureInit();
  const slot = ED_SLOTS[current];
  if (!slot) return;
  const before = edStateKey();
  const original = edSlotFrom(ED_ORIG_D, slot);
  if (slot.kind === 'auto') {
    const section = D.sections[slot.k];
    ['title', 'speaker'].forEach(prop => {
      if (prop in original) section[prop] = original[prop];
      else delete section[prop];
    });
    const previous = D.sections[slot.k - 1];
    const previousOriginal = (ED_ORIG_D.sections || [])[slot.k - 1] || {};
    ['handover_line', 'handover'].forEach(prop => {
      if (prop in previousOriginal) previous[prop] = previousOriginal[prop];
      else delete previous[prop];
    });
  } else {
    const copy = edClone(original);
    if (slot.kind === 'slide') D.sections[slot.k].slides[slot.s] = copy;
    else D.backup[slot.s] = copy;
    const originalFields = edFieldsFor(slot, ED_ORIG_D);
    const byKey = new Map(originalFields.map(field => [field.key, field]));
    edFieldsFor(slot, D).forEach(field => {
      const was = byKey.get(field.key);
      if (was && String(field.value()) !== String(was.value())) field.set(was.value());
    });
  }
  edFinish(before, null, {rebuildFields: true});
}

function edFileName() {
  let base = '';
  try { base = decodeURIComponent(location.pathname.split('/').pop() || ''); }
  catch (_) { base = location.pathname.split('/').pop() || ''; }
  base = base.replace(/\.html?$/i, '') || 'deck';
  return base + '-edited.html';
}

function edDownload(html, name) {
  const blob = new Blob([html], {type: 'text/html;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.rel = 'noopener';
  link.style.display = 'none';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

function edMarkSaved(name) {
  edSavedKey = edStateKey();
  edStatus = wordFill(W.editSaved, {name});
  edUpdateChrome();
}

async function edSavePicker(html, name) {
  try {
    const handle = await window.showSaveFilePicker({
      suggestedName: name,
      types: [{description: W.editHtmlFile, accept: {'text/html': ['.html']}}]
    });
    const writable = await handle.createWritable();
    await writable.write(html);
    await writable.close();
    edMarkSaved(handle.name || name);
  } catch (error) {
    if (error && (error.name === 'AbortError' || error.name === 'NotAllowedError')) {
      edStatus = W.editCancelled;
      edUpdateChrome();
      return;
    }
    edDownload(html, name);
    edMarkSaved(name);
  }
}

function edSave() {
  edEnsureInit();
  if (current < 0 || !L[current]) return;
  const html = edPageHtml();
  const name = edFileName();
  if (location.protocol !== 'file:' && typeof window.showSaveFilePicker === 'function') {
    edSavePicker(html, name);
    return;
  }
  edDownload(html, name);
  edMarkSaved(name);
}

function edSerializeField(root) {
  let out = '';
  const walk = node => {
    if (node.nodeType === 3) { out += node.textContent; return; }
    if (node.nodeType !== 1) return;
    if (node.dataset && node.dataset.fact) {
      out += '{{' + node.dataset.fact + '}}';
      return;
    }
    if (node.tagName === 'BR') { out += '\n'; return; }
    const block = node.tagName === 'DIV' || node.tagName === 'P';
    if (block && out && !out.endsWith('\n')) out += '\n';
    [...node.childNodes].forEach(walk);
  };
  [...root.childNodes].forEach(walk);
  return out;
}

function edInsert(field, text) {
  field.focus();
  const selection = window.getSelection();
  let range = null;
  if (selection.rangeCount) {
    const currentRange = selection.getRangeAt(0);
    if (field.contains(currentRange.commonAncestorContainer)) range = currentRange;
  }
  if (!range) {
    range = document.createRange();
    range.selectNodeContents(field);
    range.collapse(false);
  }
  range.deleteContents();
  const node = document.createTextNode(text);
  range.insertNode(node);
  range.setStartAfter(node);
  range.collapse(true);
  selection.removeAllRanges();
  selection.addRange(range);
  edHandleFieldInput(field);
}

function edHandleFieldInput(el) {
  const index = Number(el.dataset.field);
  const field = edFields[index];
  if (!field) return;
  const text = edSerializeField(el);
  const before = edStateKey();
  edCommit(before, `field:${current}:${field.key}`, () => field.set(text));
}

function edHandleFactInput(input) {
  const id = input.dataset.fact;
  if (!F[id]) return;
  const before = edStateKey();
  F[id].show = input.value;
  edFinish(before, 'fact:' + id, {rebuildFields: false});
}

function edOpenFact(id) {
  if (!id || !isPanel('edit')) return;
  edFactId = id;
  const panel = document.getElementById('panel');
  const section = panel && panel.querySelector('.edit-fact-editor');
  if (!section) return;
  section.hidden = false;
  section.dataset.factEditor = id;
  section.innerHTML = edFactHtml(id);
  const input = section.querySelector('.edit-fact-input');
  if (input) {
    input.focus();
    if (input.scrollIntoView) input.scrollIntoView({block: 'nearest'});
  }
}

function edToggleNotes() {
  const panel = document.getElementById('panel');
  const wrap = panel && $('.edit-notes-field', panel);
  if (!wrap) return;
  edNotesShown = wrap.hidden;
  wrap.hidden = !edNotesShown;
  const btn = $('.edit-notes-toggle', panel);
  if (btn) {
    btn.textContent = edNotesShown ? W.editHideNotes : W.editShowNotes;
    btn.setAttribute('aria-expanded', edNotesShown ? 'true' : 'false');
  }
}

function edOpenEdit() {
  if (!edEditingOn()) return;
  if (panelOpen()) return;
  if (current < 0 || !els[current]) return;
  edEnsureInit();
  if (playing) finish();
  edFactId = null;
  edLastGroup = null;
  edStatus = '';
  edNotesShown = false;
  openPanel('edit', edPanelHtml());
}

function edOnInput(event) {
  if (!isPanel('edit')) return;
  const target = event.target;
  if (!target || !target.closest) return;
  if (target.classList.contains('edit-fact-input')) {
    edHandleFactInput(target);
    return;
  }
  const fieldEl = target.closest('.edit-text');
  if (fieldEl) edHandleFieldInput(fieldEl);
}

function edOnClick(event) {
  if (!isPanel('edit')) return;
  const target = event.target;
  if (!target || !target.closest) return;
  const chip = target.closest('.edit-fact-tag');
  if (chip) {
    event.preventDefault();
    edOpenFact(chip.dataset.fact);
    return;
  }
  const button = target.closest('.edit-panel [data-act], .edit-panel [data-goto]');
  if (!button) return;
  event.preventDefault();
  const action = button.dataset.act;
  if (action === 'undo') edUndoNow();
  else if (action === 'redo') edRedoNow();
  else if (action === 'reset') edResetSlide();
  else if (action === 'save') edSave();
  else if (action === 'notes') edToggleNotes();
  else if (button.dataset.goto != null) {
    const index = Number(button.dataset.goto);
    if (index >= 0 && index < L.length) {
      edFactId = null;
      show(index, {full: true});
    }
  }
}

function edOnKeyDown(event) {
  if (!isPanel('edit')) return;
  const target = event.target;
  if (event.key === 'Escape') {
    event.preventDefault();
    event.stopPropagation();
    closePanel();
    return;
  }
  if ((event.ctrlKey || event.metaKey) && !event.altKey) {
    const key = event.key.toLowerCase();
    if (key === 'z') {
      event.preventDefault();
      event.stopPropagation();
      if (event.shiftKey) edRedoNow();
      else edUndoNow();
      return;
    }
    if (key === 'y') {
      event.preventDefault();
      event.stopPropagation();
      edRedoNow();
      return;
    }
    if (key === 's') {
      event.preventDefault();
      event.stopPropagation();
      edSave();
      return;
    }
  }
  if (!target || !target.closest) return;
  const chip = target.closest('.edit-fact-tag');
  if (chip && (event.key === 'Enter' || event.key === ' ')) {
    event.preventDefault();
    event.stopPropagation();
    edOpenFact(chip.dataset.fact);
    return;
  }
  const field = target.closest('.edit-text');
  if (field && event.key === 'Enter' && !event.isComposing) {
    event.preventDefault();
    edInsert(field, '\n');
  }
}

function edOnPaste(event) {
  if (!isPanel('edit')) return;
  const target = event.target;
  const field = target && target.closest && target.closest('.edit-text');
  if (!field) return;
  event.preventDefault();
  const text = event.clipboardData ? event.clipboardData.getData('text/plain') : '';
  edInsert(field, text);
}

function edBindPage() {
  document.addEventListener('input', edOnInput);
  document.addEventListener('click', edOnClick);
  document.addEventListener('keydown', edOnKeyDown);
  document.addEventListener('paste', edOnPaste);
  on('show', () => {
    if (isPanel('edit')) {
      edFactId = null;
      edNotesShown = false;
      openPanel('edit', edPanelHtml());
    }
  });
  addEventListener('beforeunload', event => {
    edEnsureInit();
    if (!edDirty()) return;
    event.preventDefault();
    event.returnValue = '';
  });
  if (edEditingOn()) bindKey('e', W.edit, edOpenEdit);
}

edBindPage();
