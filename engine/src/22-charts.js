/* Chart geometry for bars and lines; the style draws marks through ST.bar().
   Offers C(), label(), bars(), lines(), PART.chart; charts throw a clear Error when data is unusable. */
const C = () => ST.chart || {};
const chMarkR = () => Math.max(6, Math.min(11, (C().dot || 14) * .5));
const PART = {};

const chSlide = slide => slide.id || slide.title || `slide ${slide.n ?? ''}`.trim();
const chErr = (slide, field, problem) =>
  new Error(`Chart on slide "${chSlide(slide)}": "${field}" ${problem}`);
const chNum = (value, slide, field) => {
  const n = factNumber(value);
  if (n == null || !Number.isFinite(n))
    throw chErr(slide, field,
      `is not a number (${JSON.stringify(value ?? null)}). Use a number or a {{fact}} from facts.json.`);
  return n;
};

const chMatches = (label, slide) =>
  slide.highlight != null && plain(label) === plain(slide.highlight);

/* Each label follows its own script so mixed Arabic and Latin never reverse;
   the drawing stays left to right and anchors keep their visual side. */
const chTextDir = text => {
  for (const ch of String(text == null ? '' : text)) {
    if (/\p{L}/u.test(ch)) {
      return /[\p{Script=Arabic}\p{Script=Hebrew}]/u.test(ch) ? 'rtl' : 'ltr';
    }
  }
  return 'ltr';
};

/* ---- text measurement, truncation and wrapping ---- */
let chCanvas = null;
const chFont = svg => getComputedStyle(svg).fontFamily || 'sans-serif';
function chWidth(text, size, weight, fam) {
  if (!chCanvas) chCanvas = document.createElement('canvas').getContext('2d');
  chCanvas.font = `${weight || 500} ${size}px ${fam}`;
  return chCanvas.measureText(String(text)).width * 1.04;
}
function chTruncate(text, maxW, size, weight, fam) {
  if (maxW <= 0) return '';
  if (chWidth(text, size, weight, fam) <= maxW) return text;
  const ell = '…';
  if (chWidth(ell, size, weight, fam) > maxW) return '';
  let lo = 0, hi = text.length;
  while (lo < hi) {
    const mid = Math.ceil((lo + hi) / 2);
    const cut = text.slice(0, mid).trimEnd() + ell;
    if (chWidth(cut, size, weight, fam) <= maxW) lo = mid; else hi = mid - 1;
  }
  return lo ? text.slice(0, lo).trimEnd() + ell : ell;
}
function chWrapKeep(text, maxW, size, weight, fam, maxLines = 2) {
  if (chWidth(text, size, weight, fam) <= maxW) return [text];
  const words = String(text).split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = '';
  for (const word of words) {
    const next = cur ? cur + ' ' + word : word;
    if (chWidth(next, size, weight, fam) <= maxW) { cur = next; continue; }
    if (cur) lines.push(cur);
    cur = word;
    if (chWidth(cur, size, weight, fam) > maxW) return null;
  }
  if (cur) lines.push(cur);
  return lines.length <= maxLines ? lines : null;
}
function chWrap(text, maxW, size, weight, fam, maxLines = 2) {
  if (chWidth(text, size, weight, fam) <= maxW) return [text];
  const words = text.split(/\s+/).filter(Boolean);
  const lines = [];
  let cur = '';
  for (const word of words) {
    const next = cur ? cur + ' ' + word : word;
    if (chWidth(next, size, weight, fam) <= maxW) { cur = next; continue; }
    if (cur) lines.push(cur);
    cur = chTruncate(word, maxW, size, weight, fam);
  }
  if (cur) lines.push(cur);
  if (lines.length <= maxLines) return lines;
  const kept = lines.slice(0, maxLines);
  kept[maxLines - 1] = chTruncate(lines.slice(maxLines - 1).join(' '), maxW, size, weight, fam);
  return kept;
}

/* ---- colour helpers: resolve tokens, guarantee distinct series colours ---- */
const chParseColour = str => {
  if (!str) return null;
  let m = str.match(/^rgba?\(([^)]+)\)$/);
  if (m) {
    const parts = m[1].split(/[,\s/]+/).filter(Boolean).map(Number);
    if (parts.length >= 3) return parts.slice(0, 3);
  }
  m = str.match(/^color\(srgb\s+([^)]+)\)$/);
  if (m) {
    const parts = m[1].split(/[\s/]+/).filter(Boolean).map(Number);
    if (parts.length >= 3) return parts.slice(0, 3).map(v => v * 255);
  }
  m = str.match(/^#([0-9a-f]{3}|[0-9a-f]{6})$/i);
  if (m) {
    const d = m[1].length === 3 ? m[1].split('').map(x => x + x).join('') : m[1];
    return [0, 2, 4].map(i => parseInt(d.slice(i, i + 2), 16));
  }
  return null;
};
const chRgb = rgb => `rgb(${rgb.map(v => Math.round(v)).join(',')})`;
const chRoundRgb = rgb => rgb.map(v => Math.max(0, Math.min(255, Math.round(v))));
const chLum = rgb => {
  const f = v => { v /= 255; return v <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4); };
  return .2126 * f(rgb[0]) + .7152 * f(rgb[1]) + .0722 * f(rgb[2]);
};
const chContrast = (a, b) => {
  const [hi, lo] = [chLum(a), chLum(b)].sort((x, y) => y - x);
  return (hi + .05) / (lo + .05);
};
const chMix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
const chDist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
function chEnsureContrast(rgb, bg, need) {
  if (chContrast(rgb, bg) >= need) return rgb;
  const lum = chLum(bg);
  const toWhite = 1.05 / (lum + .05), toBlack = (lum + .05) / .05;
  const target = toWhite >= toBlack ? [255, 255, 255] : [0, 0, 0];
  let cur = rgb;
  for (let t = .1; t <= 1.0001; t += .1) {
    cur = chMix(rgb, target, Math.min(1, t));
    if (chContrast(cur, bg) >= need) return cur;
  }
  return cur;
}
function chResolve(el, expr) {
  const probe = document.createElement('span');
  probe.style.cssText = 'position:absolute;width:0;height:0;overflow:hidden';
  el.appendChild(probe);
  probe.style.color = expr;
  const colour = getComputedStyle(probe).color;
  probe.remove();
  return colour;
}
const chReadable = (rgb, bg, need) => {
  if (!rgb) return rgb;
  let cur = chRoundRgb(chEnsureContrast(rgb, bg, need + 0.05));
  if (chContrast(cur, bg) < need) cur = chRoundRgb(chEnsureContrast(cur, bg, need + 0.2));
  return cur;
};
const chGround = (svg, el) => chRoundRgb(
  chParseColour(chResolve(el, 'var(--panel, var(--bg))')) ||
  chParseColour(getComputedStyle(el).backgroundColor) || [255, 255, 255]);
/* Labels, ticks, bars and text keep readable contrast on the slide's own ground. */
function chReadableVars(svg, el, bg) {
  const set = (name, expr, need) => {
    const raw = chParseColour(chResolve(el, expr));
    if (!raw) return null;
    const fixed = chReadable(raw, bg, need);
    if (chDist(fixed, chRoundRgb(raw)) > .5) svg.style.setProperty(name, chRgb(fixed));
    return fixed;
  };
  set('--ink', 'var(--ink)', 4.5);
  set('--sub', 'var(--sub)', 4.5);
  set('--bar', 'var(--bar)', 3.1);
  set('--hit', 'var(--hit, var(--hi))', 4.5);
  const brandVar = getComputedStyle(el).getPropertyValue('--brand').trim();
  if (brandVar) {
    const brand = chParseColour(chResolve(el, 'var(--brand)'));
    if (brand && chDist(chRoundRgb(brand), bg) < 12) {
      set('--hi', 'var(--hi)', 3.1);
    }
  }
}
const chFallback = ['#1F5FA8', '#B03A52', '#2E7D32', '#6A1B9A', '#B26A00', '#00838F', '#5D4037'];
/* [line, text] colours, distinct from each other and from any excluded colours */
function chPalette(svg, slide, count, exclude = [], ground) {
  const el = svg.closest('.slide') || document.documentElement;
  const styles = getComputedStyle(el);
  const bg = ground || chGround(svg, el);
  const used = exclude.slice();
  const out = [];
  const take = (rgb, textRgb) => {
    if (!rgb || out.length >= count) return;
    const line = chReadable(rgb, bg, 3.1);
    if (used.some(o => chDist(line, o) < 45)) return;
    let text = textRgb ? chRoundRgb(textRgb) : line;
    if (chContrast(text, bg) < 4.5) text = chReadable(text, bg, 4.5);
    if (chContrast(text, bg) < 4.5) text = chReadable(line, bg, 4.5);
    used.push(line);
    out.push({line: chRgb(line), text: chRgb(text), rgb: line});
  };
  for (let i = 1; i <= 4 && out.length < count; i++) {
    if (!styles.getPropertyValue(`--c${i}`).trim()) continue;
    const raw = chParseColour(chResolve(el, `var(--c${i})`));
    const text = chParseColour(chResolve(el, `var(--ct${i})`));
    take(raw, text);
  }
  const dark = chLum(bg) < .35;
  const pool = chFallback.slice();
  if (dark) pool.reverse();
  for (const hex of pool) {
    if (out.length >= count) break;
    take(chParseColour(hex), null);
  }
  let n = 0;
  while (out.length < count && n < 24) {
    const hue = (n * 67 + 20) % 360;
    const rgb = hslToRgb(hue / 360, .62, dark ? .72 : .36);
    take(rgb, null);
    n++;
  }
  return out;
}
function hslToRgb(h, s, l) {
  const q = l < .5 ? l * (1 + s) : l + s - l * s, p = 2 * l - q;
  const hue = t => {
    t = (t + 1) % 1;
    if (t < 1 / 6) return p + (q - p) * 6 * t;
    if (t < 1 / 2) return q;
    if (t < 2 / 3) return p + (q - p) * (2 / 3 - t) * 6;
    return p;
  };
  return [hue(h + 1 / 3) * 255, hue(h) * 255, hue(h - 1 / 3) * 255];
}

