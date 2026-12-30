/* Fit headings and big values into their boxes; rehearsal reports anything that still does not fit.
   Offers fit(), layout(), apart(), inkBounds(), fitCards() and the sizing helpers used on every slide. */
const inkContext = document.createElement('canvas').getContext('2d');
const inkFont = cs => `${cs.fontStyle} ${cs.fontWeight} ${cs.fontSize} ${cs.fontFamily}`;

/* Real ink of the text inside el, including marks above and below the baseline. */
function inkBounds(el) {
  let top = Infinity, bottom = -Infinity, left = Infinity, right = -Infinity;
  let fontBottom = -Infinity, found = false;
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!node.textContent.trim() || !node.parentElement) continue;
    const parent = node.parentElement;
    const cs = getComputedStyle(parent);
    if (cs.display === 'none') continue;
    const range = document.createRange();
    range.selectNodeContents(node);
    const rects = [...range.getClientRects()].filter(rect => rect.width > .5 && rect.height > .5);
    if (!rects.length || !inkContext) continue;
    inkContext.font = inkFont(cs);
    const metric = inkContext.measureText(node.textContent);
    const size = parseFloat(cs.fontSize) || 0;
    const fontAsc = metric.fontBoundingBoxAscent || size * .8;
    const fontDesc = metric.fontBoundingBoxDescent || size * .2;
    const inkAsc = metric.actualBoundingBoxAscent == null ? fontAsc : metric.actualBoundingBoxAscent;
    const inkDesc = metric.actualBoundingBoxDescent == null ? fontDesc : metric.actualBoundingBoxDescent;
    for (const rect of rects) {
      const scale = fontAsc + fontDesc ? rect.height / (fontAsc + fontDesc) : 1;
      const base = rect.top + fontAsc * scale;
      top = Math.min(top, base - inkAsc * scale);
      bottom = Math.max(bottom, base + inkDesc * scale);
      left = Math.min(left, rect.left);
      right = Math.max(right, rect.right);
      fontBottom = Math.max(fontBottom, rect.bottom);
      found = true;
    }
  }
  return found ? {top, bottom, left, right, fontBottom} : null;
}

function over(el, maxHeight) {
  if (el.offsetHeight > maxHeight + 1 || el.scrollWidth > el.clientWidth + 4) return true;
  const rect = el.getBoundingClientRect();
  const ink = inkBounds(el);
  if (!ink) return false;
  const scale = stage.getBoundingClientRect().width / 1920 || 1;
  const limit = Math.max(rect.top + maxHeight * scale, ink.fontBottom);
  return ink.bottom > limit + 1;
}

/* Measured without the height limit: a clipped box would always seem to fit. */
function markOver(el, maxHeight) {
  const limit = el.style.maxHeight;
  el.style.maxHeight = 'none';
  el.dataset.over = over(el, maxHeight) ? '1' : '';
  el.style.maxHeight = limit;
}

/* Remember the markup with its written line breaks, so layout can try them again after a resize. */
function originalFitHtml(el, state) {
  if (state.last == null || el.innerHTML !== state.last) state.orig = el.innerHTML;
}
function setFitHtml(el, state, html) {
  el.innerHTML = html;
  state.last = el.innerHTML;
}

const READABLE_TITLE = 44;

function fit(el, i) {
  const index = i == null ? +(el.closest('.slide')?.dataset.i ?? 0) : i;
  const handled = ST.fit && safely(index, 'fit', () => ST.fit(el));
  if (handled) {
    el.dataset.over = '';
    el._fitRemark = false;
    return;
  }
  const state = el._fitState || (el._fitState = {});
  originalFitHtml(el, state);
  el._fitRemark = true;
  const numberLong = el.matches('.one .big') && !!el.closest('.one.long');
  if (numberLong) {
    setFitHtml(el, state, state.orig);
    el.style.fontSize = '';
    return;
  }
  setFitHtml(el, state, state.orig);
  el.style.fontSize = '';
  const style = getComputedStyle(el);
  const base = parseFloat(style.fontSize) || 16;
  const ratio = parseFloat(style.getPropertyValue('--min')) || .5;
  const floor = Math.max(READABLE_TITLE, base * ratio);
  const minK = Math.min(1, floor / base);
  const maxHeight = parseFloat(style.maxHeight) || 1e9;
  el.style.maxHeight = 'none';
  if (over(el, maxHeight)) {
    const flat = state.orig.replace(/<br\s*\/?>/gi, ' ');
    if (flat !== state.orig) {
      setFitHtml(el, state, flat);
      if (!over(el, maxHeight)) {
        markOver(el, maxHeight);
        el.style.maxHeight = '';
        return;
      }
    }
  }
  let k = 1;
  while (over(el, maxHeight) && k > minK) {
    k = Math.max(minK, k - .03);
    el.style.fontSize = base * k + 'px';
  }
  const one = el.matches('.one .big') ? el.closest('.one') : null;
  if (over(el, maxHeight) && one && !one.classList.contains('long')) {
    one.classList.add('long');
    el.style.fontSize = '';
    el.dataset.over = '';
    el.style.maxHeight = '';
    return;
  }
  markOver(el, maxHeight);
  el.style.maxHeight = '';
}

