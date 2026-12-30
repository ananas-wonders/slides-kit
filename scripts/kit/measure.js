(() => {
  let colorCanvas = null, colorCtx = null, colorCache = new Map(), metricCtx = null;
  let assetPaths = null, compactCache = {tag: null, list: []};

  function assetPath(src) {
    if (!src) return '';
    if (assetPaths === null) {
      assetPaths = new Map();
      try {
        const source = typeof KIT !== 'undefined' && KIT.source ? KIT.source() : null;
        ((source && source.assets) || []).forEach(asset => {
          if (asset && typeof asset.path === 'string' && typeof asset.data === 'string') {
            assetPaths.set(asset.data, asset.path);
          }
        });
      } catch (_) {}
    }
    return assetPaths.get(src) || '';
  }

  function compactSuffixes() {
    const tag = (typeof KIT !== 'undefined' && KIT.D && KIT.D.locale) || 'en-US';
    if (compactCache.tag === tag) return compactCache.list;
    const list = [];
    try {
      const nf = new Intl.NumberFormat(tag, {notation: 'compact', compactDisplay: 'short'});
      [[1e3, 1000], [1e6, 1000000], [1e9, 1000000000], [1e12, 1000000000000]]
        .forEach(([mult, probe]) => {
          const part = nf.formatToParts(probe).find(p => p.type === 'compact');
          if (part && part.value && part.value.trim()) {
            list.push([part.value.replace(/[\u00a0\u202f]/g, ' ').trim(), mult]);
          }
        });
    } catch (_) {}
    list.sort((a, b) => b[0].length - a[0].length);
    compactCache = {tag, list};
    return list;
  }

  function parseNumbers(text) {
    const parts = String(text).trim().split(/[\s/]+/).filter(Boolean).map(part => {
      if (part.endsWith('%')) return Number(part.slice(0, -1)) / 100;
      return Number(part);
    });
    return parts;
  }

  function rgba(text) {
    const key = String(text || '').trim();
    if (colorCache.has(key)) return colorCache.get(key);
    let out = null;
    const srgb = key.match(/^color\((\s*srgb\s+[^)]+)\)$/i);
    if (srgb) {
      const parts = parseNumbers(srgb[1].trim().split(/\s+/).slice(1).join(' '));
      if (parts.length >= 3 && parts.slice(0, 3).every(Number.isFinite)) {
        out = [Math.round(parts[0] * 255), Math.round(parts[1] * 255),
          Math.round(parts[2] * 255), Number.isFinite(parts[3]) ? parts[3] : 1];
      }
    }
    if (!out) {
      if (!colorCtx) {
        colorCanvas = document.createElement('canvas');
        colorCanvas.width = 1;
        colorCanvas.height = 1;
        colorCtx = colorCanvas.getContext('2d', {willReadFrequently: true});
      }
      out = [0, 0, 0, 0];
      try {
        colorCtx.clearRect(0, 0, 1, 1);
        colorCtx.fillStyle = '#000000';
        colorCtx.fillStyle = key;
        colorCtx.fillRect(0, 0, 1, 1);
        const d = colorCtx.getImageData(0, 0, 1, 1).data;
        out = [d[0], d[1], d[2], d[3] / 255];
      } catch (_) {}
    }
    colorCache.set(key, out);
    return out;
  }

  function stageBox() {
    const st = document.getElementById('stage');
    if (!st) return null;
    const r = st.getBoundingClientRect();
    const k = r.width / 1920 || 1;
    return {st, r, k};
  }

  function boxOf(b) {
    return {
      x: (b.left - b.r.left) / b.k,
      y: (b.top - b.r.top) / b.k,
      w: (b.right - b.left) / b.k,
      h: (b.bottom - b.top) / b.k
    };
  }

  function rectSlide(b, rect) {
    return {
      x: (rect.left - b.r.left) / b.k,
      y: (rect.top - b.r.top) / b.k,
      w: rect.width / b.k,
      h: rect.height / b.k
    };
  }

  let csCache = new Map();
  let panelCache = new Map();
  let cardCache = new Map();
  let squareRuleCache = null;
  function squareRulesList() {
    if (squareRuleCache) return squareRuleCache;
    squareRuleCache = [];
    const sameSize = (w, h) => {
      if (!w || !h) return false;
      const norm = v => String(v).trim().toLowerCase().replace(/\s+/g, '');
      return norm(w) === norm(h);
    };
    const scanRules = rules => {
      for (const rule of rules) {
        if (rule.cssRules) { try { scanRules(rule.cssRules); } catch (_) {} }
        if (rule.selectorText && rule.style && sameSize(rule.style.width, rule.style.height)) {
          squareRuleCache.push(rule.selectorText);
        }
      }
    };
    for (const sheet of document.styleSheets) {
      try { scanRules(sheet.cssRules); } catch (_) {}
    }
    return squareRuleCache;
  }
  function cssOf(node) {
    let value = csCache.get(node);
    if (!value) { value = getComputedStyle(node); csCache.set(node, value); }
    return value;
  }

  function visible(node) {
    for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
      if (n.hidden) return false;
      const cs = cssOf(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || cs.visibility === 'collapse') {
        return false;
      }
      if (+cs.opacity <= .01) return false;
    }
    return true;
  }

  function opacityOf(node) {
    let op = 1;
    for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
      const value = parseFloat(cssOf(n).opacity);
      if (Number.isFinite(value)) op *= value;
      if (n.id === 'stage') break;
    }
    return op;
  }

  function blockOf(node, stage) {
    let n = node;
    while (n && n !== stage && n.tagName !== 'text') {
      const display = cssOf(n).display;
      if (!display.startsWith('inline')) {
        const par = n.parentElement;
        if (n.tagName === 'SPAN' && par && par !== stage &&
            /^(P|H1|H2|H3|H4|BLOCKQUOTE|LI|FIGCAPTION)$/.test(par.tagName)) {
          n = par;
          continue;
        }
        break;
      }
      n = n.parentElement;
    }
    return n || node;
  }

  function metrics(cs, size, text) {
    if (!metricCtx) metricCtx = document.createElement('canvas').getContext('2d');
    const transform = cs.textTransform;
    let shown = text;
    if (transform === 'uppercase') shown = shown.toUpperCase();
    else if (transform === 'lowercase') shown = shown.toLowerCase();
    const style = cs.fontStyle === 'italic' ? 'italic ' : '';
    const weight = cs.fontWeight || '400';
    metricCtx.font = `${style}${weight} ${size}px ${cs.fontFamily || 'sans-serif'}`;
    try { metricCtx.direction = cs.direction || 'ltr'; } catch (_) {}
    let m;
    try { m = metricCtx.measureText(shown); } catch (_) { m = null; }
    const fontAsc = (m && m.fontBoundingBoxAscent != null ? m.fontBoundingBoxAscent : size * .8);
    const fontDesc = (m && m.fontBoundingBoxDescent != null ? m.fontBoundingBoxDescent : size * .2);
    const inkAsc = (m && m.actualBoundingBoxAscent != null ? m.actualBoundingBoxAscent : fontAsc);
    const inkDesc = (m && m.actualBoundingBoxDescent != null ? m.actualBoundingBoxDescent : fontDesc);
    return {fontAsc, fontDesc, inkAsc, inkDesc};
  }

  /* Real glyph ink for each wrapped line of one text node, with word boxes. */
  function lineInkMetrics(node, cs, size, raw, rawRects, b, base) {
    const out = rawRects.map(() => ({asc: 0, desc: 0, has: false, words: []}));
    const fontH = base.fontAsc + base.fontDesc || size;
    const bases = rawRects.map(r => {
      const h = r.bottom - r.top;
      return r.top + (h - fontH) / 2 + base.fontAsc;
    });
    const re = /\S+/g;
    let m;
    while ((m = re.exec(raw))) {
      const range = document.createRange();
      try { range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length); }
      catch (_) { continue; }
      const qs = [...range.getClientRects()].filter(q => q.width > .5 && q.height > .5);
      if (!qs.length) continue;
      const mt = metrics(cs, size, m[0]);
      for (const q of qs) {
        let best = -1, bestOv = 0;
        rawRects.forEach((r, idx) => {
          const ov = Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top);
          if (ov > bestOv) { bestOv = ov; best = idx; }
        });
        if (best < 0) continue;
        const slot = out[best];
        slot.asc = Math.max(slot.asc, mt.inkAsc);
        slot.desc = Math.max(slot.desc, mt.inkDesc);
        slot.has = true;
        const y0 = (bases[best] - mt.inkAsc - b.r.top) / b.k;
        const y1 = (bases[best] + mt.inkDesc - b.r.top) / b.k;
        const x0 = (q.left - b.r.left) / b.k;
        const x1 = (q.right - b.r.left) / b.k;
        slot.words.push([Math.round(x0 * 10) / 10, Math.round(y0 * 10) / 10,
          Math.round(x1 * 10) / 10, Math.round(y1 * 10) / 10]);
      }
    }
    return out.map(slot => slot.has
      ? {inkAsc: slot.asc, inkDesc: slot.desc, has: true, words: slot.words}
      : {inkAsc: 0, inkDesc: 0, has: false, words: []});
  }

  /* The nearest visible panel (tinted, pictured or bordered box) around a text node. */
  function panelOf(node, b, rects) {
    if (panelCache.has(node)) return panelCache.get(node);
    const stage = b.st, k = b.k;
    let found = null;
    const uL = Math.min(...rects.map(q => q.left));
    const uT = Math.min(...rects.map(q => q.top));
    const uR = Math.max(...rects.map(q => q.right));
    const uB = Math.max(...rects.map(q => q.bottom));
    const uArea = Math.max(1, (uR - uL) * (uB - uT));
    for (let n = node; n && n !== stage && n.nodeType === 1; n = n.parentElement) {
      if (n.matches('button,input,textarea,select,a,svg,path,img')) continue;
      if (n.closest('.code') && !n.classList.contains('code')) continue;
      const cs = cssOf(n);
      if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity <= .01) continue;
      const r = n.getBoundingClientRect();
      const w = r.width / k, h = r.height / k;
      if (w < 8 || h < 8 || w > 1900 || h > 1060) continue;
      const ovW = Math.min(r.right, uR) - Math.max(r.left, uL);
      const ovH = Math.min(r.bottom, uB) - Math.max(r.top, uT);
      if (ovW <= 1 || ovH <= 1 || ovW * ovH < .35 * uArea) continue;
      const sides = [];
      for (const [key, side] of [['Top', 'top'], ['Right', 'right'],
        ['Bottom', 'bottom'], ['Left', 'left']]) {
        const bw = parseFloat(cs['border' + key + 'Width']) || 0;
        const col = rgba(cs['border' + key + 'Color']);
        const style = cs['border' + key + 'Style'];
        if (bw > 0 && style !== 'none' && style !== 'hidden' && col[3] > .05) sides.push(side);
      }
      const bg = rgba(cs.backgroundColor);
      const bgImage = cs.backgroundImage && cs.backgroundImage !== 'none';
      const hasBg = bg[3] > .02 || bgImage;
      if (!sides.length && !hasBg) continue;
      if (!sides.length && !bgImage) {
        let parentBg = null;
        for (let up = n.parentElement; up && up !== document.documentElement;
          up = up.parentElement) {
          const ucs = cssOf(up);
          if (ucs.backgroundImage && ucs.backgroundImage !== 'none') break;
          const uc = rgba(ucs.backgroundColor);
          if (uc[3] > .5) { parentBg = uc; break; }
        }
        if (parentBg && Math.abs(bg[0] - parentBg[0]) + Math.abs(bg[1] - parentBg[1])
            + Math.abs(bg[2] - parentBg[2]) < 18) continue;
      }
      const radStr = cs.borderTopLeftRadius || '0px';
      const rad = parseFloat(radStr) || 0;
      const pct = /%/.test(radStr);
      if ((pct && rad >= 35) || rad >= Math.min(w, h) * .35) continue;
      found = {
        box: rectSlide(b, r),
        sides: hasBg ? ['top', 'right', 'bottom', 'left'] : sides
      };
      break;
    }
    panelCache.set(node, found);
    return found;
  }

  function describeElement(node) {
    if (!node || node.nodeType !== 1) return 'something in front of it';
    const tag = node.tagName.toLowerCase();
    const cls = typeof node.className === 'string' ? node.className.split(/\s+/).filter(Boolean) : [];
    const id = node.id ? '#' + node.id : '';
    const base = (id || tag) + (cls.length && !id ? '.' + cls.slice(0, 2).join('.') : '');
    if (tag === 'img') return 'the picture ' + base;
    if (/^(path|rect|circle|ellipse|line|polyline|polygon|image|use)$/.test(tag)) {
      if (node.closest('.art,.va')) return 'the drawing';
      if (node.closest('.pic')) return 'the picture drawing';
      if (node.closest('.cht')) return 'the chart';
      return 'a drawn shape';
    }
    if (cls.some(c => /^(art|pic|va|cht|panel|curtain)$/.test(c))) return 'the ' + base;
    return base;
  }

  function painted(node) {
    if (!node || node.nodeType !== 1) return false;
    const tag = node.tagName.toLowerCase();
    if (tag === 'img' || tag === 'canvas' || tag === 'video') return true;
    if (/^(path|rect|circle|ellipse|line|polyline|polygon|image|use)$/.test(tag)) {
      const cs = cssOf(node);
      const fill = cs.fill, stroke = cs.stroke;
      const hasFill = fill && fill !== 'none' && fill !== 'rgba(0, 0, 0, 0)'
        && fill !== 'transparent' && +cs.fillOpacity > 0;
      const hasStroke = stroke && stroke !== 'none' && stroke !== 'rgba(0, 0, 0, 0)'
        && stroke !== 'transparent' && +cs.strokeOpacity > 0;
      return Boolean(hasFill || hasStroke);
    }
    const cs = cssOf(node);
    const bg = rgba(cs.backgroundColor);
    if (bg[3] > .02) return true;
    return Boolean(cs.backgroundImage && cs.backgroundImage !== 'none');
  }

  function isSvgShape(node) {
    return node && node.nodeType === 1
      && /^(path|rect|circle|ellipse|line|polyline|polygon|image|use)$/.test(node.tagName.toLowerCase());
  }

  function scanAtPoint(p, x, y) {
    const hits = document.elementsFromPoint(x, y);
    if (!hits.length) return {occ: null, art: false};
    let own = -1;
    for (let k = 0; k < hits.length; k++) {
      const h = hits[k];
      if (h === p || p.contains(h) || h.contains(p)) { own = k; break; }
    }
    if (own >= 0) {
      for (let k = 0; k < own; k++) {
        const h = hits[k];
        if (h === p || p.contains(h) || h.contains(p)) continue;
        if (painted(h)) return {occ: describeElement(h), art: false};
      }
      for (let k = own; k < hits.length; k++) {
        const h = hits[k];
        if (h === p || p.contains(h)) continue;
        if (isSvgShape(h) && h.closest('.art,.pic,.va,.cus') && painted(h)) {
          return {occ: null, art: true};
        }
      }
      return {occ: null, art: false};
    }
    for (const h of hits) {
      if (h === p || p.contains(h) || h.contains(p)) continue;
      if (painted(h)) return {occ: describeElement(h), art: false};
    }
    return {occ: null, art: false};
  }

  const CARD_SEL = '.vo,.side,.opts>li,.pts>li,.stp>li,.tbl td,.tbl th,.citem,' +
    '.cal-fig,.frame,.pic,.fig,.code,.quote,.one,.cmp,.bclock,.bside,.brk,.tal';

  let embeddedSet = null;
  function embeddedFamilies() {
    if (embeddedSet) return embeddedSet;
    const set = new Set();
    try {
      for (const f of document.fonts || []) {
        const name = String(f.family || '').replace(/^["']|["']$/g, '').trim().toLowerCase();
        if (name) set.add(name);
      }
    } catch (_) {}
    embeddedSet = set;
    return set;
  }
  function hasEmbeddedFamily(ff) {
    const set = embeddedFamilies();
    if (!set.size) return true;
    const fams = String(ff || '').split(',').map(s => s.trim()
      .replace(/^["']|["']$/g, '').toLowerCase()).filter(Boolean);
    return fams.length > 0 && set.has(fams[0]);
  }
  function shadowRect(rect, node) {
    let left = rect.left, top = rect.top, right = rect.right, bottom = rect.bottom;
    try {
      const bs = cssOf(node).boxShadow;
      if (bs && bs !== 'none') {
        for (const part of bs.split(/,(?![^(]*\))/)) {
          const vals = [];
          const re = /(-?\d*\.?\d+)px/g;
          let m;
          while ((m = re.exec(part))) vals.push(parseFloat(m[1]));
          if (vals.length < 2) continue;
          const x = vals[0] || 0, y = vals[1] || 0;
          const blur = vals.length > 2 ? vals[2] : 0;
          const spread = vals.length > 3 ? vals[3] : 0;
          const grow = Math.max(0, blur) + spread;
          left = Math.min(left, rect.left + x - grow);
          right = Math.max(right, rect.right + x + grow);
          top = Math.min(top, rect.top + y - grow);
          bottom = Math.max(bottom, rect.bottom + y + grow);
        }
      }
    } catch (_) {}
    return {left, top, right, bottom};
  }
  function shadowSlide(b, rect, node) {
    const sr = shadowRect(rect, node);
    return rectSlide(b, {left: sr.left, top: sr.top,
      width: sr.right - sr.left, height: sr.bottom - sr.top});
  }
  function hasPaint(e) {
    try {
      const cs = cssOf(e);
      const bg = rgba(cs.backgroundColor);
      if (bg[3] > .02) return true;
      if (cs.backgroundImage && cs.backgroundImage !== 'none') return true;
      if (cs.boxShadow && cs.boxShadow !== 'none') return true;
      return ['Top', 'Right', 'Bottom', 'Left'].some(side =>
        parseFloat(cs['border' + side + 'Width']) > 0);
    } catch (_) { return false; }
  }
  function cardGround(e) {
    const cs = cssOf(e);
    if (cs.backgroundImage && cs.backgroundImage !== 'none') return true;
    if (cs.boxShadow && cs.boxShadow !== 'none') return true;
    const bg = rgba(cs.backgroundColor);
    if (bg[3] <= .02) return false;
    let parentBg = null;
    for (let up = e.parentElement; up && up !== document.documentElement;
      up = up.parentElement) {
      const ucs = cssOf(up);
      if (ucs.backgroundImage && ucs.backgroundImage !== 'none') break;
      const uc = rgba(ucs.backgroundColor);
      if (uc[3] > .5) { parentBg = uc; break; }
    }
    if (parentBg && bg[3] > .5
        && Math.abs(bg[0] - parentBg[0]) + Math.abs(bg[1] - parentBg[1])
        + Math.abs(bg[2] - parentBg[2]) < 18) return false;
    return true;
  }
  function cardBorderSides(e) {
    const cs = cssOf(e);
    const sides = [];
    for (const [key, side] of [['Top', 'top'], ['Right', 'right'],
      ['Bottom', 'bottom'], ['Left', 'left']]) {
      const bw = parseFloat(cs['border' + key + 'Width']) || 0;
      const style = cs['border' + key + 'Style'];
      const col = rgba(cs['border' + key + 'Color']);
      if (bw > 0 && style !== 'none' && style !== 'hidden' && col[3] > .05) {
        sides.push(side);
      }
    }
    return sides;
  }
  /* A painted box (ground, clipping or visible borders) and the sides that show. */
  function cardInfoFor(e, b) {
    if (cardCache.has(e)) return cardCache.get(e);
    let found = null;
    if (e && e.nodeType === 1 && visible(e)) {
      const cs = cssOf(e);
      const r = e.getBoundingClientRect();
      const w = r.width / b.k, h = r.height / b.k;
      if (w >= 8 && h >= 8 && w < 1900 && h < 1060) {
        const clip = ['hidden', 'clip', 'scroll', 'auto'];
        const clipped = clip.includes(cs.overflowX) || clip.includes(cs.overflowY);
        const ground = cardGround(e);
        const borderSides = cardBorderSides(e);
        if (ground || clipped || borderSides.length) {
          found = {
            box: rectSlide(b, r),
            sides: (ground || clipped) ? ['top', 'right', 'bottom', 'left'] : borderSides
          };
        }
      }
    }
    cardCache.set(e, found);
    return found;
  }
  function mergeLineRects(rects) {
    const out = [];
    for (const q of rects) {
      if (q.width < .5 || q.height < .5) continue;
      let line = null;
      for (const g of out) {
        const ov = Math.min(g.bottom, q.bottom) - Math.max(g.top, q.top);
        if (ov > Math.min(g.bottom - g.top, q.bottom - q.top) * .55) { line = g; break; }
      }
      if (!line) out.push({left: q.left, right: q.right, top: q.top, bottom: q.bottom});
      else {
        line.left = Math.min(line.left, q.left); line.right = Math.max(line.right, q.right);
        line.top = Math.min(line.top, q.top); line.bottom = Math.max(line.bottom, q.bottom);
      }
    }
    return out;
  }
  function clipRect(p, stage, r) {
    let left = r.left, top = r.top, right = r.right, bottom = r.bottom;
    for (let n = p; n && n !== stage; n = n.parentElement) {
      if (n.nodeType !== 1) continue;
      // The slide clip is the slide boundary itself: text past it is an off-slide fault.
      if (n.classList && n.classList.contains('slide')) continue;
      const cs = cssOf(n);
      const ox = cs.overflowX, oy = cs.overflowY;
      if (ox === 'hidden' || ox === 'clip' || ox === 'scroll' || ox === 'auto') {
        const nr = n.getBoundingClientRect();
        left = Math.max(left, nr.left); right = Math.min(right, nr.right);
      }
      if (oy === 'hidden' || oy === 'clip' || oy === 'scroll' || oy === 'auto') {
        const nr = n.getBoundingClientRect();
        top = Math.max(top, nr.top); bottom = Math.min(bottom, nr.bottom);
      }
    }
    return {left, right, top, bottom};
  }
  function collectCards(b, el) {
    const list = [], els = [], seen = new Set();
    const add = e => {
      if (seen.has(e) || !visible(e) || !hasPaint(e)) return;
      const r = e.getBoundingClientRect();
      if (r.width < 4 || r.height < 4) return;
      seen.add(e); els.push(e);
      list.push({
        id: list.length, tag: e.tagName.toLowerCase(),
        cls: String(e.className || '').slice(0, 60),
        box: rectSlide(b, r), paint: shadowSlide(b, r, e),
        sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight,
        text: (e.textContent || '').trim().slice(0, 80)
      });
    };
    for (const e of el.querySelectorAll(CARD_SEL)) add(e);
    return {list, els, map: new Map(els.map((e, i) => [e, i]))};
  }
  function collectBoxes(b, el, tl) {
    const out = [];
    const roots = [el]; if (tl) roots.push(tl);
    for (const root of roots) {
      for (const e of [root, ...root.querySelectorAll('*')]) {
        if (e === el || e === tl) continue;
        if (e.closest('svg,.art,.va,.sr,.live,.chart-data,#chart-data')) continue;
        const txt = (e.textContent || '').trim();
        if (!txt || !hasPaint(e)) continue;
        if (!visible(e)) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 3 || r.height < 3) continue;
        const cs = cssOf(e);
        out.push({
          tag: e.tagName.toLowerCase(), cls: String(e.className || '').slice(0, 60),
          box: rectSlide(b, r), paint: shadowSlide(b, r, e),
          sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight,
          ovX: cs.overflowX, ovY: cs.overflowY,
          cardish: e.matches(CARD_SEL) || ['TD', 'TH', 'LI'].includes(e.tagName),
          text: txt.slice(0, 60)
        });
      }
    }
    return out;
  }
  function collectTruncated(b, el, tl) {
    const out = [], seen = new Set();
    const roots = [el]; if (tl) roots.push(tl);
    for (const root of roots) {
      for (const e of [root, ...root.querySelectorAll('*')]) {
        if (e === el || e === tl) continue;
        if (e.closest('svg,.sr,.live,.chart-data,#chart-data,[aria-hidden="true"]'))
          continue;
        const txt = (e.textContent || '').trim();
        if (!txt) continue;
        const cs = cssOf(e);
        if (cs.display === 'none' || cs.visibility === 'hidden' ||
            +cs.opacity <= .01) continue;
        const overX = e.scrollWidth > e.clientWidth + 1;
        const overY = e.scrollHeight > e.clientHeight + 1;
        if (!overX && !overY) continue;
        if (!visible(e)) continue;
        const clamp = cs.webkitLineClamp && cs.webkitLineClamp !== 'none';
        const ell = cs.textOverflow === 'ellipsis' ||
          cs.textOverflowX === 'ellipsis' || clamp;
        const clipX = ['hidden', 'clip', 'scroll', 'auto'].includes(cs.overflowX);
        const clipY = ['hidden', 'clip', 'scroll', 'auto'].includes(cs.overflowY);
        const hor = overX && (ell || clipX);
        const ver = overY && (ell || clamp || clipY);
        if (!hor && !ver) continue;
        const hasOwnText = [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
        if (!hasOwnText && !ell && e.children.length > 1) continue;
        const r = e.getBoundingClientRect();
        if (r.width < 2 || r.height < 2) continue;
        const key = `${e.tagName}:${e.className}:${Math.round(r.x)}:${Math.round(r.y)}:${txt.slice(0, 40)}`;
        if (seen.has(key)) continue; seen.add(key);
        out.push({
          tag: e.tagName.toLowerCase(), cls: String(e.className || '').slice(0, 60),
          text: txt.slice(0, 80), box: rectSlide(b, r),
          mode: (ell && (overX || overY)) ? 'ellipsis' : 'clip',
          sw: e.scrollWidth, cw: e.clientWidth, sh: e.scrollHeight, ch: e.clientHeight
        });
      }
    }
    return out;
  }
  function collectWidgets(b, el, tl) {
    const out = [], seen = new Set();
    const sel = '.cd b, .clock, .at, .vo .bar b, .tal .cnt, .tal b, .cn, .pin, ' +
      '.stp .n, .bbtns .go, .bbtns .plus, .cnt';
    const push = (root, nav) => {
      for (const e of root.querySelectorAll(sel)) {
        if (!visible(e) || seen.has(e)) continue;
        const txt = (e.textContent || '').trim();
        if (!txt || !/[\d\u0660-\u0669\u06F0-\u06F9]/.test(txt)) continue;
        seen.add(e);
        out.push({ what: String(e.className || e.tagName).slice(0, 30), nav,
          text: txt.slice(0, 60), box: rectSlide(b, e.getBoundingClientRect()) });
      }
    };
    push(el, false);
    if (tl) push(tl, true);
    return out;
  }
  function collectChrome(b, el, tl) {
    const out = [], keys = new Set();
    const add = (kind, text, box) => {
      const value = String(text || '').replace(/\s+/g, ' ').trim();
      if (!value) return;
      const key = kind + '|' + value;
      if (keys.has(key)) return;
      keys.add(key); out.push({kind, text: value.slice(0, 240), box});
    };
    try { add('page title', document.title, null); } catch (_) {}
    const roots = [el]; if (tl) roots.push(tl);
    for (const root of roots) {
      for (const e of root.querySelectorAll('[aria-label],[title],.sr,.live')) {
        const r = e.getBoundingClientRect();
        const box = r.width > 0 || r.height > 0 ? rectSlide(b, r) : null;
        const aria = e.getAttribute('aria-label');
        if (aria) add('label', aria, box);
        const ttl = e.getAttribute('title');
        if (ttl) add('title', ttl, box);
        if (e.matches('.sr')) add('screen reader text', e.textContent, box);
        else if (e.matches('.live')) add('live text', e.textContent, box);
      }
    }
    return out;
  }
  function wordLines(root) {
    const lines = [];
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walker.nextNode(); node; node = walker.nextNode()) {
      const raw = node.textContent || '';
      if (!raw.trim()) continue;
      const p = node.parentElement;
      if (!p || !visible(p)) continue;
      const re = /\S+/g;
      let m;
      while ((m = re.exec(raw))) {
        const range = document.createRange();
        try { range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length); }
        catch (_) { continue; }
        const rects = [...range.getClientRects()].filter(q => q.width > .5 && q.height > .5);
        if (!rects.length) continue;
        const q = rects[0];
        let line = null;
        for (const g of lines) {
          const ov = Math.min(g.bottom, q.bottom) - Math.max(g.top, q.top);
          if (ov > Math.min(g.bottom - g.top, q.bottom - q.top) * .55) { line = g; break; }
        }
        if (!line) lines.push({left: q.left, right: q.right, top: q.top, bottom: q.bottom, words: 1});
        else {
          line.left = Math.min(line.left, q.left); line.right = Math.max(line.right, q.right);
          line.top = Math.min(line.top, q.top); line.bottom = Math.max(line.bottom, q.bottom);
          line.words++;
        }
      }
    }
    lines.sort((a, b) => a.top - b.top);
    return lines;
  }
  function collectWidows(b, el, tl) {
    const out = [];
    const roots = [el]; if (tl) roots.push(tl);
    for (const root of roots) {
      for (const e of root.querySelectorAll('h1,h2')) {
        if (!visible(e) || e.closest('.art,.va,.cht')) continue;
        if (e.querySelector('br')) continue;
        const blockKids = [...e.children].some(c => {
          const d = cssOf(c).display;
          return d === 'block' || d === 'flex' || d === 'grid' || d === 'list-item';
        });
        if (blockKids) continue;
        const lines = wordLines(e);
        if (lines.length < 2) continue;
        const last = lines[lines.length - 1];
        if (last.words !== 1) continue;
        out.push({
          text: (e.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 100),
          box: rectSlide(b, e.getBoundingClientRect()),
          line: rectSlide(b, {left: last.left, top: last.top,
            width: last.right - last.left, height: last.bottom - last.top})
        });
      }
    }
    return out;
  }

  function collectText(b, el, tl, cards) {
    const stage = b.st;
    const out = [];
    const blocks = new Map();
    const roots = [el];
    if (tl && visible(tl) && cssOf(tl).display !== 'none') roots.push(tl);
    roots.forEach((root, navIndex) => {
      const nav = navIndex === 1;
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const raw = node.textContent || '';
        if (!raw.trim()) continue;
        const p = node.parentElement;
        if (!p || !visible(p)) continue;
        if (p.closest('style,script,.sr,.live,.chart-data,#chart-data,[aria-hidden="true"]')) {
          continue;
        }
        const cs = cssOf(p);
        const svg = p.closest('svg');
        let scale = 1;
        if (svg && p.getScreenCTM) {
          const m = p.getScreenCTM();
          if (m) scale = Math.hypot(m.a, m.b) / b.k;
        }
        const size = parseFloat(cs.fontSize) * scale;
        const m = metrics(cs, size, raw.trim());
        let rawRects;
        let svgBaseY = null;
        if (svg) {
          let got = false;
          try {
            if (p.getStartPositionOfChar) {
              const sp = p.getStartPositionOfChar(0);
              const ctm0 = p.getScreenCTM ? p.getScreenCTM() : null;
              if (ctm0) {
                const bp = new DOMPoint(sp.x, sp.y).matrixTransform(ctm0);
                svgBaseY = bp.y;
              }
            }
            const bb = p.getBBox ? p.getBBox() : null;
            const ctm = p.getScreenCTM ? p.getScreenCTM() : null;
            if (bb && bb.width > 0 && bb.height > 0 && ctm) {
              const pts = [[bb.x, bb.y], [bb.x + bb.width, bb.y],
                [bb.x, bb.y + bb.height], [bb.x + bb.width, bb.y + bb.height]]
                .map(xy => new DOMPoint(xy[0], xy[1]).matrixTransform(ctm));
              const left = Math.min(...pts.map(t => t.x));
              const right = Math.max(...pts.map(t => t.x));
              const top = Math.min(...pts.map(t => t.y));
              const bottom = Math.max(...pts.map(t => t.y));
              if (right - left >= 1 && bottom - top >= 1) {
                rawRects = [{left, right, top, bottom}];
                got = true;
              }
            }
          } catch (_) {}
          if (!got) {
            const qb = p.getBoundingClientRect();
            rawRects = qb.width >= 2 && qb.height >= 1
              ? [{left: qb.left, right: qb.right, top: qb.top, bottom: qb.bottom}] : [];
          }
        } else {
          const range = document.createRange();
          range.selectNodeContents(node);
          const pieces = [...range.getClientRects()].filter(q => q.width >= 1 && q.height >= 1)
            .map(q => ({left: q.left, right: q.right, top: q.top, bottom: q.bottom}));
          rawRects = mergeLineRects(pieces);
        }
        if (!rawRects.length) continue;
        const lineMets = !svg && rawRects.length > 1
          ? lineInkMetrics(node, cs, size, raw, rawRects, b, m) : null;
        const panel = svg ? null : panelOf(p, b, rawRects);
        const block = blockOf(p, stage);
        if (!blocks.has(block)) blocks.set(block, String(blocks.size));
        const blockId = blocks.get(block);
        const miss = Boolean(p.closest('.miss'));
        const art = Boolean(p.closest('.art,.pic,.va'));
        const src = Boolean(p.closest('.src,.names,.brand-foot'));
        const code = Boolean(p.closest('.code'));
        const kit = Boolean(p.closest('.vnote,.tal,.cd,.knb,.bclock,.bbtns,' +
          '.bside .state,.bside .cont,.sl .lab,.opts .mark,' +
          '.opts .kick,.h .kick,.cnt,.sr,.live')) ||
          (Boolean(svg) && raw.trim() === 'no value');
        const own = [];
        if (cards && cards.map) {
          for (let n = p; n && n !== stage; n = n.parentElement) {
            const idx = cards.map.get(n);
            if (idx !== undefined) own.push(idx);
          }
          own.reverse();
        }
        let cardInfo = null;
        if (own.length) cardInfo = cardInfoFor(cards.els[own[own.length - 1]], b);
        if (!cardInfo) {
          const touches = n => {
            const nr = n.getBoundingClientRect();
            return rawRects.some(q =>
              Math.min(q.right, nr.right) - Math.max(q.left, nr.left) > 1 &&
              Math.min(q.bottom, nr.bottom) - Math.max(q.top, nr.top) > 1);
          };
          for (let n = p; n && n !== stage; n = n.parentElement) {
            if (n.nodeType !== 1) continue;
            if (n.matches('button,input,textarea,select,a,svg,path,img')) continue;
            const info = cardInfoFor(n, b);
            if (info && touches(n)) { cardInfo = info; break; }
          }
        }
        const cardBox = cardInfo ? cardInfo.box : null;
        const cardSides = cardInfo ? cardInfo.sides : null;
        rawRects = rawRects.map(q => {
          const clipped = clipRect(p, stage, q);
          return {left: clipped.left, right: clipped.right,
            top: clipped.top, bottom: clipped.bottom};
        }).filter(q => q.right - q.left >= 1 && q.bottom - q.top >= 1);
        if (!rawRects.length) continue;
        const colorText = svg && p.tagName.toLowerCase() === 'text'
          ? (cs.fill && cs.fill !== 'none' ? cs.fill : cs.color)
          : cs.color;
        const col = rgba(colorText);
        const op = opacityOf(p);
        const bold = parseInt(cs.fontWeight, 10) >= 600;
        const lsRaw = cs.letterSpacing;
        const ls = !lsRaw || lsRaw === 'normal' ? 0 : (parseFloat(lsRaw) || 0);
        const ff = cs.fontFamily || '';
        const noEmbed = !hasEmbeddedFamily(ff);
        rawRects.forEach((clip, lineIdx) => {
          const x = (clip.left - b.r.left) / b.k;
          const r = (clip.right - b.r.left) / b.k;
          const topLine = (clip.top - b.r.top) / b.k;
          const bottomLine = (clip.bottom - b.r.top) / b.k;
          const lineH = bottomLine - topLine;
          const fontH = m.fontAsc + m.fontDesc || size;
          const baseY = topLine + (lineH - fontH) / 2 + m.fontAsc;
          const lm = lineMets && lineMets[lineIdx] && lineMets[lineIdx].has
            ? lineMets[lineIdx] : m;
          let top = baseY - lm.inkAsc;
          let bottom = baseY + lm.inkDesc;
          if (svg) {
            top = topLine;
            bottom = bottomLine;
            if (svgBaseY != null) {
              const baseStage = (svgBaseY - b.r.top) / b.k;
              const inkTop = baseStage - m.inkAsc;
              const inkBottom = baseStage + m.inkDesc;
              if (inkBottom > inkTop && inkBottom - inkTop <= lineH * 1.4 + 4) {
                top = inkTop;
                bottom = inkBottom;
              }
            }
          } else if (!(bottom > top)) {
            top = topLine;
            bottom = bottomLine;
          }
          let occ = null, artHit = false;
          const q = {left: clip.left, top: clip.top, width: clip.right - clip.left,
            height: clip.bottom - clip.top};
          if (!miss && q.width > 4) {
            const samples = [[.1, .3], [.5, .3], [.9, .3], [.1, .7], [.5, .7], [.9, .7]];
            for (const [fx, fy] of samples) {
              const px = q.left + q.width * fx, py = q.top + q.height * fy;
              const hit = scanAtPoint(p, px, py);
              if (hit.occ && !occ) occ = hit.occ;
              if (hit.art) artHit = true;
            }
          }
          let overBox = false;
          if (cardBox && cardSides) {
            if (cardSides.includes('left') && x < cardBox.x - 3) overBox = true;
            if (cardSides.includes('right') && r > cardBox.x + cardBox.w + 3) overBox = true;
            if (cardSides.includes('top') && top < cardBox.y - 3) overBox = true;
            if (cardSides.includes('bottom') && bottom > cardBox.y + cardBox.h + 3) overBox = true;
          }
          out.push({
            t: raw.trim().slice(0, 240),
            full: raw.trim(),
            b: blockId, nav, art, src, miss, code,
            sz: Math.round(size * 10) / 10,
            bold, col, op, ls, ff, noEmbed, own, kit,
            x, r, y: top, d: bottom,
            line: {x, y: topLine, w: r - x, h: lineH},
            base: baseY,
            words: lineMets && lineMets[lineIdx] ? lineMets[lineIdx].words : null,
            shadow: Boolean(cs.textShadow && cs.textShadow !== 'none'),
            card: cardBox,
            cardSides,
            panel,
            svg: Boolean(svg),
            overBox,
            occ: occ || '',
            artHit
          });
        });
      }
    });
    return out;
  }

  function svgPoint(svg, el, x, y) {
    const b = stageBox();
    try {
      const ctm = el.getScreenCTM ? el.getScreenCTM() : null;
      const p = new DOMPoint(x, y);
      const q = ctm ? p.matrixTransform(ctm) : p;
      return {x: (q.x - b.r.left) / b.k, y: (q.y - b.r.top) / b.k};
    } catch (_) {
      return {x, y};
    }
  }

  function parsePath(el) {
    const d = el.getAttribute('d') || '';
    const runs = [];
    let cur = [];
    const parts = d.match(/[MLml][^MLml]*/g) || [];
    for (const part of parts) {
      const cmd = part[0];
      const nums = (part.slice(1).match(/-?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?/gi) || [])
        .map(Number);
      for (let k = 0; k + 1 < nums.length; k += 2) {
        const pt = svgPoint(el.closest('svg'), el, nums[k], nums[k + 1]);
        if (cmd === 'M' || cmd === 'm') {
          if (cur.length) runs.push(cur);
          cur = [pt];
        } else cur.push(pt);
      }
    }
    if (cur.length) runs.push(cur);
    return runs;
  }

  function boxFromBBox(svg, el) {
    try {
      const bb = el.getBBox();
      const pts = [
        svgPoint(svg, el, bb.x, bb.y),
        svgPoint(svg, el, bb.x + bb.width, bb.y),
        svgPoint(svg, el, bb.x, bb.y + bb.height),
        svgPoint(svg, el, bb.x + bb.width, bb.y + bb.height)
      ];
      const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
      const x = Math.min(...xs), y = Math.min(...ys);
      return {x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y};
    } catch (_) {
      return null;
    }
  }

  const SCALE_WORDS = {
    'k': 1e3, 'thousand': 1e3, 'tsd': 1e3, 'tausend': 1e3,
    'million': 1e6, 'millions': 1e6, 'mio': 1e6, 'mio.': 1e6, 'mn': 1e6, 'mln': 1e6,
    'millon': 1e6, 'millón': 1e6, 'millónes': 1e6, 'millones': 1e6,
    'millionen': 1e6, 'millions': 1e6,
    'million': 1e6, 'milyon': 1e6, 'مليون': 1e6, 'ملايين': 1e6,
    'b': 1e9, 'bn': 1e9, 'billion': 1e9, 'billions': 1e9, 'billionen': 1e9,
    'mrd': 1e9, 'mrd.': 1e9, 'milliard': 1e9, 'milliards': 1e9,
    'milliarden': 1e9, 'مليار': 1e9, 'مليارات': 1e9,
    't': 1e12, 'trillion': 1e12, 'trillions': 1e12, 'trillionen': 1e12
  };
  function numberValue(text) {
    let raw = String(text || '').trim()
      .replace(/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, '').trim();
    if (!raw) return null;
    const flat = raw.replace(/[\u00a0\u202f\u2009]/g, ' ');
    const m = flat.match(/^([-+\u2212]?\s*[€$£¥]?\s*[\d\u0660-\u0669\u06F0-\u06F9][\d\u0660-\u0669\u06F0-\u06F9.,\u066B\u066C '\u2019]*)([\s\S]*)$/);
    if (!m) return null;
    let numText = m[1].replace(/[\s'\u2019]+$/, '');
    let rest = (m[2] || '').trim();
    if (!/[\d\u0660-\u0669\u06F0-\u06F9]/.test(numText)) return null;
    let compact = 1;
    const word = rest.match(/^([A-Za-z\u00C0-\u024F\u0600-\u06FF.]+)/);
    if (word) {
      const token = word[1].toLowerCase();
      if (SCALE_WORDS[token]) compact = SCALE_WORDS[token];
      else if (token.length === 1 && SCALE_WORDS[token]) compact = SCALE_WORDS[token];
    }
    const reader = typeof readNumber === 'function' ? readNumber
      : (typeof KIT !== 'undefined' && KIT && typeof KIT.readNumber === 'function'
        ? KIT.readNumber : null);
    let n = null;
    try { n = reader ? reader(numText) : null; } catch (_) { n = null; }
    if (n == null || !Number.isFinite(n)) {
      const cleaned = numText.replace(/[^\d.,\-+\u2212\u0660-\u0669\u066B\u066C]/g, '')
        .replace(/[\u0660-\u0669]/g, c => String(c.charCodeAt(0) - 0x0660))
        .replace(/\u066B/g, '.').replace(/\u066C/g, ',')
        .replace(/\u2212/g, '-');
      const num = Number(cleaned.replace(/,/g, ''));
      if (Number.isFinite(num)) n = num;
    }
    return n == null || !Number.isFinite(n) ? null : n * compact;
  }

  function resolveColour(el, expr) {
    const probe = document.createElement('span');
    probe.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden';
    probe.style.color = expr;
    el.appendChild(probe);
    let out = '';
    try { out = getComputedStyle(probe).color; } catch (_) {}
    probe.remove();
    return out;
  }
  function patternColours(svg, fill) {
    const m = /url\(["']?#([^"')]+)/.exec(fill || '');
    if (!m) return [];
    let pat = null;
    try { pat = svg.querySelector('#' + (window.CSS && CSS.escape ? CSS.escape(m[1]) : m[1])); }
    catch (_) {}
    if (!pat) pat = document.getElementById(m[1]);
    if (!pat) return [];
    const out = [];
    for (const ch of pat.querySelectorAll('rect,line,path,circle,ellipse,polygon')) {
      const cs = cssOf(ch);
      for (const v of [cs.fill, cs.stroke]) {
        if (v && v !== 'none' && !/^rgba\(0, 0, 0, 0\)$/.test(v)) out.push(v);
      }
    }
    return out.slice(0, 6);
  }
  function markColours(node, svg) {
    const cs = cssOf(node);
    const num = (v, d) => Number.isFinite(v) ? v : d;
    return {
      fill: cs.fill || 'none',
      fillOpacity: num(parseFloat(cs.fillOpacity), 1),
      stroke: cs.stroke || 'none',
      strokeOpacity: num(parseFloat(cs.strokeOpacity), 1),
      strokeWidth: num(parseFloat(cs.strokeWidth), 0),
      pattern: patternColours(svg, cs.fill)
    };
  }

  function collectChart(b, el) {
    const svg = el.querySelector('.cht');
    if (!svg) return null;
    const texts = [...svg.querySelectorAll('text')].map(t => {
      const q = t.getBoundingClientRect();
      const cs = cssOf(t);
      const text = (t.textContent || '').trim();
      return {
        text,
        num: numberValue(text),
        tip: t.getAttribute('data-full') || '',
        cls: String(t.getAttribute('class') || ''),
        anchor: t.getAttribute('text-anchor') || 'middle',
        size: parseFloat(cs.fontSize) || 0,
        box: rectSlide(b, q)
      };
    }).filter(t => t.text || t.tip);
    const bars = [...svg.querySelectorAll('rect,path')]
      .filter(node => {
        const cls = String(node.getAttribute('class') || '');
        return /(^|\s)g[xy](\s|$)/.test(cls);
      })
      .map(node => ({
        cls: String(node.getAttribute('class') || ''),
        box: boxFromBBox(svg, node),
        attrs: {
          x: node.getAttribute('x'), y: node.getAttribute('y'),
          width: node.getAttribute('width'), height: node.getAttribute('height')
        },
        ...markColours(node, svg)
      })).filter(bar => bar.box);
    const lines = [...svg.querySelectorAll('path.dr')].map(path => {
      const cs = cssOf(path);
      return {
        runs: parsePath(path),
        stroke: cs.stroke,
        strokeOpacity: Number.isFinite(parseFloat(cs.strokeOpacity))
          ? parseFloat(cs.strokeOpacity) : 1,
        dash: cs.strokeDasharray || 'none',
        width: parseFloat(cs.strokeWidth) || 0
      };
    });
    const allNodes = [...svg.querySelectorAll('*')];
    const bad = [];
    for (const node of allNodes) {
      for (const attr of [...node.attributes]) {
        if (/^(d|x|y|x1|x2|y1|y2|cx|cy|r|width|height|points|transform)$/.test(attr.name)
            && /NaN|Infinity|undefined/.test(attr.value)) {
          bad.push({tag: node.tagName.toLowerCase(), attr: attr.name, value: attr.value.slice(0, 80)});
        }
      }
    }
    const markers = [...svg.querySelectorAll('.mk circle')].map(node => {
      const q = node.getBoundingClientRect();
      return {
        cx: (q.left + q.width / 2 - b.r.left) / b.k,
        cy: (q.top + q.height / 2 - b.r.top) / b.k,
        r: q.width / 2 / b.k,
        fill: cssOf(node).fill
      };
    });
    let ground = '';
    try { ground = resolveColour(el, 'var(--panel, var(--bg))'); } catch (_) {}
    if (!/^rgba?\(/.test(ground)) {
      try { ground = cssOf(el).backgroundColor; } catch (_) {}
    }
    return {
      svg: rectSlide(b, svg.getBoundingClientRect()),
      texts, bars, lines, bad, markers, ground,
      rtl: Boolean(svg.closest('[dir="rtl"]')) || (KIT.D && KIT.D.dir === 'rtl')
    };
  }

  function collectMisc(b, el, tl, cards) {
    const over = [...el.querySelectorAll('[data-over="1"]')].map(node => ({
      tag: node.tagName.toLowerCase(),
      cls: String(node.className || '').slice(0, 60),
      text: (node.innerText || node.textContent || '').trim().slice(0, 80),
      box: rectSlide(b, node.getBoundingClientRect()),
      limit: node.dataset.limit === '1'
    }));
    const miss = [...el.querySelectorAll('.art.miss,.miss')].map(node => ({
      text: (node.textContent || '').trim().slice(0, 120),
      box: rectSlide(b, node.getBoundingClientRect())
    }));
    const imgs = [...el.querySelectorAll('img')].filter(img => visible(img)).map(img => {
      const srcAttr = String(img.getAttribute('src') || '');
      const file = assetPath(srcAttr);
      const cs = cssOf(img);
      return {
        ok: img.complete && img.naturalWidth > 0,
        src: srcAttr.slice(0, 120),
        alt: String(img.getAttribute('alt') || '').slice(0, 80),
        box: rectSlide(b, img.getBoundingClientRect()),
        nw: img.naturalWidth || 0,
        nh: img.naturalHeight || 0,
        fit: cs.objectFit || 'fill',
        file,
        svg: /^data:image\/svg\+xml/i.test(srcAttr) || /\.svg$/i.test(file),
        logo: img.classList.contains('brand-img') ||
          !!img.closest('.brand-logo,.brand-corner,.brand-logo-mini,.brand-logo-hero'),
        pixelated: /pixelated|crisp/i.test(cs.imageRendering || '')
      };
    });
    const labels = [];
    const req = [
      ['.vo h3', 'vote option heading'],
      ['.pts h3', 'point heading'],
      ['.stp h3', 'step heading'],
      ['.opts .t', 'quiz option'],
      ['.side h3', 'compare side heading'],
      ['.side .val b', 'compare value'],
      ['.one .big b', 'number value']
    ];
    for (const [sel, what] of req) {
      el.querySelectorAll(sel).forEach((node, k) => {
        if (visible(node) && !(node.textContent || '').trim()) {
          labels.push({what, k: k + 1, box: rectSlide(b, node.getBoundingClientRect())});
        }
      });
    }
    const squareRules = squareRulesList();
    const squareOf = e => {
      const st = e.style;
      if (st && st.width && st.height) {
        const norm = v => String(v).trim().toLowerCase().replace(/\s+/g, '');
        if (norm(st.width) === norm(st.height)) return true;
      }
      for (const sel of squareRules) {
        try { if (e.matches(sel)) return true; } catch (_) {}
      }
      return false;
    };
    const buttons = [];
    for (const e of el.querySelectorAll('button,[role="button"]')) {
      if (!visible(e)) continue;
      if (e.getAttribute('role') === 'slider') continue;
      if (e.closest('svg,.sr,.live')) continue;
      const r = e.getBoundingClientRect();
      if (r.width / b.k < 4 || r.height / b.k < 4) continue;
      const cs = cssOf(e);
      buttons.push({
        tag: e.tagName.toLowerCase(),
        cls: String(e.className || '').slice(0, 60),
        text: (e.innerText || '').trim().slice(0, 40),
        label: String(e.getAttribute('aria-label') || '').slice(0, 40),
        box: rectSlide(b, r), w: r.width / b.k, h: r.height / b.k,
        radius: cs.borderTopLeftRadius || '0px',
        aspect: cs.aspectRatio || 'auto',
        square: squareOf(e),
        display: cs.display
      });
    }
    const emptyShapes = [];
    for (const e of el.querySelectorAll('*')) {
      const tag = e.tagName.toLowerCase();
      if (/^(img|svg|canvas|video|picture|iframe|input|select|textarea|source|button|a)$/.test(tag)) {
        continue;
      }
      if (e.closest('svg,.sr,.live,.chart-data,#chart-data,button,[role="button"],[role="slider"],.knb')) continue;
      if (!visible(e)) continue;
      const cs = cssOf(e);
      let sides = 0;
      for (const key of ['Top', 'Right', 'Bottom', 'Left']) {
        const bw = parseFloat(cs['border' + key + 'Width']) || 0;
        const col = rgba(cs['border' + key + 'Color']);
        const st = cs['border' + key + 'Style'];
        if (bw > 0 && st !== 'none' && st !== 'hidden' && col[3] > .05) sides++;
      }
      const rad = parseFloat(cs.borderTopLeftRadius) || 0;
      if (!sides) continue;
      if (sides === 1 && rad < 4) continue;
      const r = e.getBoundingClientRect();
      const w = r.width / b.k, h = r.height / b.k;
      if (w < 6 || h < 6) continue;
      if ((e.innerText || e.textContent || '').trim()) continue;
      if (e.querySelector('img,svg,canvas,video,picture,iframe,input,select,textarea')) {
        continue;
      }
      let pseudo = false;
      for (const pn of ['::before', '::after']) {
        let pc = null;
        try { pc = getComputedStyle(e, pn); } catch (_) {}
        if (pc && pc.content && pc.content !== 'none' && pc.content !== 'normal'
            && pc.content !== '""') pseudo = true;
      }
      if (pseudo) continue;
      emptyShapes.push({
        tag, cls: String(e.className || '').slice(0, 60), box: rectSlide(b, r),
        radius: rad, sides
      });
    }
    let timeline = null;
    if (tl && visible(tl)) {
      const r = tl.getBoundingClientRect();
      if (r.width > 1 && r.height > 1) timeline = rectSlide(b, r);
    }
    const vote = el.classList.contains('t-vote') ? {
      shown: el.classList.contains('rev'),
      ex: el.classList.contains('ex'),
      tie: el.classList.contains('tie'),
      pcts: [...el.querySelectorAll('.vo .bar b')].map((node, k) => ({
        text: (node.textContent || '').trim(),
        num: numberValue(node.textContent || ''),
        cls: String(node.className || ''),
        box: rectSlide(b, node.getBoundingClientRect())
      })),
      note: (el.querySelector('.vnote')?.innerText || '').trim()
    } : null;
    return {
      over, miss, imgs, labels, vote, buttons, emptyShapes, timeline,
      cards: cards ? cards.list : [],
      boxes: collectBoxes(b, el, tl),
      truncated: collectTruncated(b, el, tl),
      widgets: collectWidgets(b, el, tl),
      chrome: collectChrome(b, el, tl),
      widows: collectWidows(b, el, tl),
      brokenClass: el.classList.contains('broken'),
      empty: !(el.innerText || '').trim() && !el.querySelector('svg,img,canvas'),
      dataOver: el.dataset.over === '1'
    };
  }

  return {
    info() {
      const clean = value => {
        try { return JSON.parse(JSON.stringify(value)); } catch (_) { return {}; }
      };
      return {
        ids: (KIT.els || []).map(el => el.id),
        main: KIT.MAIN,
        len: (KIT.L || []).length,
        rtl: Boolean(KIT.D && KIT.D.dir === 'rtl'),
        locale: (KIT.D && KIT.D.locale) || 'en-US',
        deck: clean(KIT.D || {}),
        slides: clean(KIT.L || []),
        facts: clean(KIT.F || {}),
        problems: clean(KIT.problems || []),
        has: {
          setShort: typeof KIT.setShort === 'function',
          curtain: typeof KIT.curtainUp === 'function',
          jump: typeof KIT.jumpBack === 'function',
          panel: typeof KIT.panelOpen === 'function',
          presenter: typeof presenter === 'function'
        }
      };
    },

    slide(i) {
      csCache = new Map();
      panelCache = new Map();
      cardCache = new Map();
      const b = stageBox();
      if (!b) return null;
      const el = KIT.els && KIT.els[i];
      if (!el) return null;
      const tl = document.getElementById('tl');
      const cards = collectCards(b, el);
      return {
        i,
        id: el.id,
        type: (KIT.L[i] && KIT.L[i].type) || '',
        locale: (KIT.D && KIT.D.locale) || 'en-US',
        lang: (KIT.D && KIT.D.lang) || '',
        dir: (KIT.D && KIT.D.dir) || 'ltr',
        stage: {x: b.r.left, y: b.r.top, w: b.r.width, h: b.r.height, scale: b.k},
        viewport: {w: innerWidth, h: innerHeight, dpr: devicePixelRatio},
        texts: collectText(b, el, tl, cards),
        chart: collectChart(b, el),
        misc: collectMisc(b, el, tl, cards),
        state: (() => {
          try { return KIT.state(); } catch (_) { return {}; }
        })()
      };
    },

    layout(i) {
      csCache = new Map();
      panelCache = new Map();
      cardCache = new Map();
      const b = stageBox();
      if (!b) return null;
      const el = KIT.els && KIT.els[i];
      if (!el) return null;
      const tl = document.getElementById('tl');
      const cards = collectCards(b, el);
      return {
        i,
        id: el.id,
        type: (KIT.L[i] && KIT.L[i].type) || '',
        locale: (KIT.D && KIT.D.locale) || 'en-US',
        lang: (KIT.D && KIT.D.lang) || '',
        dir: (KIT.D && KIT.D.dir) || 'ltr',
        stage: {x: b.r.left, y: b.r.top, w: b.r.width, h: b.r.height, scale: b.k},
        viewport: {w: innerWidth, h: innerHeight, dpr: devicePixelRatio},
        texts: collectText(b, el, tl, cards),
        chart: collectChart(b, el),
        misc: {
          cards: cards.list,
          dataOver: el.dataset.over === '1'
        }
      };
    },

    setTextHidden(on) {
      const id = '__measure-hide-text';
      let style = document.getElementById(id);
      if (!style) {
        style = document.createElement('style');
        style.id = id;
        style.textContent =
          'html.__measure-mt #stage,html.__measure-mt #tl{-webkit-text-fill-color:transparent!important}' +
          'html.__measure-mt #stage *,html.__measure-mt #tl *{-webkit-text-fill-color:transparent!important;' +
          'text-shadow:none!important;text-decoration-color:transparent!important;' +
          'transition:none!important;animation:none!important}' +
          'html.__measure-mt #stage svg text,html.__measure-mt #tl svg text,' +
          'html.__measure-mt #stage svg text *,html.__measure-mt #tl svg text *{fill:transparent!important;stroke:transparent!important}' +
          'html.__measure-mt #stage *::before,html.__measure-mt #stage *::after,' +
          'html.__measure-mt #tl *::before,html.__measure-mt #tl *::after{-webkit-text-fill-color:transparent!important}';
        document.head.append(style);
      }
      document.documentElement.classList.toggle('__measure-mt', !!on);
    },

    setTextMask(on) {
      const id = '__measure-mask-text';
      let style = document.getElementById(id);
      if (!style) {
        style = document.createElement('style');
        style.id = id;
        style.textContent =
          'html.__measure-gt #stage,html.__measure-gt #tl{-webkit-text-fill-color:#ff00ff!important}' +
          'html.__measure-gt #stage *,html.__measure-gt #tl *{-webkit-text-fill-color:#ff00ff!important;' +
          'text-shadow:none!important;text-decoration-color:#ff00ff!important;' +
          'transition:none!important;animation:none!important}' +
          'html.__measure-gt #stage svg text,html.__measure-gt #tl svg text,' +
          'html.__measure-gt #stage svg text *,html.__measure-gt #tl svg text *{fill:#ff00ff!important;stroke:#ff00ff!important}' +
          'html.__measure-gt #stage *::before,html.__measure-gt #stage *::after,' +
          'html.__measure-gt #tl *::before,html.__measure-gt #tl *::after{-webkit-text-fill-color:#ff00ff!important}';
        document.head.append(style);
      }
      document.documentElement.classList.toggle('__measure-gt', !!on);
    },

    fontSuspects() {
      const b = stageBox();
      if (!b) return [];
      document.querySelectorAll('[data-fc]').forEach(n => n.removeAttribute('data-fc'));
      let active = null;
      try {
        const st = KIT.state ? KIT.state() : null;
        if (st && st.i != null) active = KIT.els[st.i];
      } catch (_) {}
      const roots = [];
      if (active) roots.push(active);
      const tl = document.getElementById('tl');
      if (tl) roots.push(tl);
      const weird = /[^\u0000-\u024F\u0250-\u02AF\u0300-\u036F\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF\u2000-\u206F\u20A0-\u20CF\u2190-\u27BF\uFE00-\uFE0F\uFFFD\s]/;
      const out = [];
      let idx = 0;
      for (const root of roots) {
        for (const e of [root, ...root.querySelectorAll('*')]) {
          if (!visible(e)) continue;
          if (e.closest('style,script,.sr,.live,.chart-data,#chart-data')) continue;
          const ownText = [...e.childNodes].filter(n => n.nodeType === 3)
            .map(n => n.textContent || '').join('');
          if (!ownText.trim()) continue;
          if (!weird.test(ownText)) continue;
          e.setAttribute('data-fc', String(idx));
          const r = e.getBoundingClientRect();
          out.push({
            key: idx, tag: e.tagName.toLowerCase(),
            cls: String(e.className || '').slice(0, 50),
            text: ownText.trim().slice(0, 60),
            ff: cssOf(e).fontFamily || '',
            box: rectSlide(b, r)
          });
          idx++;
        }
      }
      return out;
    },

    focusables(i) {
      const b = stageBox();
      const el = KIT.els && KIT.els[i];
      if (!b || !el) return [];
      const sel = 'button:not([disabled]),a[href],input:not([disabled]),' +
        'select:not([disabled]),textarea:not([disabled]),[role="slider"],' +
        '[contenteditable="true"],summary';
      const nodes = [...el.querySelectorAll(sel)].filter(node => {
        if (node.getAttribute('tabindex') === '-1') return false;
        if (node.closest('[hidden],[inert]')) return false;
        return visible(node);
      });
      const out = [];
      const prev = document.activeElement;
      for (const node of nodes) {
        try { node.focus({preventScroll: true}); } catch (_) {}
        if (document.activeElement !== node) continue;
        const cs = getComputedStyle(node);
        const own = {
          outlineStyle: cs.outlineStyle,
          outlineWidth: parseFloat(cs.outlineWidth) || 0,
          outlineColor: cs.outlineColor,
          outlineOffset: parseFloat(cs.outlineOffset) || 0,
          boxShadow: cs.boxShadow,
          borderColor: cs.borderTopColor,
          borderWidth: parseFloat(cs.borderTopWidth) || 0,
          borderBottomColor: cs.borderBottomColor,
          borderBottomWidth: parseFloat(cs.borderBottomWidth) || 0,
          backgroundColor: cs.backgroundColor
        };
        if (node.blur) node.blur();
        const bs = getComputedStyle(node);
        const changedBorder = (own.borderColor !== bs.borderTopColor
          || own.borderBottomColor !== bs.borderBottomColor
          || own.backgroundColor !== bs.backgroundColor);
        const outline = own.outlineStyle !== 'none' && own.outlineWidth >= 1
          ? {color: rgba(own.outlineColor), width: own.outlineWidth, offset: own.outlineOffset}
          : null;
        const shadows = [];
        if (own.boxShadow && own.boxShadow !== 'none') {
          const re = /(rgba?\([^)]*\)|color\([^)]*\)|#[0-9a-f]{3,8})/gi;
          let m;
          while ((m = re.exec(own.boxShadow))) shadows.push(rgba(m[1]));
        }
        const border = !outline && !shadows.length && changedBorder
          ? {color: rgba(own.borderBottomColor || own.borderColor),
             width: own.borderBottomWidth || own.borderWidth || 2}
          : null;
        let ground = null;
        for (let n = node; n && n.nodeType === 1; n = n.parentElement) {
          const ncs = getComputedStyle(n);
          if (ncs.backgroundImage && ncs.backgroundImage !== 'none') break;
          const bg = rgba(ncs.backgroundColor);
          if (bg[3] >= .95) { ground = bg; break; }
          if (n.id === 'stage') break;
        }
        out.push({
          tag: node.tagName.toLowerCase(),
          cls: String(node.className || '').slice(0, 60),
          text: (node.getAttribute('aria-label') || node.innerText || node.textContent || '')
            .trim().replace(/\s+/g, ' ').slice(0, 80),
          box: rectSlide(b, node.getBoundingClientRect()),
          outline, shadows, border, ground,
          opacity: opacityOf(node),
          focusVisible: Boolean(node.matches(':focus-visible'))
        });
      }
      try {
        if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
      } catch (_) {}
      if (prev && prev.focus && prev.isConnected) {
        try { prev.focus({preventScroll: true}); } catch (_) {}
      }
      return out;
    },

    problems() {
      return JSON.parse(JSON.stringify(KIT.problems || []));
    },

    brokenSlides() {
      return (KIT.els || []).map((el, i) => el.classList.contains('broken') ? i : -1)
        .filter(i => i >= 0);
    },

    notesVisible() {
      const b = stageBox();
      const k = b ? b.k : 1;
      const left = b ? b.r.left : 0, top = b ? b.r.top : 0;
      const notes = (KIT.L || []).map(slide => {
        let text = '';
        try { text = KIT.plain ? KIT.plain(slide && slide.notes || '') : String(slide && slide.notes || ''); }
        catch (_) { text = String(slide && slide.notes || ''); }
        return text.replace(/\s+/g, ' ').trim();
      }).filter(text => text.length >= 12);
      const hits = [];
      const noteEl = document.getElementById('note');
      if (noteEl && visible(noteEl)) {
        const q = noteEl.getBoundingClientRect();
        hits.push({
          kind: 'notes panel',
          text: (noteEl.innerText || '').trim().slice(0, 80),
          box: {x: (q.left - left) / k, y: (q.top - top) / k,
            w: q.width / k, h: q.height / k}
        });
      }
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const raw = node.textContent || '';
        if (!raw.trim()) continue;
        const p = node.parentElement;
        if (!p || !visible(p)) continue;
        if (p.closest('style,script,#note,.sr,.live,#chart-data')) continue;
        const text = raw.replace(/\s+/g, ' ').trim();
        const found = notes.find(note => text.includes(note));
        if (!found) continue;
        const range = document.createRange();
        range.selectNodeContents(node);
        const q = range.getBoundingClientRect();
        hits.push({
          kind: 'note text',
          text: found.slice(0, 80),
          box: {x: (q.left - left) / k, y: (q.top - top) / k,
            w: q.width / k, h: q.height / k}
        });
        break;
      }
      return hits;
    }
  };
})()