/* ---- number text fitting: first a little smaller, then compact, only while values stay distinct ---- */
function chFitLabels(items, maxW, baseSize, minSize, fam, weight) {
  let size = baseSize;
  let texts = items.map(it => it.text);
  const widest = () => Math.max(0, ...texts.map(t => chWidth(t, size, weight, fam)));
  if (widest() > maxW) {
    const numeric = items.some(it => !it.fixed);
    const whole = Math.floor(size * maxW / widest());
    if (whole >= Math.max(minSize, 28)) size = whole;
    else if (numeric) {
      let best = null;
      for (let d = 1; d <= 6; d++) {
        const cand = items.map(it => it.fixed
          ? it.text
          : formatNumber(it.value, {decimals: Math.max(it.decimals || 0, d), compact: true, unit: it.unit}));
        const seen = new Map();
        let clash = false;
        items.forEach((it, i) => {
          if (it.fixed) return;
          const key = String(it.value);
          if (seen.has(cand[i]) && seen.get(cand[i]) !== key) clash = true;
          seen.set(cand[i], key);
        });
        if (clash) continue;
        best = cand;
        if (Math.max(...cand.map(t => chWidth(t, size, weight, fam))) <= maxW) break;
      }
      if (best && Math.max(...best.map(t => chWidth(t, size, weight, fam))) < widest()) texts = best;
    }
  }
  while (size > minSize && widest() > maxW) size -= 1;
  return {texts, size};
}

/* marks belong to a row, so that the next chart can move the same row to its new place */
const chRow = (row, markup) => String(markup).replace(/<(rect|path|g|circle|polygon)\b/g,
  `<$1 data-row="${esc(row.label)}"`);