function remarkFit(el) {
  $$('[data-fit]', el).forEach(node => {
    if (!node._fitRemark) return;
    const maxHeight = parseFloat(getComputedStyle(node).maxHeight) || 1e9;
    markOver(node, maxHeight);
  });
}

/* a group of big values shares one size: as large as the style wants, as small as the longest one needs */
const wide = el => {
  const range = document.createRange();
  range.selectNodeContents(el);
  return range.getBoundingClientRect().width / (stage.getBoundingClientRect().width / 1920);
};
const room = (el, box) => {
  const width = parseFloat(getComputedStyle(el).getPropertyValue('--nw'));
  if (width) return width;
  const style = getComputedStyle(box);
  return box.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
};
function shrink(list, available, most = 1) {
  if (!list.length) return;
  list.forEach(el => [el, ...el.children].forEach(child => child.style.fontSize = ''));
  const k = Math.min(most, ...list.map(el => available(el) / Math.max(1, wide(el))));
  if (k < 1) list.forEach(el => {
    const ownText = [...el.childNodes].some(node => node.nodeType === 3 && node.textContent.trim());
    const targets = ownText ? [el] : [...el.children];
    targets.map(child => parseFloat(getComputedStyle(child).fontSize))
      .forEach((size, i) => targets[i].style.fontSize = size * k * .985 + 'px');
  });
}
function sizes(el) {
  if (!ST.ownNumbers) {
    shrink($$('.val', el), value => room(value, value.parentElement),
      $('.val.word', el) ? .66 : 1);
    shrink($$('.one .big b', el), big => room(big, big.parentElement));
    $$('.one.long .big b', el).forEach(big => {
      const style = getComputedStyle(big);
      const box = big.parentElement;
      const cs = getComputedStyle(box);
      const width = box.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
      const current = parseFloat(style.fontSize) || 16;
      const need = wide(big);
      if (need > width + 1 && need > 0) big.style.fontSize = current * width / need * .99 + 'px';
    });
  }
  shrink($$('.stp .n', el), number => {
    const style = getComputedStyle(number), item = number.parentElement;
    return Math.min(getComputedStyle(number).display.startsWith('inline') ? 1e9 : number.clientWidth,
      room(number, item)) - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
  });
}

