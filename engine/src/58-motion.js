/* How things arrive: parts of a step come one after another, lines draw themselves, numbers roll,
   a thing two slides share travels across, chart bars move to their new place, an answer turns over.
   Every movement plays on top of the finished slide, so clearMoves() ends all of them at once.
   Offers: moveIn(), gather(), takeAlong(), travel(), turnPage(), turnOver(), clearMoves(), moveLeft(). */
const {moveIn, gather, takeAlong, travel, turnPage, turnOver, clearMoves, moveLeft} = (() => {
const MO = {gap: 80, ms: 600, far: 32, ease: 'cubic-bezier(.22,1,.36,1)', turn: 'fade', ...(ST.motion || {})};
const LONGEST = 480;                       // the last part of a step starts at most this late (ms)
let moves = [], moveEnds = 0;
const layer = document.createElement('div');
layer.id = 'moving';
layer.setAttribute('aria-hidden', 'true');
if (stage) stage.append(layer);

const quiet = el => calm || !el || !el.animate || el.classList.contains('still');
function play(el, frames, ms, delay = 0, easing = MO.ease) {
  const run = el.animate(frames, {duration: ms, delay, easing, fill: 'backwards'});
  moves.push({end: () => run.cancel()});
  moveEnds = Math.max(moveEnds, performance.now() + delay + ms);
  return run;
}
const after = (run, fn) => {
  let done = false;
  const once = () => { if (!done) { done = true; fn(); } };
  run.onfinish = once;
  moves.push({end: once});
};
function clearMoves() {
  const list = moves;
  moves = [];
  moveEnds = 0;
  list.forEach(item => { try { item.end(); } catch (_) {} });
  layer.replaceChildren();
}
const moveLeft = () => Math.max(0, moveEnds - performance.now());
const rise = (el, delay, far = MO.far) =>
  play(el, [{opacity: 0, translate: `0 ${far}px`}, {translate: '0 0'}], MO.ms, delay);

/* ---- where things are, in the 1920 by 1080 of the stage ---- */
function placeOf(el) {
  const s = stage.getBoundingClientRect(), k = s.width / 1920 || 1;
  let r;
  if (el.getBBox && el.getScreenCTM && el.tagName !== 'svg') {
    const b = el.getBBox(), m = el.getScreenCTM();
    if (!m) return null;
    const at = (x, y) => [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f];
    const [x0, y0] = at(b.x, b.y), [x1, y1] = at(b.x + b.width, b.y + b.height);
    r = {left: Math.min(x0, x1), top: Math.min(y0, y1), width: Math.abs(x1 - x0), height: Math.abs(y1 - y0)};
  } else if (el.children.length || !el.textContent) r = el.getBoundingClientRect();
  else {
    const range = document.createRange();
    range.selectNodeContents(el);
    r = range.getBoundingClientRect();
  }
  return {x: (r.left - s.left) / k, y: (r.top - s.top) / k, w: r.width / k, h: r.height / k, k};
}
const put = (box, el) => {
  el.style.cssText += `;position:absolute;left:${box.x}px;top:${box.y}px;width:${box.w}px;height:${box.h}px`;
  return el;
};
const LOOK = ['color', 'fill', 'stroke', 'stroke-width', 'stroke-dasharray', 'opacity', 'font-family',
  'font-size', 'font-weight', 'font-style', 'font-variation-settings', 'font-variant-numeric',
  'letter-spacing', 'text-anchor', 'direction'];
const copyLook = (from, to, names) => {
  const style = getComputedStyle(from);
  names.forEach(name => to.style.setProperty(name, style.getPropertyValue(name)));
};
/* a copy that looks the same outside its slide; names: the properties to carry over */
function twin(el, names) {
  const copy = el.cloneNode(true), from = [el, ...el.querySelectorAll('*')];
  [copy, ...copy.querySelectorAll('*')].forEach((node, i) => {
    if (node.style) copyLook(from[i], node, names || [...getComputedStyle(from[i])]);
    node.removeAttribute('id');
  });
  return copy;
}
const isText = el => !el.children.length && !!el.textContent.trim();
function picture(el, box) {
  const holder = put(box, document.createElement('div'));
  if (isText(el)) {
    copyLook(el, holder, LOOK);
    const svg = !!el.getBBox, style = getComputedStyle(el), size = parseFloat(style.fontSize);
    if (svg) {
      holder.style.color = style.fill;
      holder.style.fontSize = size * Math.abs(el.getScreenCTM().d) / box.k + 'px';
    }
    holder.style.lineHeight = box.h + 'px';
    holder.style.whiteSpace = 'pre';
    holder.style.opacity = 1;
    holder.textContent = el.textContent;
  } else if (el.getBBox) {
    const b = el.getBBox(), svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', `${b.x} ${b.y} ${b.width || 1} ${b.height || 1}`);
    svg.setAttribute('preserveAspectRatio', 'none');
    svg.style.cssText = 'display:block;width:100%;height:100%;overflow:visible';
    const copy = twin(el, LOOK);
    copy.removeAttribute('transform');
    svg.append(copy);
    holder.append(svg);
  } else {
    const copy = twin(el);
    copy.style.cssText += ';position:static;margin:0;width:100%;height:100%;' +
      'visibility:visible;opacity:1;transform:none';
    holder.append(copy);
  }
  return holder;
}

/* ---- one step: parts one after another ---- */
const isDrawn = el => typeof SVGGraphicsElement !== 'undefined' && el instanceof SVGGraphicsElement;
function isLine(el) {
  if (!/^(path|line|polyline)$/.test(el.tagName)) return false;
  const style = getComputedStyle(el);
  return style.stroke !== 'none' && (el.tagName === 'line' || style.fill === 'none');
}
function drawLine(el, delay) {
  const style = getComputedStyle(el);
  if (style.strokeDasharray !== 'none' || style.markerEnd !== 'none' || style.markerStart !== 'none') {
    return rise(el, delay, 0);
  }
  if (!el.hasAttribute('pathLength')) el.setAttribute('pathLength', 1);
  const all = el.getAttribute('pathLength');
  return play(el, [{strokeDasharray: `${all} ${all}`, strokeDashoffset: all},
    {strokeDasharray: `${all} ${all}`, strokeDashoffset: 0}], MO.ms * 1.3, delay);
}
/* a box and everything drawn inside it is one unit; units follow each other */
function drawingIn(group, start) {
  const free = el => isDrawn(el) && !el.matches('.fx') && !el.querySelector('.fx');
  let list = [...group.children].filter(free);
  while (list.length === 1 && list[0].tagName === 'g') list = [...list[0].children].filter(free);
  const units = [];
  let box = null;
  const inside = (a, b) => b && a.x >= b.x - 3 && a.y >= b.y - 3 &&
    a.x + a.width <= b.x + b.width + 3 && a.y + a.height <= b.y + b.height + 3;
  list.forEach(el => {
    const b = el.getBBox();
    if (inside(b, box)) units[units.length - 1].push(el);
    else { units.push([el]); box = isLine(el) ? null : b; }
  });
  const gap = Math.min(MO.gap * 1.2, LONGEST / Math.max(1, units.length));
  units.forEach((unit, i) => unit.forEach((el, k) => {
    if (el._held) return;
    const delay = start + i * gap + Math.min(k * MO.gap * .35, 220);
    if (isLine(el)) drawLine(el, delay);
    else rise(el, delay, k ? MO.far * .4 : MO.far);
  }));
}
/* each sign rolls up into its own window; the real text waits underneath, unchanged */
function roll(el, delay) {
  const text = el.textContent;
  if (text.length > 12 || !/\d|[\u0660-\u0669\u06F0-\u06F9]/.test(text) ||
      /[\p{Script=Arabic}\p{Script=Hebrew}]{2}/u.test(text.replace(/[\u0660-\u0669\u06F0-\u06F9]/g, ' '))) {
    return rise(el, delay);
  }
  const node = document.createTreeWalker(el, NodeFilter.SHOW_TEXT).nextNode();
  if (!node || node.data !== text) return rise(el, delay);
  const s = stage.getBoundingClientRect(), k = s.width / 1920 || 1, range = document.createRange();
  const gap = Math.min(MO.gap * .55, 300 / text.length), windows = [];
  let last;
  [...text].reduce((at, sign, i) => {
    range.setStart(node, at);
    range.setEnd(node, at + sign.length);
    const r = range.getBoundingClientRect();
    const box = {x: (r.left - s.left) / k, y: (r.top - s.top) / k, w: r.width / k, h: r.height / k};
    if (sign.trim() && box.w) {
      const frame = put(box, document.createElement('div')), inner = document.createElement('div');
      copyLook(el, frame, LOOK);
      frame.style.clipPath = `inset(0 -8% ${/[,;\u060C]/.test(text) ? 4 : 14}% -8%)`;
      frame.style.letterSpacing = '0';
      frame.style.lineHeight = box.h + 'px';
      inner.textContent = sign;
      frame.append(inner);
      layer.append(frame);
      windows.push(frame);
      last = play(inner, [{translate: '0 110%', opacity: 0}, {opacity: 1, offset: .35}, {translate: '0 0'}],
        MO.ms, delay + i * gap);
    }
    return at + sign.length;
  }, 0);
  if (!last) return rise(el, delay);
  play(el, [{opacity: 0}, {opacity: 0}], delay + text.length * gap + MO.ms);
  after(last, () => windows.forEach(frame => frame.remove()));
  return last;
}
const partsOf = el => [...el.children].flatMap(child =>
  child.tagName === 'DIV' && child.children.length > 1 && !child.querySelector('svg') ? [...child.children]
    : child.matches('.val') ? [...child.children] : [child]);

function moveIn(nodes) {
  if (current < 0 || quiet(els[current])) return;
  const gap = Math.min(MO.gap * 1.2, LONGEST / Math.max(1, nodes.length));
  nodes.forEach((el, n) => {
    const start = n * gap;
    if (el._early || el.matches('.dr, .cht') || el.querySelector('.gx, .gy, .dr, .cht')) return;
    el.style.transition = 'none';
    const drawing = el.matches('svg g, svg') ? el : el.matches('.art, .pic > div') ? $('svg', el) : null;
    if (drawing) { drawingIn(drawing, start); return; }
    if (el.querySelector('.fx')) return;
    if (isDrawn(el)) { isLine(el) ? drawLine(el, start) : rise(el, start); return; }
    if (el.matches('h1, h2')) {
      const far = Math.min(el.offsetHeight * .6, 60);
      play(el, [{clipPath: 'inset(0 -5% 100% -5%)', translate: `0 ${far}px`},
        {clipPath: 'inset(-30% -5% -40% -5%)', translate: '0 0'}], MO.ms * 1.2, start);
      return;
    }
    if (el.tagName === 'TR') {
      const side = RTL ? MO.far : -MO.far;
      [...el.children].forEach((cell, i) =>
        play(cell, [{opacity: 0, translate: side + 'px 0'}, {translate: '0 0'}], MO.ms, start + i * MO.gap));
      return;
    }
    const parts = partsOf(el);
    rise(el, start);
    if (parts.length < 2 && !el.matches('.big')) return;
    parts.forEach((part, i) => {
      const delay = start + 60 + i * MO.gap * .8;
      if (part._held || part.hidden) return;
      if (part.tagName === 'B') roll(part, delay);
      else if (part.matches('.ic, svg') || part.querySelector(':scope > svg')) {
        play(part, [{opacity: 0, scale: .4}, {scale: 1}], MO.ms, delay);
      } else rise(part, delay, MO.far * .5);
    });
  });
}

/* ---- from one slide to the next ---- */
/* what a slide offers to the next one: things marked data-morph and chart rows */
function gather(el) {
  const found = {shared: new Map(), rows: new Map()};
  if (!el) return found;
  const add = (map, key, node) => {
    if (node.closest('.fx:not(.in)')) return;
    const box = placeOf(node);
    if (box && box.w && box.h) map.set(key, map.has(key) ? null : {node, box});
  };
  $$('[data-morph]', el).forEach(node => add(found.shared, node.dataset.morph, node));
  $$('img.photo', el).forEach(node => add(found.shared, 'photo ' + node.src, node));
  const seen = {};
  $$('.cht [data-row]', el).forEach(node => {
    const key = node.dataset.row + ' ' + node.tagName;
    seen[key] = (seen[key] || 0) + 1;
    add(found.rows, key + ' ' + seen[key], node);
  });
  return found;
}
/* before: gather() of the slide that leaves, with pictures already taken by takeAlong() */
const takeAlong = (before, next) => {
  const wanted = new Set($$('[data-morph]', next).map(node => node.dataset.morph)
    .concat($$('img.photo', next).map(node => 'photo ' + node.src)));
  before.shared.forEach((item, key) => {
    if (!item || !wanted.has(key)) { before.shared.delete(key); return; }
    item.picture = picture(item.node, item.box);
    item.color = getComputedStyle(item.node)[item.node.getBBox ? 'fill' : 'color'];
    item.text = isText(item.node);
  });
  return before;
};
/* the step an element belongs to is shown from the start: it holds something that is arriving */
function showEarly(el) {
  const own = el.closest('.fx');
  if (!own || own._early) return;
  own._early = true;
  own.classList.add('in');
  moves.push({end: () => { own._early = false; }});
}
/* a number on a coloured card needs its card under it when it lands */
function onCard(el) {
  for (let node = el; node && !node.classList.contains('slide'); node = node.parentElement) {
    const style = getComputedStyle(node);
    if (style.backgroundImage !== 'none' ||
        !/^(transparent|rgba\(.*, 0\))$/.test(style.backgroundColor)) return true;
  }
  return false;
}
function travel(before, el) {
  const now = gather(el);
  let any = false;
  before.shared.forEach((from, key) => {
    const to = now.shared.get(key);
    if (!from || !to || (from.node.dataset.row && to.node.dataset.row)) return;
    any = true;
    const flight = picture(to.node, to.box), text = from.text && isText(to.node);
    const sx = from.box.w / to.box.w, sy = from.box.h / to.box.h, ms = Math.max(650, MO.ms * 1.2);
    flight.style.transformOrigin = '0 0';
    layer.append(flight);
    const node = to.node;
    node._held = true;
    node.style.opacity = 0;
    if (!node.getBBox && onCard(node)) {
      showEarly(node);
      /* the other words on the card wait until the number has landed */
      partsOf(node.closest('.fx') || node).forEach((part, i) => {
        if (!part.contains(node)) rise(part, ms * .75 + i * MO.gap * .5, MO.far * .4);
      });
    }
    const state = {landed: false, shown: 0}, own = node.closest('.fx');
    const land = () => {
      state.landed = true;
      if (!own || own._early) state.shown = 1;
      if (state.shown) swap();
    };
    /* the copy stays until the card around the real one has fully arrived */
    const swap = () => {
      const wait = state.shown === 1 ? 0 : state.shown + MO.ms + 150 - performance.now();
      if (wait <= 0) free();
      else play(flight, [{opacity: 1}, {opacity: 1}], wait).onfinish = free;
    };
    const free = () => { node._held = false; node.style.opacity = ''; flight.remove(); node._free = null; };
    node._free = () => {
      state.shown = performance.now();
      if (state.landed) swap();
    };
    const start = {transform: `translate(${from.box.x - to.box.x}px,${from.box.y - to.box.y}px) ` +
      `scale(${text ? sy : sx},${sy})`};
    if (text) start.color = from.color;
    const ease = 'cubic-bezier(.5,0,.15,1)';
    const run = play(flight, [start, {transform: 'none'}], ms, 0, ease);
    if (!text) {
      const old = from.picture;
      old.style.left = old.style.top = 0;
      old.style.width = old.style.height = '100%';
      flight.append(old);
      play(old, [{opacity: 1}, {opacity: 0}], ms * .6).onfinish = () => old.remove();
      play(flight.firstChild, [{opacity: 0}, {opacity: 1}], ms * .6);
    }
    run.onfinish = land;
    moves.push({end: free});
  });
  now.rows.forEach((to, key) => {
    const from = before.rows.get(key);
    if (!from || !to) return;
    any = true;
    const node = to.node, text = node.tagName === 'text';
    showEarly(node);
    const k = node.getScreenCTM().a / to.box.k || 1, style = getComputedStyle(node);
    const [ox, oy] = style.transformOrigin.split(' ').map(parseFloat);
    const w = to.box.w / k || 1, h = to.box.h / k || 1, fx0 = text ? .5 : ox / w, fy0 = text ? .5 : oy / h;
    const dx = (from.box.x + from.box.w * fx0 - to.box.x - to.box.w * fx0) / k;
    const dy = (from.box.y + from.box.h * fy0 - to.box.y - to.box.h * fy0) / k;
    const scale = text ? '1' : `${from.box.w / to.box.w} ${from.box.h / to.box.h}`;
    node.style.transition = 'none';
    play(node, [{translate: `${dx}px ${dy}px`, scale, transform: 'none', opacity: 1},
      {translate: '0 0', scale: '1', transform: 'none', opacity: 1}], 900, 250, 'cubic-bezier(.5,0,.15,1)');
  });
  return any;
}
/* the slide that leaves stays on top for a moment and gives way */
function turnPage(el, back, shares) {
  el.classList.add('bye');
  const kind = shares ? 'fade' : MO.turn, end = back !== RTL;
  const gone = kind === 'side' ? {clipPath: end ? 'inset(0 0 0 100%)' : 'inset(0 100% 0 0)'}
    : kind === 'up' ? {clipPath: back ? 'inset(100% 0 0 0)' : 'inset(0 0 100% 0)'} : {opacity: 0};
  const from = kind === 'fade' ? {opacity: 1} : {clipPath: 'inset(0)'};
  const run = el.animate([from, gone], {duration: kind === 'fade' ? 320 : 480,
    easing: 'cubic-bezier(.6,0,.15,1)', fill: 'forwards'});
  const off = () => { el.classList.remove('bye'); run.cancel(); };
  run.onfinish = off;
  moves.push({end: off});
}
/* one card, two faces: the old face turns away, change() is made, the new face turns in */
function turnOver(card, change, words) {
  if (!card || quiet(card.closest('.slide'))) { change(); return; }
  clearMoves();
  const k = stage.getBoundingClientRect().width / 1920 || 1, all = [...card.parentElement.children];
  const boxOf = el => {
    const r = el.getBoundingClientRect(), t = stage.getBoundingClientRect();
    return {x: (r.left - t.left) / k, y: (r.top - t.top) / k, w: r.width / k, h: r.height / k, k};
  };
  const was = all.map(boxOf), at = all.indexOf(card);
  const face = put(was[at], document.createElement('div')), copy = twin(card);
  copy.style.cssText += ';position:static;margin:0;width:100%;height:100%;' +
    'box-sizing:border-box;transition:none';
  face.append(copy);
  layer.append(face);
  change();
  /* the answer needs room, so the other cards glide to their new place */
  const now = all.map(boxOf), deep = 'perspective(1400px) ';
  const by = i => [was[i].x + was[i].w / 2 - now[i].x - now[i].w / 2,
    was[i].y + was[i].h / 2 - now[i].y - now[i].h / 2];
  all.forEach((el, i) => {
    const [x, y] = by(i);
    if (i !== at && (Math.abs(x) > 1 || Math.abs(y) > 1)) {
      play(el, [{translate: `${x}px ${y}px`}, {translate: '0 0'}], 480);
    }
  });
  if (words) rise(words, 200, 24);
  const [x, y] = by(at);
  play(face, [{transform: deep + 'rotateX(0)', translate: '0 0'},
    {transform: deep + 'rotateX(90deg)', translate: `${-x}px ${-y}px`}], 230, 0, 'cubic-bezier(.5,0,1,.6)')
    .onfinish = () => face.remove();
  play(card, [{opacity: 0, transform: deep + 'rotateX(-90deg)', transition: 'none'},
    {opacity: 1, offset: .01}, {opacity: 1, transform: deep + 'rotateX(0)'}], 420, 230);
}
return {moveIn, gather, takeAlong, travel, turnPage, turnOver, clearMoves, moveLeft};
})();