const label = (x, y, text, o = {}) => {
  const inner = o.raw ? text : txPlain(text);
  const probe = o.dirText != null ? o.dirText
    : (o.raw ? String(text).replace(/&[#\w]+;/g, ' ') : plain(text));
  const dir = o.dir || chTextDir(probe);
  const anchor = o.a || 'middle';
  const a = dir === 'rtl'
    ? (anchor === 'start' ? 'end' : anchor === 'end' ? 'start' : 'middle')
    : anchor;
  const full = o.tip ? ` data-full="${esc(o.tip)}"` : '';
  const style = `direction:${dir}${o.d ? `;--d:${o.d}s` : ''}`;
  const rot = o.rot ? ` transform="rotate(${o.rot} ${(+x).toFixed(1)} ${(+y).toFixed(1)})"` : '';
  const row = o.row != null ? ` data-row="${esc(o.row)}"` : '';
  return `<text x="${(+x).toFixed(1)}" y="${(+y).toFixed(1)}" text-anchor="${a}" ` +
    `font-size="${+(+o.z || 28).toFixed(1)}" font-weight="${o.w || 500}" fill="${o.c || 'var(--ink)'}"` +
    ` style="${style}"${rot}${full}${row}${o.m || ''}${o.k ? ` class="${o.k}"` : ''}>${inner}</text>`;
};
/* Text with a plate behind it: readable over lines and gridlines. */
const chPlate = (x, y, text, o = {}) => {
  const z = +(o.z || 20), weight = o.w || 600, fam = o.fam || 'sans-serif';
  const shown = esc(text);
  const dir = chTextDir(text);
  const anchor = o.a || 'start';
  const w = chWidth(text, z, weight, fam) * 1.04;
  const padX = z * .28, padY = z * .18;
  let l = anchor === 'end' ? x - w : anchor === 'middle' ? x - w / 2 : x;
  if (o.clampW) l = Math.max(padX + 2, Math.min(o.clampW - w - padX - 2, l));
  const r = l + w;
  const top = y - z * .86 - padY, bot = y + z * .24 + padY;
  const plate = `<path class="tgbg" d="M${(l - padX).toFixed(1)} ${(top).toFixed(1)}` +
    `H${(r + padX).toFixed(1)}V${(bot).toFixed(1)}H${(l - padX).toFixed(1)}Z" ` +
    `fill="var(--panel,var(--bg))"/>`;
  const a = dir === 'rtl'
    ? (anchor === 'start' ? 'end' : anchor === 'end' ? 'start' : 'middle')
    : anchor;
  const txp = anchor === 'end' ? r : anchor === 'middle' ? (l + r) / 2 : l;
  const markup = plate + `<text x="${txp.toFixed(1)}" y="${(+y).toFixed(1)}" ` +
    `text-anchor="${a}" font-size="${z.toFixed(1)}" font-weight="${weight}" ` +
    `fill="${o.c || 'var(--ink)'}" style="direction:${dir}">${shown}</text>`;
  return {markup, box: {l: l - padX, r: r + padX, t: top, b: bot}};
};

const chMarker = (x, y, r, kind, fill) => {
  const k = ((kind % 4) + 4) % 4;
  const stroke = 'var(--panel,var(--bg))';
  const x1 = x.toFixed(1), y1 = y.toFixed(1), rr = r.toFixed(1);
  if (k === 0)
    return `<circle class="pm" cx="${x1}" cy="${y1}" r="${rr}" fill="${fill}" ` +
      `stroke="${stroke}" stroke-width="3"/>`;
  if (k === 1) {
    const d = (2 * r).toFixed(1);
    return `<rect class="pm" x="${(x - r).toFixed(1)}" y="${(y - r).toFixed(1)}" ` +
      `width="${d}" height="${d}" fill="${fill}" stroke="${stroke}" stroke-width="3"/>`;
  }
  if (k === 2) {
    const pts = [[x, y - r * 1.15], [x + r * 1.05, y + r * .9], [x - r * 1.05, y + r * .9]]
      .map(p => p.map(v => v.toFixed(1)).join(',')).join(' ');
    return `<polygon class="pm" points="${pts}" fill="${fill}" stroke="${stroke}" stroke-width="3"/>`;
  }
  const pts = [[x, y - r * 1.2], [x + r * 1.2, y], [x, y + r * 1.2], [x - r * 1.2, y]]
    .map(p => p.map(v => v.toFixed(1)).join(',')).join(' ');
  return `<polygon class="pm" points="${pts}" fill="${fill}" stroke="${stroke}" stroke-width="3"/>`;
};

/* ---- legend above stacked or grouped bars ---- */
function chLegend(svg, keys, colours, fam, w, top) {
  const base = C().size || 30;
  let lf = Math.max(14, Math.min(base * .92, 30));
  const maxW = Math.max(60, w * 0.46);
  let wrapped = null;
  for (const lines of [2, 3, 4]) {
    for (let size = lf; size >= 10; size--) {
      const trial = keys.map(key => chWrapKeep(plain(key), maxW, size, 600, fam, lines));
      if (trial.every(Boolean)) { lf = size; wrapped = trial; break; }
    }
    if (wrapped) break;
  }
  if (!wrapped) {
    lf = 12;
    wrapped = keys.map(key => chWrapKeep(plain(key), maxW, lf, 600, fam, 6) || [plain(key)]);
  }
  const sw = lf * .9, gap = lf * .45, inner = lf * .35, lineH = lf * 1.12;
  const rtl = RTL, start = rtl ? w : 0;
  let x = start, y = top, rowH = 0, out = '';
  wrapped.forEach((lines, i) => {
    const tw = Math.max(...lines.map(t => chWidth(t, lf, 600, fam)));
    const itemW = sw + inner + tw;
    const itemH = Math.max(sw, lines.length * lineH);
    if (x !== start && (rtl ? x - itemW < 0 : x + itemW > w)) {
      y += rowH + lf * .35;
      x = start;
      rowH = 0;
    }
    const baseY = y + lf * .85;
    const sx = rtl ? x - sw : x;
    const tx = rtl ? sx - inner : sx + sw + inner;
    const anchor = rtl ? 'end' : 'start';
    out += `<rect x="${sx.toFixed(1)}" y="${(baseY - lf * .72).toFixed(1)}" width="${sw.toFixed(1)}" ` +
      `height="${sw.toFixed(1)}" rx="3" fill="${colours[i]}"/>`;
    lines.forEach((line, k) => {
      out += label(tx, baseY + k * lineH, esc(line), {
        raw: true, a: anchor, z: lf, w: 600
      });
    });
    rowH = Math.max(rowH, itemH);
    x = rtl ? x - itemW - gap * 2 : x + itemW + gap * 2;
  });
  return {markup: out, height: y + rowH + lf * .3};
}

/* ---- bars ---- */
function chBarRows(slide) {
  const data = slide.data;
  if (!Array.isArray(data) || !data.length)
    throw chErr(slide, 'data', 'is empty. Add at least one bar to "data".');
  const multi = !!(slide.stack || slide.group);
  let rawKeys = Array.isArray(slide.keys) ? slide.keys.map(String) : null;
  let keys = rawKeys ? rawKeys.map(key => plain(key)) : null;
  if (multi) {
    if (!rawKeys || !rawKeys.length) {
      const first = data.find(row => row && row.values && !Array.isArray(row.values));
      if (first) rawKeys = Object.keys(first.values);
    }
    if (!rawKeys || !rawKeys.length)
      throw chErr(slide, 'keys', 'is missing. Add "keys": ["First", "Second"] naming the values.');
    if (rawKeys.length > 4)
      throw chErr(slide, 'keys', `has ${rawKeys.length} names. Use at most 4.`);
    keys = rawKeys.map(key => plain(key));
  }
  const rows = data.map((row, i) => {
    if (!row || typeof row !== 'object')
      throw chErr(slide, `data[${i}]`, 'is not an object with a label and value.');
    const shownLabel = plain(row.label ?? '');
    if (!multi) {
      const value = chNum(row.value, slide, `data[${i}].value`);
      let showText = row.show != null ? plain(row.show) : null;
      let fromFact = false;
      if (showText == null && typeof row.value === 'string') {
        const m = row.value.trim().match(/^\{\{([\w-]+)\}\}$/);
        if (m && F[m[1]] && F[m[1]].show != null) {
          showText = plain(row.value);
          fromFact = true;
        }
      }
      return {
        label: shownLabel, raw: row, value, showText, fromFact,
        hi: !!row.hi || chMatches(row.label ?? '', slide)
      };
    }
    if (!row.values)
      throw chErr(slide, `data[${i}].values`, 'is missing. Add "values" keyed by "keys".');
    const rawValues = Array.isArray(row.values)
      ? row.values : rawKeys.map(key => row.values[key]);
    const values = rawKeys.map((key, k) => chNum(rawValues[k], slide, Array.isArray(row.values)
      ? `data[${i}].values[${k}]` : `data[${i}].values.${key}`));
    return {label: shownLabel, raw: row, values, hi: !!row.hi};
  });
  return {keys, multi, rows, stacked: !!slide.stack};
}

function chTarget(slide) {
  if (!slide.target) return null;
  const value = chNum(slide.target.value, slide, 'target.value');
  return {value, text: slide.target.label != null ? plain(slide.target.label) : ''};
}

const chNumericLike = text =>
  /^[\s\d.,+\-\u2212\u0660-\u0669\u06F0-\u06F9\u061c\u200e\u200f\u066B\u066C]+$/.test(String(text));
const chShowText = (text, unit) => {
  if (!unit || text == null) return text;
  return chNumericLike(text) ? unitText(text, unit, localeTag()) : text;
};
function chTargetText(slide, target, scale) {
  if (target.text) return target.text;
  const dec = Math.max(slide.decimals ?? 0, scale ? scale.decimals : 0);
  return formatNumber(target.value, {decimals: dec, unit: plain(slide.unit || '')});
}
function chMarkerText(slide, marker, year, uniqX) {
  if (marker.text) return marker.text;
  return `x = ${formatNumber(marker.x, {
    decimals: year ? 0 : neededDecimals(uniqX || [marker.x]),
    group: !year, unit: plain(slide.xunit || '')
  })}`;
}
function chValueItems(kind, rows, keys, stacked, slide, dec, withUnit = true) {
  const unit = withUnit ? plain(slide.unit || '') : '';
  if (kind === 'single') {
    return rows.map(row => row.showText != null
      ? {text: chShowText(row.showText, unit), fixed: true}
      : {text: formatNumber(row.value, {decimals: dec, unit}), value: row.value,
         decimals: dec, unit, fixed: false});
  }
  if (kind === 'stacked') {
    return rows.map(row => {
      const total = row.values.reduce((a, b) => a + b, 0);
      return row.raw.show != null
        ? {text: chShowText(plain(row.raw.show), unit), fixed: true}
        : {text: formatNumber(total, {decimals: dec, unit}), value: total,
           decimals: dec, unit, fixed: false};
    });
  }
  const out = [];
  rows.forEach(row => row.values.forEach(v => out.push({
    text: formatNumber(v, {decimals: dec, unit}), value: v, decimals: dec, unit, fixed: false
  })));
  return out;
}

function bars(svg, slide) {
  const [w, h] = box(svg);
  const fam = chFont(svg);
  const el = svg.closest('.slide') || document.documentElement;
  const bg = chGround(svg, el);
  chReadableVars(svg, el, bg);
  const { keys, multi, rows, stacked } = chBarRows(slide);
  const target = chTarget(slide);
  const n = rows.length;
  let dataMin = Infinity, dataMax = -Infinity;
  rows.forEach(row => {
    const list = multi ? (stacked
      ? [row.values.filter(v => v > 0).reduce((a, b) => a + b, 0),
         row.values.filter(v => v < 0).reduce((a, b) => a + b, 0)]
      : row.values) : [row.value];
    list.forEach(v => { if (v < dataMin) dataMin = v; if (v > dataMax) dataMax = v; });
  });
  let lo = Math.min(0, dataMin), hi = Math.max(0, dataMax);
  if (slide.max != null) {
    const declared = chNum(slide.max, slide, 'max');
    if (declared < dataMax)
      throw chErr(slide, 'max', `is ${formatNumber(declared)}, below the largest value ` +
        `${formatNumber(dataMax)}. Raise it or remove it.`);
    hi = Math.max(hi, declared);
  }
  if (target) { lo = Math.min(lo, target.value); hi = Math.max(hi, target.value); }
  const scale = niceScale(lo, hi);
  const allValues = [];
  rows.forEach(row => multi ? allValues.push(...row.values) : allValues.push(row.value));
  const dec = Math.max(slide.decimals ?? 0, neededDecimals(allValues));
  const z0 = C().size || 30;
  let longest = 0;
  rows.forEach(row => { longest = Math.max(longest, chWidth(row.label, z0, 600, fam)); });
  const side = slide.sideways != null ? !!slide.sideways
    : (n > 7 || rows.some(row => row.label.length > 13) || longest > w * .42);
  const kind = multi ? (stacked ? 'stacked' : 'grouped') : 'single';
  const unit = plain(slide.unit || '');
  let valueItems = chValueItems(kind, rows, keys, stacked, slide, dec, true);
  let unitOutside = false;
  if (unit) {
    const colW = w / n;
    const baseVal = Math.min(z0 * 1.35, 50);
    const valBase = side
      ? Math.max(10, Math.min(z0 * 1.15, Math.max(40, h - 80) / n * 1.25))
      : baseVal;
    const maxW = side ? Math.max(w * .18, 80)
      : (kind === 'grouped' ? Math.min(colW * .84 / keys.length * .95, 240)
        : Math.min(colW * .92, 420));
    const probe = chFitLabels(valueItems, maxW, valBase, 9, fam, 700);
    const bare = chFitLabels(chValueItems(kind, rows, keys, stacked, slide, dec, false),
      maxW, valBase, 9, fam, 700);
    // A long unit is written once above the chart, before it makes the numbers clearly smaller.
    unitOutside = probe.size < 26 || probe.size < bare.size * .85;
  }
  if (unitOutside) valueItems = chValueItems(kind, rows, keys, stacked, slide, dec, false);
  const caption = plain(slide.caption || '');
  const inCaption = unit && caption.toLowerCase().includes(unit.trim().toLowerCase());
  const unitLabel = unitOutside && !inCaption ? unit : '';
  let legend = {markup: '', height: 0};
  let paletteColours = [];
  if (multi) {
    const pal = chPalette(svg, slide, keys.length, [], bg);
    pal.forEach((p, i) => {
      el.style.setProperty(`--c${i + 1}`, p.line);
      el.style.setProperty(`--ct${i + 1}`, p.text);
    });
    paletteColours = pal.map(p => p.line);
    legend = chLegend(svg, keys, paletteColours, fam, w, 0, slide);
  }
  const info = {rows, keys, multi, stacked, scale, dec, mode: kind, unitOutside};
  if (side) {
    info.out = chSideways(w, h, fam, rows, keys, kind, slide, scale, target,
      valueItems, legend, unitLabel);
  } else {
    info.out = chUpright(w, h, fam, rows, keys, kind, slide, scale, target,
      valueItems, legend, unitLabel);
  }
  svg.innerHTML = info.out;
  return info;
}

function chUpright(w, h, fam, rows, keys, kind, slide, scale, target, valueItems, legend, unitLabel) {
  const n = rows.length, rtl = RTL, multi = kind !== 'single';
  const baseZ = C().size || 30, axis = C().axis || 3;
  const colW = w / n;
  const unit = chAxisUnit(w, legend, fam, unitLabel, baseZ);
  let z = baseZ;
  const labelMax = colW * .92;
  let wrapped = rows.map(row => chWrap(row.label, labelMax, z, 600, fam, 3));
  let lines = Math.max(...wrapped.map(item => item.length));
  const labelBandFor = (zz, ln) => zz * 1.32 + (ln - 1) * zz * 1.15;
  while (z > 16 && labelBandFor(z, lines) > h * .34) {
    z -= 2;
    wrapped = rows.map(row => chWrap(row.label, labelMax, z, 600, fam, 3));
    lines = Math.max(...wrapped.map(item => item.length));
  }
  const labelBand = labelBandFor(z, lines);
  const baseValZ = Math.min(baseZ * 1.35, 50);
  const valueMaxW = kind === 'grouped'
    ? Math.min(colW * .84 / keys.length * .95, 240)
    : Math.min(colW * .92, 420);
  const fitted = chFitLabels(valueItems, valueMaxW, baseValZ, 9, fam, 700);
  const valZ = fitted.size;
  const valueTexts = fitted.texts;
  const hasNeg = scale.lo < 0;
  const plotTop = legend.height + unit.band + valZ * 1.15;
  const negPad = hasNeg ? valZ * 1.45 : 0;
  const yBot = h - labelBand - negPad;
  const yTop = plotTop;
  const yOf = v => yBot - (v - scale.lo) / (scale.hi - scale.lo) * (yBot - yTop);
  const zeroY = yOf(0);
  const gap = Math.max(12, z * .45);
  let out = unit.markup;
  if (target) {
    const ty = yOf(target.value);
    out += `<path class="tg" d="M0 ${ty.toFixed(1)}H${w}" fill="none" stroke="var(--sub)" ` +
      `stroke-width="2.5" stroke-dasharray="10 8"/>`;
  }
  out += `<path d="M0 ${zeroY.toFixed(1)}H${w}" stroke="var(--ink)" stroke-width="${axis}"/>`;
  const barW = Math.min(colW * (C().width || .62), 260);
  const stacked = kind === 'stacked';
  const grouped = kind === 'grouped';
  const groupSlot = grouped ? colW * .84 / keys.length : 0;
  const groupBar = grouped ? Math.min(groupSlot * .76, 140) : 0;
  rows.forEach((row, i) => {
    const ci = rtl ? n - 1 - i : i;
    const delay = Math.min(1.2, i * .12);
    if (kind === 'single') {
      const cx = (ci + .5) * colW;
      const x = cx - barW / 2;
      const end = yOf(row.value);
      const bh = row.value === 0 ? 0 : Math.max(1, Math.abs(end - zeroY));
      const y = Math.min(end, zeroY);
      const colour = row.hi ? 'var(--hi)' : 'var(--bar)';
      out += chRow(row, ST.bar ? ST.bar(x, y, barW, bh, colour, 'y', delay, row.raw)
        : `<rect class="gy${row.value < 0 ? ' neg' : ''}" style="--d:${delay}s" x="${x.toFixed(1)}" ` +
          `y="${y.toFixed(1)}" width="${barW.toFixed(1)}" height="${bh.toFixed(1)}" fill="${colour}"/>`);
      return;
    }
    if (stacked) {
      const cx = (ci + .5) * colW;
      const x = cx - barW / 2;
      let pos = 0, neg = 0;
      row.values.forEach((v, k) => {
        if (!v) return;
        const from = v > 0 ? pos : neg;
        const to = from + v;
        if (v > 0) pos = to; else neg = to;
        const y1 = yOf(from), y2 = yOf(to);
        const y = Math.min(y1, y2), bh = Math.max(1, Math.abs(y2 - y1));
        const colour = `var(--c${k + 1})`;
        out += chRow(row, ST.bar ? ST.bar(x, y, barW, bh, colour, 'y', delay + k * .04, row.raw)
          : `<rect class="gy${v < 0 ? ' neg' : ''}" style="--d:${(delay + k * .04).toFixed(2)}s" ` +
            `x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW.toFixed(1)}" ` +
            `height="${bh.toFixed(1)}" fill="${colour}"/>`);
      });
      return;
    }
    const groupW = groupSlot * keys.length;
    const start = ci * colW + (colW - groupW) / 2;
    row.values.forEach((v, k) => {
      const x = start + k * groupSlot + (groupSlot - groupBar) / 2;
      const end = yOf(v);
      const bh = v === 0 ? 0 : Math.max(1, Math.abs(end - zeroY));
      const y = Math.min(end, zeroY);
      const colour = `var(--c${k + 1})`;
      out += chRow(row, ST.bar ? ST.bar(x, y, groupBar, bh, colour, 'y', delay + k * .04, row.raw)
        : `<rect class="gy${v < 0 ? ' neg' : ''}" style="--d:${(delay + k * .04).toFixed(2)}s" ` +
          `x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${groupBar.toFixed(1)}" ` +
          `height="${bh.toFixed(1)}" fill="${colour}"/>`);
    });
  });
  /* category labels */
  let outLabels = '';
  rows.forEach((row, i) => {
    const ci = rtl ? n - 1 - i : i;
    const cx = (ci + .5) * colW;
    const list = wrapped[i];
    const tip = list.join(' ') === row.label ? '' : row.label;
    list.forEach((line, j) => {
      const y = h - z * .35 - (list.length - 1 - j) * z * 1.15;
      outLabels += label(cx, y, esc(line), {raw: true, z, w: 500, row: row.label, tip: j === 0 ? tip : ''});
    });
  });
  /* value labels */
  if (kind === 'single' || kind === 'stacked') {
    rows.forEach((row, i) => {
      const ci = rtl ? n - 1 - i : i;
      const cx = (ci + .5) * colW;
      const item = valueItems[i];
      const value = kind === 'single' ? row.value : row.values.reduce((a, b) => a + b, 0);
      let place = value;
      if (kind === 'stacked') {
        const pos = row.values.filter(v => v > 0).reduce((a, b) => a + b, 0);
        const neg = row.values.filter(v => v < 0).reduce((a, b) => a + b, 0);
        if (value >= 0 && pos > 0) place = pos;
        else if (value < 0 && neg < 0) place = neg;
      }
      const yVal = yOf(place);
      const baseline = place < 0 ? yVal + valZ * 1.08 : yVal - valZ * .35;
      const hi = kind === 'single' && row.hi;
      outLabels += label(cx, baseline, item.fixed ? txPlain(item.text) : esc(valueTexts[i]), {
        raw: true, z: valZ, w: 700, c: hi ? 'var(--hit,var(--hi))' : 'var(--ink)',
        row: '=' + row.label, m: kind === 'single' ? factMorph(row.raw.show ?? row.raw.value) : '',
        k: 'la', d: delayOf(i)
      });
    });
  } else {
    let idx = 0;
    const labelMaxW = Math.max(...valueTexts.map(t => chWidth(t, valZ, 700, fam)));
    if (labelMaxW <= groupBar * 1.5) {
      rows.forEach((row, i) => {
        const ci = rtl ? n - 1 - i : i;
        const groupW = groupSlot * keys.length;
        const start = ci * colW + (colW - groupW) / 2;
        row.values.forEach((v, k) => {
          const item = valueItems[idx];
          const text = valueTexts[idx];
          idx++;
          if (chWidth(text, valZ, 700, fam) > groupSlot * .98) return;
          const cx = start + k * groupSlot + groupSlot / 2;
          const yVal = yOf(v);
          const baseline = v < 0 ? yVal + valZ * 1.08
            : (v === 0 ? zeroY - valZ * .35 : yVal - valZ * .35);
          outLabels += label(cx, baseline, esc(text), {
            raw: true, z: valZ, w: 700, row: '=' + row.label, k: 'la', d: delayOf(i)
          });
        });
      });
    }
  }
  /* target label on top of bars and labels */
  if (target) {
    const ty = yOf(target.value);
    const tz = Math.max(16, Math.min(z * .9, 28));
    const raw = chTargetText(slide, target, scale);
    const shown = chTruncate(raw, w * .55, tz, 600, fam);
    const above = ty - tz * .4 - tz * .8 >= legend.height + unit.band;
    const by = above ? ty - tz * .4 : ty + tz * .95;
    const tx = rtl ? tz * .3 : w - tz * .3;
    outLabels += chPlate(tx, by, shown, {
      a: rtl ? 'start' : 'end', z: tz, w: 600, fam, c: 'var(--ink)', clampW: w
    }).markup;
  }
  return legend.markup + out + outLabels;
}

function delayOf(i) { return Math.min(1.2, +(i * .12).toFixed(2)); }

/* One unit label in the chart's top band when repeating it would shrink the values. */
function chAxisUnit(w, legend, fam, unitLabel, baseZ) {
  if (!unitLabel) return {markup: '', band: 0};
  let uz = Math.max(14, Math.min(baseZ * .85, 26));
  while (uz > 10 && chWidth(unitLabel, uz, 500, fam) > w * .92) uz -= 1;
  const band = uz * 1.45;
  const y = legend.height + uz * .98;
  const x = RTL ? w : 0;
  const a = RTL ? 'end' : 'start';
  return {
    markup: label(x, y, esc(unitLabel), {raw: true, a, z: uz, w: 500, c: 'var(--sub)'}),
    band
  };
}

function chSideways(w, h, fam, rows, keys, kind, slide, scale, target, valueItems,
  legend, unitLabel) {
  const n = rows.length, rtl = RTL, axis = C().axis || 3;
  const baseZ = C().size || 30;
  const unit = chAxisUnit(w, legend, fam, unitLabel, baseZ);
  const extraTop = target ? Math.max(28, Math.min(baseZ * 1.1, 42)) : 0;
  const top = legend.height + unit.band + extraTop;
  const availH = Math.max(40, h - top);
  const rowH = availH / n;
  let z = Math.max(10, Math.min(baseZ, rowH * 1.25));
  const valZBase = Math.max(10, Math.min(baseZ * 1.15, rowH * 1.25));
  const barH = Math.min(rowH * .62, 96);
  const gap = Math.max(10, z * .5);
  const valGap = Math.max(8, z * .4);
  const hasNeg = scale.lo < 0;
  const stacked = kind === 'stacked', grouped = kind === 'grouped';
  const groupCount = grouped ? keys.length : 1;
  const subGap = grouped ? 4 : 0;
  const subH = grouped
    ? Math.max(4, Math.min((rowH * .78 - subGap * (groupCount - 1)) / groupCount, 44))
    : barH;
  const valCap = grouped
    ? Math.max(9, Math.min(valZBase, (subH + subGap) * .8)) : valZBase;
  const fitted = chFitLabels(valueItems, Math.max(w * .18, 80), valCap, 9, fam, 700);
  let valZ = fitted.size;
  let valTexts = fitted.texts;
  let valW = Math.max(0, ...valTexts.map(t => chWidth(t, valZ, 700, fam)));
  while (valW > w * .34 && valZ > 7) {
    valZ -= 1;
    valW = Math.max(...valTexts.map(t => chWidth(t, valZ, 700, fam)));
  }
  const valRoom = valW + valGap;
  const negRoom = hasNeg ? valRoom : 0;
  const catCap = Math.max(40, Math.min(w * .40, w * .78 - valW - valGap - negRoom - gap));
  let labelLines = rows.map(row => chWrap(row.label, catCap, z, 600, fam, 3));
  let maxLines = Math.max(...labelLines.map(list => list.length));
  while (z > 10 && maxLines > 1 && maxLines * z * 1.18 > rowH * .9) {
    z -= 1;
    labelLines = rows.map(row => chWrap(row.label, catCap, z, 600, fam, 3));
    maxLines = Math.max(...labelLines.map(list => list.length));
  }
  const catW = Math.max(0, ...labelLines.map(list =>
    Math.max(...list.map(t => chWidth(t, z, 600, fam)))));
  const padL = catW + gap + negRoom;
  const padR = valW + valGap;
  const plotL = padL, plotR = w - padR;
  const plotW = plotR - plotL;
  const xOf = v => plotL + (v - scale.lo) / (scale.hi - scale.lo) * plotW;
  const zeroX = xOf(0);
  const mx = x => rtl ? w - x : x;
  const flip = a => rtl ? (a === 'start' ? 'end' : a === 'end' ? 'start' : a) : a;
  const rect = (x1, x2, y, bh, colour, dir, delay, row, neg) => {
    const lx = Math.min(x1, x2), bw = Math.abs(x2 - x1);
    const xx = rtl ? w - lx - bw : lx;
    if (ST.bar) return ST.bar(xx, y, bw, bh, colour, dir, delay, row);
    return `<rect class="gx${neg ? ' neg' : ''}" style="--d:${delay.toFixed(2)}s" ` +
      `x="${xx.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" ` +
      `height="${bh.toFixed(1)}" fill="${colour}"/>`;
  };
  let out = unit.markup;
  if (target) {
    const txp = mx(xOf(target.value));
    out += `<path class="tg" d="M${txp.toFixed(1)} ${top.toFixed(1)}V${h}" fill="none" ` +
      `stroke="var(--sub)" stroke-width="2.5" stroke-dasharray="10 8"/>`;
  }
  out += `<path d="M${mx(zeroX).toFixed(1)} ${top.toFixed(1)}V${h}" stroke="var(--ink)" ` +
    `stroke-width="${axis}"/>`;
  rows.forEach((row, i) => {
    const cy = top + i * rowH + rowH / 2;
    const delay = Math.min(1.2, +(i * .1).toFixed(2));
    if (kind === 'single') {
      const end = xOf(row.value);
      const bw = row.value === 0 ? 0 : Math.max(1, Math.abs(end - zeroX));
      const from = row.value < 0 ? end : zeroX;
      const colour = row.hi ? 'var(--hi)' : 'var(--bar)';
      out += chRow(row, rect(from, from + bw, cy - barH / 2, barH, colour, 'x', delay,
        row.raw, row.value < 0));
    } else if (stacked) {
      let pos = 0, neg = 0;
      row.values.forEach((v, k) => {
        if (!v) return;
        const fromVal = v > 0 ? pos : neg;
        const toVal = fromVal + v;
        if (v > 0) pos = toVal; else neg = toVal;
        out += chRow(row, rect(xOf(fromVal), xOf(toVal), cy - barH / 2, barH,
          `var(--c${k + 1})`, 'x', delay + k * .04, row.raw, v < 0));
      });
    } else {
      const totalH = groupCount * subH + (groupCount - 1) * subGap;
      const y0 = cy - totalH / 2;
      row.values.forEach((v, k) => {
        const end = xOf(v);
        const bw = v === 0 ? 0 : Math.max(1, Math.abs(end - zeroX));
        const from = v < 0 ? end : zeroX;
        const y = y0 + k * (subH + subGap);
        out += chRow(row, rect(from, from + bw, y, subH, `var(--c${k + 1})`, 'x',
          delay + k * .04, row.raw, v < 0));
      });
    }
  });
  let outLabels = '';
  let vidx = 0;
  rows.forEach((row, i) => {
    const cy = top + i * rowH + rowH / 2;
    const baseline = cy + z * .34;
    const list = labelLines[i];
    const joined = list.join(' ');
    const cut = joined !== row.label.replace(/\s+/g, ' ');
    const lineH = z * 1.15;
    list.forEach((line, j) => {
      const y = baseline + (j - (list.length - 1) / 2) * lineH;
      outLabels += label(mx(catW), y, esc(line), {
        raw: true, a: flip('end'), z, w: 600, row: row.label,
        tip: j === 0 && cut ? row.label : ''
      });
    });
    if (kind === 'grouped') {
      const totalH = groupCount * subH + (groupCount - 1) * subGap;
      const y0 = cy - totalH / 2;
      row.values.forEach((v, k) => {
        const item = valueItems[vidx];
        const shown = item.fixed ? txPlain(item.text) : esc(valTexts[vidx]);
        vidx++;
        const end = xOf(v);
        const isNeg = v < 0;
        const vx = isNeg ? end - valGap : end + valGap;
        const vy = y0 + k * (subH + subGap) + subH / 2 + valZ * .34;
        outLabels += label(mx(vx), vy, shown, {
          raw: true, a: flip(isNeg ? 'end' : 'start'), z: valZ, w: 700, row: '=' + row.label,
          c: 'var(--ink)', k: 'la', d: delayOf(i)
        });
      });
      return;
    }
    const item = valueItems[i];
    const value = kind === 'single' ? row.value : row.values.reduce((a, b) => a + b, 0);
    let anchorVal = value;
    if (kind === 'stacked') {
      const pos = row.values.filter(v => v > 0).reduce((a, b) => a + b, 0);
      const neg = row.values.filter(v => v < 0).reduce((a, b) => a + b, 0);
      if (value >= 0 && pos > 0) anchorVal = pos;
      else if (value < 0 && neg < 0) anchorVal = neg;
    }
    const end = xOf(anchorVal);
    const isNeg = anchorVal < 0;
    const vx = isNeg ? end - valGap : end + valGap;
    const shown = item.fixed ? txPlain(item.text) : esc(valTexts[i]);
    outLabels += label(mx(vx), cy + valZ * .34, shown, {
      raw: true, a: flip(isNeg ? 'end' : 'start'), z: valZ, w: 700, row: '=' + row.label,
      m: kind === 'single' ? factMorph(row.raw.show ?? row.raw.value) : '',
      c: row.hi && kind === 'single' ? 'var(--hit,var(--hi))' : 'var(--ink)',
      k: 'la', d: delayOf(i)
    });
  });
  if (target) {
    const tz = Math.max(16, Math.min(baseZ * .85, 26));
    const raw = chTargetText(slide, target, scale);
    const shown = chTruncate(raw, w * .5, tz, 600, fam);
    const tw = chWidth(shown, tz, 600, fam);
    let cx = mx(xOf(target.value));
    cx = clamp(cx, tw / 2 + tz * .4 + 4, w - tw / 2 - tz * .4 - 4);
    const by = legend.height + unit.band + extraTop - 12;
    outLabels += chPlate(cx, by, shown, {
      a: 'middle', z: tz, w: 600, fam, c: 'var(--ink)', clampW: w
    }).markup;
  }
  return legend.markup + out + outLabels;
}

/* ---- lines ---- */
function chLineSeries(slide) {
  if (!Array.isArray(slide.series) || !slide.series.length)
    throw chErr(slide, 'series', 'is empty. Add at least one series with points.');
  return slide.series.map((raw, si) => {
    if (!raw || typeof raw !== 'object')
      throw chErr(slide, `series[${si}]`, 'is not an object with a name and points.');
    if (!Array.isArray(raw.points) || !raw.points.length)
      throw chErr(slide, `series[${si}].points`, 'is empty. Add [[x, y], ...] with at least one point.');
    const points = raw.points.map((p, pi) => {
      if (!Array.isArray(p) || p.length < 2)
        throw chErr(slide, `series[${si}].points[${pi}]`, 'must be [x, y].');
      return [chNum(p[0], slide, `series[${si}].points[${pi}][0]`),
        chNum(p[1], slide, `series[${si}].points[${pi}][1]`)];
    }).sort((a, b) => a[0] - b[0]);
    return {
      name: plain(raw.name ?? ''), points, hi: !!raw.hi || chMatches(raw.name ?? '', slide),
      dots: !!raw.dots
    };
  });
}

const chIsYear = (slide, xs) => slide.xformat === 'year'
  || (xs.length > 0 && xs.every(v => Number.isInteger(v) && v >= 1000 && v <= 2999));

function chSegBox(x1, y1, x2, y2, b) {
  let t0 = 0, t1 = 1;
  const dx = x2 - x1, dy = y2 - y1;
  const p = [-dx, dx, -dy, dy];
  const q = [x1 - b.l, b.r - x1, y1 - b.t, b.b - y1];
  for (let i = 0; i < 4; i++) {
    if (!p[i]) {
      if (q[i] < 0) return false;
    } else {
      const r = q[i] / p[i];
      if (p[i] < 0) {
        if (r > t1) return false;
        if (r > t0) t0 = r;
      } else {
        if (r < t0) return false;
        if (r < t1) t1 = r;
      }
    }
  }
  return t0 <= t1;
}

function lines(svg, slide) {
  const [w, h] = box(svg);
  const fam = chFont(svg);
  const el = svg.closest('.slide') || document.documentElement;
  const bg = chGround(svg, el);
  chReadableVars(svg, el, bg);
  const series = chLineSeries(slide);
  const target = chTarget(slide);
  const baseZ = C().size || 28, axis = C().axis || 3;
  const z = baseZ;
  let dataX0 = Infinity, dataX1 = -Infinity, yMin = Infinity, yMax = -Infinity;
  const uniqX = [];
  const seenX = new Set();
  series.forEach(s => s.points.forEach(p => {
    if (p[0] < dataX0) dataX0 = p[0];
    if (p[0] > dataX1) dataX1 = p[0];
    if (p[1] < yMin) yMin = p[1];
    if (p[1] > yMax) yMax = p[1];
    if (!seenX.has(p[0])) { seenX.add(p[0]); uniqX.push(p[0]); }
  }));
  uniqX.sort((a, b) => a - b);
  let x0 = dataX0, x1 = dataX1;
  if (Array.isArray(slide.xdomain) && slide.xdomain.length === 2) {
    const a = Number(slide.xdomain[0]), b = Number(slide.xdomain[1]);
    if (Number.isFinite(a) && Number.isFinite(b) && a < b) { x0 = a; x1 = b; }
  }
  const dataMin = yMin, dataMax = yMax;
  let topMax = dataMax, bottomMin = dataMin;
  if (slide.max != null) {
    const declared = chNum(slide.max, slide, 'max');
    if (declared < dataMax)
      throw chErr(slide, 'max', `is ${formatNumber(declared)}, below the largest value ` +
        `${formatNumber(dataMax)}. Raise it or remove it.`);
    topMax = Math.max(topMax, declared);
  }
  if (target) {
    bottomMin = Math.min(bottomMin, target.value);
    topMax = Math.max(topMax, target.value);
  }
  let marker = null;
  if (slide.marker) {
    const mx = chNum(slide.marker.x, slide, 'marker.x');
    if (mx < dataX0 - 1e-9 || mx > dataX1 + 1e-9)
      throw chErr(slide, 'marker.x', `is ${formatNumber(mx)}, outside the x range ` +
        `${formatNumber(dataX0)} to ${formatNumber(dataX1)}.`);
    marker = {x: mx, text: slide.marker.label != null ? plain(slide.marker.label) : ''};
  }
  const scale = niceScale(bottomMin, topMax);
  const yDec = Math.max(slide.decimals ?? 0, scale.decimals);
  const tickItems = scale.ticks.map(t => ({
    value: t, text: formatNumber(t, {decimals: yDec}), decimals: yDec, unit: '', fixed: false
  }));
  const tickFit = chFitLabels(tickItems, Math.max(48, w * .2), z, 12, fam, 500);
  const tickTexts = tickFit.texts;
  const tickZ = tickFit.size;
  const tickGap = Math.max(10, z * .5);
  const ticksShown = slide.ticks !== false;
  const maxTickW = Math.max(0, ...tickTexts.map(t => chWidth(t, tickZ, 500, fam)));
  const axisW = ticksShown ? Math.min(w * .35, maxTickW + tickGap) : 4;
  const markerR = chMarkR();
  [1, 2, 3, 4].forEach(i => {
    el.style.removeProperty('--c' + i);
    el.style.removeProperty('--ct' + i);
  });
  const hiRgb = chParseColour(chResolve(svg, 'var(--hi)'));
  const hasHi = series.some(s => s.hi);
  const pal = chPalette(svg, slide, series.filter(s => !s.hi).length,
    hasHi && hiRgb ? [chRoundRgb(hiRgb)] : [], bg);
  let pi = 0;
  const colours = series.map((s, i) => {
    if (s.hi) {
      return {line: 'var(--hi)', text: 'var(--hit,var(--hi))',
        fill: hiRgb ? chRgb(hiRgb) : 'var(--hi)'};
    }
    const pick = pal[pi++] || {line: 'var(--ink)', text: 'var(--ink)', rgb: [20, 20, 20]};
    el.style.setProperty('--c' + (i + 1), pick.line);
    el.style.setProperty('--ct' + (i + 1), pick.text);
    return {line: `var(--c${i + 1})`, text: `var(--ct${i + 1})`, fill: pick.line};
  });
  const reverseTime = slide.mirror_time === true;
  const endRight = !reverseTime;
  const nameBaseZ = z * 1.08;
  const nameGap = Math.max(14, z * .5, markerR + 8);
  let nameLines = null, nameSize = nameBaseZ, gutter = 0;
  const maxNameW = Math.max(100, Math.min(w * .45, 420));
  for (let size = nameBaseZ; size >= Math.max(11, z * .55); size--) {
    const cap = Math.max(72, Math.min(maxNameW, w - axisW - 24));
    const trial = series.map(s => chWrapKeep(s.name, cap, size, 700, fam, 2));
    if (!trial.every(Boolean)) continue;
    const maxW = Math.max(...trial.flat().map(t => chWidth(t, size, 700, fam)));
    if (axisW + maxW + nameGap + 24 > w * .8) continue;
    nameLines = trial;
    nameSize = size;
    gutter = maxW + nameGap;
    break;
  }
  let legend = {markup: '', height: 0};
  const useLegend = !nameLines;
  if (useLegend) {
    legend = chLegend(svg, series.map(s => s.name), colours.map(c => c.fill), fam, w, 0);
  }
  const plotL = endRight ? axisW : gutter;
  const plotR = endRight ? w - gutter : w - axisW;
  const plotW = Math.max(20, plotR - plotL);
  const X = v => {
    if (x1 === x0) return (plotL + plotR) / 2;
    let t = (v - x0) / (x1 - x0);
    if (reverseTime) t = 1 - t;
    return plotL + t * plotW;
  };
  const year = chIsYear(slide, uniqX);
  const xlabelsGiven = Array.isArray(slide.xlabels);
  const xUnitText = xlabelsGiven ? '' : plain(slide.xunit || '');
  let xticks = [];
  if (xlabelsGiven) {
    xticks = slide.xlabels.map((pair, i) => {
      if (!Array.isArray(pair) || pair.length < 2)
        throw chErr(slide, `xlabels[${i}]`, 'must be [value, "text"].');
      const v = chNum(pair[0], slide, `xlabels[${i}][0]`);
      return {v, text: plain(pair[1])};
    });
  } else if (Array.isArray(slide.xdomain)) {
    const sc = niceScale(x0, x1, {includeZero: false});
    let tv = sc ? sc.ticks.filter(v => v >= x0 - 1e-9 && v <= x1 + 1e-9) : [];
    if (tv.length < 2) tv = [x0, x1];
    const xd = year ? 0 : stepDecimals(sc ? sc.step : 1);
    xticks = tv.map(v => ({
      v, text: formatNumber(v, {decimals: xd, group: !year})
    }));
  } else if (uniqX.length <= 12) {
    const xd = year ? 0 : neededDecimals(uniqX);
    xticks = uniqX.map(v => ({
      v, text: formatNumber(v, {decimals: xd, group: !year})
    }));
  } else {
    const sc = niceScale(x0, x1, {includeZero: false});
    let tv = sc ? sc.ticks.filter(v => v >= x0 - 1e-9 && v <= x1 + 1e-9) : [];
    if (tv.length < 2) tv = [x0, x1];
    const xd = year ? 0 : stepDecimals(sc ? sc.step : 1);
    xticks = tv.map(v => ({
      v, text: formatNumber(v, {decimals: xd, group: !year})
    }));
  }
  const xItems = xticks.map(t => ({...t, x: X(t.v)}));
  xItems.sort((a, b) => a.x - b.x);
  const cosA = Math.cos(40 * Math.PI / 180), sinA = Math.sin(40 * Math.PI / 180);
  const laySingle = fs => {
    let prev = -Infinity;
    const out = [];
    for (const item of xItems) {
      const tw = chWidth(item.text, fs, 500, fam);
      if (tw > w - 4) return null;
      const cx = clamp(item.x, tw / 2 + 2, w - tw / 2 - 2);
      const l = cx - tw / 2, r = cx + tw / 2;
      if (l <= prev + 6) return null;
      out.push({item, cx, l, r});
      prev = r;
    }
    return {kind: 'single', fs, out, bottom: fs * 2.15};
  };
  const layTwo = fs => {
    const last = [-Infinity, -Infinity];
    const out = [];
    for (const item of xItems) {
      const tw = chWidth(item.text, fs, 500, fam);
      if (tw > w - 4) return null;
      const cx = clamp(item.x, tw / 2 + 2, w - tw / 2 - 2);
      const l = cx - tw / 2, r = cx + tw / 2;
      let row = -1;
      if (l > last[0] + 6) row = 0;
      else if (l > last[1] + 6) row = 1;
      if (row < 0) return null;
      last[row] = r;
      out.push({item, cx, l, r, row});
    }
    return {kind: 'two', fs, out, bottom: fs * 2.6};
  };
  const layRot = fs => {
    let prev = -Infinity, maxB = 0;
    const out = [];
    for (const item of xItems) {
      const tw = chWidth(item.text, fs, 500, fam);
      const bw = tw * cosA + fs * sinA;
      if (bw > w - 4) return null;
      const cx = clamp(item.x, bw / 2 + 2, w - bw / 2 - 2);
      const l = cx - bw / 2, r = cx + bw / 2;
      if (l <= prev + 4) return null;
      const bhh = tw * sinA + fs * cosA;
      maxB = Math.max(maxB, bhh);
      out.push({item, cx, l, r, tw});
      prev = r;
    }
    const bottom = Math.max(z * 1.4, maxB + 10);
    return {kind: 'rot', fs, out, bottom, maxB};
  };
  let xLayout = null;
  for (let fs = Math.round(z); fs >= 10 && !xLayout; fs--) xLayout = laySingle(fs);
  for (let fs = Math.round(z); fs >= 10 && !xLayout; fs--) xLayout = layTwo(fs);
  for (let fs = Math.round(z); fs >= 10 && !xLayout; fs--) xLayout = layRot(fs);
  if (!xLayout) xLayout = layRot(10) || laySingle(10) || layTwo(10);
  const xUnitZ = xUnitText ? Math.min(z, Math.max(26, Math.min(z * .9, 30))) : 0;
  const xUnitBand = xUnitZ ? xUnitZ * 1.35 : 0;
  const bottom = (xLayout ? xLayout.bottom : z * 2.15) + xUnitBand;
  const top = legend.height + z * 1.05;
  const plotH = Math.max(20, h - top - bottom);
  const Y = v => top + (1 - (v - scale.lo) / (scale.hi - scale.lo)) * plotH;
  let out = legend.markup;
  scale.ticks.forEach((t, i) => {
    const y = Y(t);
    const zero = Math.abs(t) < 1e-12;
    out += `<path d="M${plotL.toFixed(1)} ${y.toFixed(1)}H${plotR.toFixed(1)}" ` +
      `stroke="${zero ? 'var(--ink)' : 'var(--line)'}" stroke-width="${zero ? axis : 2}"/>`;
    if (ticksShown) {
      const tx = endRight ? plotL - tickGap : plotR + tickGap;
      out += label(tx, y + tickZ * .34, esc(tickTexts[i]), {
        raw: true, a: endRight ? 'end' : 'start', z: tickZ, c: 'var(--sub)'
      });
    }
  });
  let outX = '';
  if (xLayout) {
    const fs = xLayout.fs;
    xLayout.out.forEach(o => {
      if (xLayout.kind === 'single') {
        outX += label(o.cx, h - xUnitBand - fs * .42, esc(o.item.text), {
          raw: true, z: fs, c: 'var(--sub)'
        });
      } else if (xLayout.kind === 'two') {
        const by = h - xUnitBand - fs * .42 - o.row * fs * 1.12;
        outX += label(o.cx, by, esc(o.item.text), {
          raw: true, z: fs, c: 'var(--sub)'
        });
      } else {
        const yBase = h - xUnitBand - 4 - xLayout.maxB / 2 + fs * .35;
        outX += label(o.cx, yBase, esc(o.item.text), {
          raw: true, z: fs, c: 'var(--sub)', rot: -40
        });
      }
    });
  }
  if (xUnitText) {
    outX += label(plotR, h - xUnitZ * .3, esc(xUnitText), {
      raw: true, a: 'end', z: xUnitZ, w: 500, c: 'var(--sub)'
    });
  }
  const downsample = (pts) => {
    const step = Math.max(1, Math.ceil(pts.length / 600));
    const list = [];
    for (let i = 0; i < pts.length; i += step) list.push(pts[i]);
    const last = pts[pts.length - 1];
    if (list[list.length - 1] !== last) list.push(last);
    return list;
  };
  series.forEach((s, i) => {
    const pts = downsample(s.points);
    const d = pts.map((p, k) =>
      `${k ? 'L' : 'M'}${X(p[0]).toFixed(1)} ${Y(p[1]).toFixed(1)}`).join('');
    const c = colours[i];
    out += `<path class="dr" pathLength="1" style="--d:${+(i * .3).toFixed(2)}s" d="${d}" ` +
      `fill="none" stroke="${c.line}" stroke-width="${C().stroke || 6}" stroke-linejoin="round"` +
      `${ST.glow ? ' filter="url(#glow)"' : ''}/>`;
  });
  const lastPoint = s => s.points[s.points.length - 1];
  let marks = '';
  series.forEach((s, i) => {
    const c = colours[i];
    if (slide.dots || s.dots) {
      const step = Math.max(1, Math.ceil(s.points.length / 160));
      for (let k = 0; k < s.points.length; k += step) {
        marks += chMarker(X(s.points[k][0]), Y(s.points[k][1]), markerR * .62, i, c.fill);
      }
    }
    const endP = lastPoint(s);
    marks += chMarker(X(endP[0]), Y(endP[1]), markerR, i, c.fill);
  });
  let outEnds = '';
  if (!useLegend) {
    const lineH = nameSize * 1.18;
    const entries = series.map((s, i) => {
      const p = lastPoint(s);
      const hh = nameLines[i].length * lineH;
      return {i, cy: Y(p[1]), hh};
    }).sort((a, b) => a.cy - b.cy);
    for (let k = 1; k < entries.length; k++) {
      entries[k].cy = Math.max(entries[k].cy,
        entries[k - 1].cy + (entries[k - 1].hh + entries[k].hh) / 2 + 6);
    }
    const minTop = 4, maxBot = h - bottom - 2;
    if (entries.length) {
      let shift = 0;
      const lastBottom = entries[entries.length - 1].cy + entries[entries.length - 1].hh / 2;
      if (lastBottom > maxBot) shift = maxBot - lastBottom;
      const firstTop = entries[0].cy - entries[0].hh / 2 + shift;
      if (firstTop < minTop) shift += minTop - firstTop;
      entries.forEach(e => { e.cy += shift; });
    }
    entries.forEach(e => {
      const c = colours[e.i];
      const tx = endRight ? plotR + nameGap : plotL - nameGap;
      const a = endRight ? 'start' : 'end';
      const topLine = e.cy - e.hh / 2 + nameSize * .82;
      nameLines[e.i].forEach((line, k) => {
        outEnds += label(tx, topLine + k * lineH, esc(line), {
          raw: true, a, z: nameSize, w: 700, c: c.text, k: 'la',
          d: +(0.6 + e.i * .3).toFixed(2)
        });
      });
    });
  }
  let outSpecial = '';
  const ty = target ? Y(target.value) : 0;
  if (target) {
    outSpecial += `<path class="tg" d="M${plotL.toFixed(1)} ${ty.toFixed(1)}H${plotR.toFixed(1)}" ` +
      `fill="none" stroke="var(--sub)" stroke-width="2.5" stroke-dasharray="10 8"/>`;
  }
  if (marker) {
    const mxs = X(marker.x);
    const bot = (h - bottom).toFixed(1);
    outSpecial += `<path class="mkline" d="M${mxs.toFixed(1)} ${top.toFixed(1)}V${bot}" ` +
      `fill="none" stroke="var(--sub)" stroke-width="2.5" stroke-dasharray="6 7"/>`;
  }
  if (target) {
    const tz = Math.max(16, Math.min(z * .9, 26));
    const raw = chTargetText(slide, target, scale);
    const maxW = Math.min(w * .45, Math.max(80, plotW * .7));
    const shown = chTruncate(raw, maxW, tz, 600, fam);
    const zw = chWidth(shown, tz, 600, fam);
    const padX = tz * .28, padY = tz * .18;
    const boxes = [];
    const mapped = series.map(s => s.points.map(p => [X(p[0]), Y(p[1])]));
    const boxFor = (cx, anchor, by) => {
      let l = anchor === 'end' ? cx - zw : anchor === 'middle' ? cx - zw / 2 : cx;
      l = clamp(l, padX + 2, w - zw - padX - 2);
      const r = l + zw;
      return {l: l - padX, r: r + padX, t: by - tz * .86 - padY,
        b: by + tz * .24 + padY, lx: l, rwx: r};
    };
    const countHits = box => {
      let count = 0;
      mapped.forEach(pts => {
        for (let k = 1; k < pts.length; k++) {
          if (chSegBox(pts[k - 1][0], pts[k - 1][1], pts[k][0], pts[k][1], box)) count++;
        }
      });
      return count;
    };
    const xpos = [
      [plotL + 8, 'start'], [plotR - 8, 'end'],
      [plotL + plotW * .25, 'middle'], [plotL + plotW * .5, 'middle'],
      [plotL + plotW * .75, 'middle']
    ];
    for (const [cx, anchor] of xpos) {
      for (const above of [true, false]) {
        const by = above ? ty - tz * .55 - 4 : ty + tz * 1.15 + 4;
        const box = boxFor(cx, anchor, by);
        if (box.t < top + 2 || box.b > h - bottom - 2) continue;
        boxes.push({cx, anchor, by, box, hits: countHits(box)});
      }
    }
    if (!boxes.length) {
      for (const [cx, anchor] of xpos) {
        const above = ty - top > h - bottom - ty;
        const rawBy = above ? ty - tz * .55 - 4 : ty + tz * 1.15 + 4;
        const by = clamp(rawBy, top + tz * 1.12, h - bottom - tz * .45);
        const box = boxFor(cx, anchor, by);
        boxes.push({cx, anchor, by, box, hits: countHits(box)});
      }
    }
    boxes.sort((a, b) => a.hits - b.hits);
    const pick = boxes[0];
    outSpecial += chPlate(pick.cx, pick.by, shown, {
      a: pick.anchor, z: tz, w: 600, fam, c: 'var(--ink)', clampW: w
    }).markup;
  }
  if (marker) {
    const tz = Math.max(16, Math.min(z * .9, 26));
    const raw = chMarkerText(slide, marker, year, uniqX);
    const shown = chTruncate(raw, w * .4, tz, 600, fam);
    const tw = chWidth(shown, tz, 600, fam);
    const cx = clamp(X(marker.x), tw / 2 + 2, w - tw / 2 - 2);
    outSpecial += label(cx, Math.max(tz * .85, top - 4), esc(shown), {
      raw: true, z: tz, w: 600, c: 'var(--sub)', tip: shown === raw ? '' : raw
    });
  }
  svg.innerHTML = out + marks + outX + outEnds + outSpecial + '<g class="mk"></g>';
  return {X, Y, x0, x1, top, bot: h - bottom, series, scale, year, uniqX};
}

/* ---- hidden data table for screen readers ---- */
function chTable(slide, el, svg, info) {
  const id = 'chart-data-' + String(slide.id || el.id || 'chart').replace(/[^\w-]/g, '-');
  const unitRaw = plain(slide.unit || '');
  const xunit = plain(slide.xunit || '');
  const captionOf = () => {
    const parts = [plain(slide.title || '').trim()];
    if (slide.target) {
      const word = W.readTarget || 'Target';
      parts.push(`${word}: ${chTargetText(slide, chTarget(slide), info.scale)}`);
    }
    if (slide.marker) {
      const word = W.readMarker || 'Marker';
      const marker = {
        x: factNumber(slide.marker.x),
        text: slide.marker.label != null ? plain(slide.marker.label) : ''
      };
      parts.push(`${word}: ${chMarkerText(slide, marker, info.year, info.uniqX)}`);
    }
    return parts.join('. ');
  };
  let heads = [], rows = [];
  if (slide.series) {
    const unit = unitRaw;
    const xs = info.uniqX, year = info.year;
    const yVals = [];
    info.series.forEach(s => s.points.forEach(p => yVals.push(p[1])));
    const yDec = Math.max(slide.decimals ?? 0, neededDecimals(yVals));
    const xDec = year ? 0 : neededDecimals(xs);
    heads = [W.readSeries || 'Series', W.readX || 'x', W.readValue || 'Value'];
    let budget = 400;
    const per = Math.max(1, Math.floor(budget / Math.max(1, info.series.length)));
    info.series.forEach(s => {
      const step = Math.max(1, Math.ceil(s.points.length / Math.min(per, 200)));
      for (let k = 0; k < s.points.length; k += step) {
        const p = s.points[k];
        rows.push([s.name,
          formatNumber(p[0], {decimals: xDec, group: !year, unit: xunit}),
          formatNumber(p[1], {decimals: yDec, unit})]);
      }
      const last = s.points[s.points.length - 1];
      if ((s.points.length - 1) % step !== 0) {
        rows.push([s.name,
          formatNumber(last[0], {decimals: xDec, group: !year, unit: xunit}),
          formatNumber(last[1], {decimals: yDec, unit})]);
      }
    });
  } else if (info.multi) {
    const vals = [];
    info.rows.forEach(r => vals.push(...r.values));
    const dec = Math.max(slide.decimals ?? 0, neededDecimals(vals));
    const unit = unitRaw;
    heads = [W.readLabel || 'Label', ...info.keys];
    if (info.stacked) heads.push(W.readTotal || 'Total');
    info.rows.forEach(r => {
      const cells = [r.label, ...r.values.map(v => formatNumber(v, {decimals: dec, unit}))];
      if (info.stacked) {
        const total = r.values.reduce((a, b) => a + b, 0);
        const own = r.raw && r.raw.show != null;
        cells.push(own
          ? chShowText(plain(r.raw.show), unit)
          : formatNumber(total, {decimals: dec, unit}));
      }
      rows.push(cells);
    });
  } else {
    const vals = info.rows.map(r => r.value);
    const dec = Math.max(slide.decimals ?? 0, neededDecimals(vals));
    const unit = unitRaw;
    heads = [W.readLabel || 'Label', W.readValue || 'Value'];
    info.rows.forEach(r => {
      const cell = r.showText != null
        ? chShowText(r.showText, unit)
        : formatNumber(r.value, {decimals: dec, unit});
      rows.push([r.label, cell]);
    });
  }
  const table = document.createElement('table');
  table.id = id;
  table.className = 'chart-data';
  const cap = document.createElement('caption');
  cap.textContent = captionOf();
  table.appendChild(cap);
  const thead = document.createElement('thead');
  const hr = document.createElement('tr');
  heads.forEach(h => {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = h;
    hr.appendChild(th);
  });
  thead.appendChild(hr);
  table.appendChild(thead);
  const tbody = document.createElement('tbody');
  rows.forEach(cells => {
    const tr = document.createElement('tr');
    cells.forEach(cell => {
      const td = document.createElement('td');
      td.textContent = cell;
      tr.appendChild(td);
    });
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  const old = document.getElementById(id);
  if (old) old.remove();
  el.appendChild(table);
  svg.setAttribute('aria-describedby', id);
}

PART.chart = (slide, el) => ({
  draw() {
    const svg = $('.cht', el);
    const info = slide.series ? lines(svg, slide) : bars(svg, slide);
    chTable(slide, el, svg, info);
  }
});