const softOriginals = new WeakMap();
const textScale = () => {
  const width = stage.getBoundingClientRect().width;
  return width ? width / 1920 : 1;
};
const textRoom = node => {
  const style = getComputedStyle(node);
  return node.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight) -
    parseFloat(style.borderLeftWidth) - parseFloat(style.borderRightWidth);
};
function restoreSoftWords(root) {
  if (!root) return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const original = softOriginals.get(node);
    if (original != null) {
      node.textContent = original;
      softOriginals.delete(node);
    }
  }
}
function forEachWord(node, visit) {
  const room = textRoom(node);
  if (room <= 0) return;
  const scale = textScale(), range = document.createRange();
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  for (let part = walker.nextNode(); part; part = walker.nextNode()) {
    const re = /\S+/g;
    let match;
    while ((match = re.exec(part.textContent))) {
      range.setStart(part, match.index);
      range.setEnd(part, match.index + match[0].length);
      const width = range.getBoundingClientRect().width / scale;
      if (visit({node: part, start: match.index, end: match.index + match[0].length,
        word: match[0], width, room}) === false) return false;
    }
  }
  return true;
}
function wordTooWide(node) {
  let wide = false;
  forEachWord(node, word => {
    if (word.width > word.room + .5) { wide = true; return false; }
  });
  return wide;
}
/* A hyphen inside a word is not a line break: keep the word whole for normal wrapping. */
function wrapHyphenWords(root) {
  const skip = 'nobr.nw, .code, pre, script, style, textarea, input, svg, .sr, ' +
    '[contenteditable], [data-live]';
  const nodes = [];
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (!/[\p{L}\p{N}_]-[\p{L}\p{N}_]/u.test(node.textContent)) continue;
    const parent = node.parentElement;
    if (!parent || parent.closest(skip)) continue;
    nodes.push(node);
  }
  nodes.forEach(node => {
    const text = node.textContent;
    const re = /[\p{L}\p{N}_]+(?:-[\p{L}\p{N}_]+)+/gu;
    const frag = document.createDocumentFragment();
    let last = 0, match;
    while ((match = re.exec(text))) {
      if (match.index > last) frag.append(text.slice(last, match.index));
      if (match[0].includes('\u00AD')) {
        frag.append(match[0]);
      } else {
        const word = document.createElement('nobr');
        word.className = 'nw';
        word.textContent = match[0];
        frag.append(word);
      }
      last = match.index + match[0].length;
    }
    if (last < text.length) frag.append(text.slice(last));
    node.parentNode.replaceChild(frag, node);
  });
}
/* Last resort at the smallest readable size: break one word at a soft hyphen. */
function breakLongWords(targets) {
  targets.forEach(node => {
    const scale = textScale(), range = document.createRange();
    const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
    const nodes = [];
    for (let part = walker.nextNode(); part; part = walker.nextNode()) nodes.push(part);
    nodes.forEach(part => {
      const room = textRoom(node);
      if (room <= 0) return;
      const text = part.textContent;
      const re = /\S+/g;
      let out = '', last = 0, changed = false, match;
      while ((match = re.exec(text))) {
        range.setStart(part, match.index);
        range.setEnd(part, match.index + match[0].length);
        const width = range.getBoundingClientRect().width / scale;
        if (width > room + .5) {
          const word = match[0];
          const pieces = Math.max(2, Math.ceil(width / (room * .92)));
          const chunk = Math.max(2, Math.ceil(word.length / pieces));
          let broken = '', at = 0;
          while (at < word.length) {
            let next = Math.min(word.length, at + chunk);
            while (next < word.length &&
              /[\u0300-\u036f\u064b-\u065f\u0670\u06d6-\u06ed]/.test(word[next])) next++;
            broken += word.slice(at, next);
            if (next < word.length) broken += '\u00AD';
            at = next;
          }
          if (broken !== word) {
            out += text.slice(last, match.index) + broken;
            last = match.index + word.length;
            changed = true;
          }
        }
      }
      if (changed) {
        const holder = part.parentElement;
        if (holder && holder.matches('nobr.nw') && holder.childNodes.length === 1) {
          holder.parentNode.insertBefore(part, holder);
          holder.remove();
        }
        softOriginals.set(part, text);
        part.textContent = out + text.slice(last);
      }
    });
  });
}

/* Shrink the words of a card list together until every card holds its text whole. */
function fitCards(el) {
  const sets = [
    ['.pts', ':scope > li', 'h3, p'],
    ['.stp', ':scope > li', 'h3, p'],
    ['.vts', ':scope > .vo', 'h3'],
    ['.opts', ':scope > li', '.t']
  ];
  sets.forEach(([listSel, cardSel, textSel]) => {
    const list = $(listSel, el);
    if (!list) return;
    // A style that fits the headings of these cards itself leaves only their text to us.
    const words = ST.ownCards && list.matches(ST.ownCards) ? 'p' : textSel;
    const cards = $$(cardSel, list);
    if (!cards.length) return;
    const targets = cards.flatMap(card => $$(words, card));
    if (!targets.length) return;
    targets.forEach(node => {
      if (node._fitCardSet) { node.style.fontSize = ''; node._fitCardSet = false; }
      restoreSoftWords(node);
    });
    const bases = targets.map(node => parseFloat(getComputedStyle(node).fontSize) || 16);
    const floors = targets.map((node, i) => Math.min(bases[i], node.matches('h3') ? 30 : 26));
    const low = Math.min(...targets.map((node, i) => floors[i] / bases[i]));
    const setK = k => {
      targets.forEach((node, i) => {
        node.style.fontSize = Math.max(floors[i], bases[i] * k) + 'px';
        node._fitCardSet = true;
      });
    };
    const spill = card => {
      const rect = card.getBoundingClientRect(), box = list.getBoundingClientRect();
      return [card.scrollWidth - card.clientWidth, card.scrollHeight - card.clientHeight,
        box.left - rect.left, rect.right - box.right, box.top - rect.top, rect.bottom - box.bottom];
    };
    // What still sticks out at the smallest size (a bar, a mark) is not the words' fault.
    setK(low);
    const always = cards.map(spill);
    targets.forEach(node => { node.style.fontSize = ''; });
    const fits = () => cards.every((card, i) => spill(card)
      .every((value, side) => value <= Math.max(0, always[i][side]) + 1)) &&
      targets.every(node => !wordTooWide(node));
    let k = 1;
    if (!fits()) {
      while (k > low) {
        k = Math.max(low, k - .03);
        setK(k);
        if (fits()) break;
      }
    }
    if (!fits()) breakLongWords(targets.filter(node => wordTooWide(node)));
    if (k < 1 && !el._fitCardsRetry) {
      el._fitCardsRetry = true;
      const again = () => {
        if (el.isConnected) requestAnimationFrame(() => { if (el.isConnected) fitCards(el); });
      };
      if (document.fonts && document.fonts.ready) document.fonts.ready.then(again, again);
      else requestAnimationFrame(again);
    }
  });
}

function apartBox(node, textOnly) {
  const rect = node.getBoundingClientRect();
  const ink = inkBounds(node);
  const box = {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom};
  if (!ink) return box;
  box.top = Math.min(box.top, ink.top);
  box.bottom = Math.max(box.bottom, ink.bottom);
  if (textOnly) { box.left = ink.left; box.right = ink.right; }
  return box;
}
const boxesHit = (a, b) => a.right > a.left && b.right > b.left
  && a.left < b.right && b.left < a.right && a.top < b.bottom - 2 && b.top < a.bottom - 2;

/* cover and closing slide: a long title gives way before it touches the names or the message,
   then the message and the names give way too. Heights follow line-height and letter marks. */
function apart(el) {
  const heading = $('h1', el);
  const nodes = [$('.sub', el), $('.names', el)].filter(node => node && node.textContent.trim());
  if (!heading || !nodes.length) return;
  nodes.forEach(node => node.style.fontSize = '');
  const base = new Map([[heading, parseFloat(getComputedStyle(heading).fontSize)]]);
  nodes.forEach(node => base.set(node, parseFloat(getComputedStyle(node).fontSize)));
  const boxes = () => ({
    heading: apartBox(heading, true),
    nodes: nodes.map(node => apartBox(node, false))
  });
  const headingHits = b => b.nodes.some(node => boxesHit(b.heading, node));
  const nodesHit = b => b.nodes.length > 1 && boxesHit(b.nodes[0], b.nodes[1]);
  const setSize = (node, k) => node.style.fontSize = base.get(node) * k + 'px';
  let box = boxes();
  if (headingHits(box)) {
    const min = parseFloat(getComputedStyle(heading).getPropertyValue('--min')) || .35;
    for (let k = .95; k >= min && headingHits(box); k -= .05) {
      setSize(heading, k);
      box = boxes();
    }
  }
  for (let k = .95; k >= .6 && (headingHits(box) || nodesHit(box)); k -= .05) {
    nodes.forEach(node => setSize(node, k));
    box = boxes();
  }
  if (heading.hasAttribute('data-fit')) {
    markOver(heading, parseFloat(getComputedStyle(heading).maxHeight) || 1e9);
  }
}

function fitMeasuredSlide(el, i, drawParts) {
  $$('[data-fit]', el).forEach(node => fit(node, i));
  wrapHyphenWords(el);
  sizes(el);
  remarkFit(el);
  fitCards(el);
  const type = L[i] && L[i].type;
  if (/cover|thanks/.test(type)) apart(el);
  const part = parts[i];
  if (part && part.draw && (!drawParts || drawParts.test(type))) {
    safely(i, 'draw', () => part.draw());
  }
  if (typeof fitPhotoSlide === 'function') safely(i, 'photos', () => fitPhotoSlide(el));
  wrapHyphenWords(el);
}

const layout = () => {
  els.forEach((el, i) => {
    if (ST.each) safely(i, 'each', () => ST.each(el, L[i], i, L));
    fitMeasuredSlide(el, i);
  });
};

function fitShownSlide(el, i) {
  fitMeasuredSlide(el, i, /^(table|code|callouts|picture|quote)$/);
}

Object.assign(KIT, {fitCards});

/* Hidden slides are measured before their fonts and classes settle; refit when one is shown. */
if (stage && window.MutationObserver) {
  const seenOn = new WeakSet();
  const fitWhenShown = new MutationObserver(records => {
    records.forEach(record => {
      if (record.type !== 'attributes' || record.attributeName !== 'class') return;
      const node = record.target;
      if (!node.classList || !node.classList.contains('slide')) return;
      if (!node.classList.contains('on')) { seenOn.delete(node); return; }
      if (seenOn.has(node)) return;
      seenOn.add(node);
      const i = +node.dataset.i || 0;
      safely(i, 'refit', () => fitShownSlide(node, i));
    });
  });
  fitWhenShown.observe(stage, {attributes: true, attributeFilter: ['class'], subtree: true});
}
