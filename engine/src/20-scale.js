/* Number format, axis scale and locale parsing shared by charts and explore.
   Offers: formatNumber(), niceScale(), readNumber(), factNumber(), fmt(), ticks(), box(), at(). */

const LANG_LOCALE = {
  ar: 'ar-EG', de: 'de-DE', en: 'en-US', es: 'es-ES', fr: 'fr-FR',
  it: 'it-IT', nl: 'nl-NL', pl: 'pl-PL', pt: 'pt-PT', tr: 'tr-TR'
};
const localeTag = () => {
  let tag = D.locale;
  if (!tag && D.lang) {
    const lang = String(D.lang).trim().replace(/_/g, '-');
    const base = lang.split('-')[0].toLowerCase();
    tag = lang.includes('-') ? lang : (LANG_LOCALE[base] || lang);
  }
  tag = tag || 'en-US';
  if (!/-u-nu-/.test(tag)) {
    if (D.digits === 'latin') tag += '-u-nu-latn';
    else if (D.digits === 'arabic' && !/^ar(?:-|$)/i.test(tag)) tag += '-u-nu-arab';
  }
  try { new Intl.NumberFormat(tag); return tag; } catch (e) { return 'en-US'; }
};

/* The deck's own digits, so counters and clocks match the numbers in its slides. */
let digitsTag = null, digitList = null;
const localDigits = text => {
  const tag = localeTag();
  if (tag !== digitsTag) {
    digitsTag = tag;
    try {
      digitList = Array.from({length: 10}, (_, i) =>
        new Intl.NumberFormat(tag, {useGrouping: false}).format(i));
    } catch (e) {
      digitList = '0123456789'.split('');
    }
  }
  return String(text == null ? '' : text)
    .replace(/\d/g, digit => digitList[+digit]);
};

/* numbered lists in custom html count in the deck's digits */
if (localDigits('1') === '١') document.documentElement.dataset.digits = 'arab';

/* how many fraction digits a step needs, so 2.5 keeps its .5 */
const stepDecimals = step => {
  if (!Number.isFinite(step) || step === 0) return 0;
  let d = 0, x = Math.abs(step);
  while (Math.abs(x - Math.round(x)) > 1e-8 && d < 15) { x *= 10; d++; }
  return d;
};

/* smallest number of decimals that keeps every value exact and two different values different */
const neededDecimals = values => {
  const finite = values.filter(Number.isFinite);
  const distinct = new Set(finite).size;
  for (let d = 0; d <= 12; d++) {
    const exact = finite.every(v => Math.abs(v - Number(v.toFixed(d))) <= 1e-9 * Math.max(1, Math.abs(v)));
    if (!exact) continue;
    if (new Set(finite.map(v => Number(v.toFixed(d)))).size === distinct) return d;
  }
  return 12;
};

const percentSign = tag => {
  try {
    const system = new Intl.NumberFormat(tag).resolvedOptions().numberingSystem;
    if (system === 'latn') return '%';
    const part = new Intl.NumberFormat(tag, {style: 'percent'})
      .formatToParts(1).find(p => p.type === 'percentSign');
    return part ? part.value : '%';
  } catch (e) { return '%'; }
};
const unitText = (text, unit, tag) => {
  if (!unit) return text;
  const u = String(unit);
  if (u === '%' || u === '٪') return text + percentSign(tag || localeTag());
  return /^[°‰′″]/.test(u) || /^\s/.test(u) ? text + u : text + ' ' + u;
};

function formatNumber(value, opts = {}) {
  const v = typeof value === 'number' ? value : Number(value);
  if (!Number.isFinite(v)) return '—';
  let decimals = opts.decimals;
  if (decimals == null) decimals = opts.step != null ? stepDecimals(opts.step) : neededDecimals([v]);
  decimals = Math.max(0, Math.min(15, decimals));
  const group = opts.group !== false;
  let text;
  try {
    const fmtOpts = opts.compact
      ? { notation: 'compact', minimumFractionDigits: decimals, maximumFractionDigits: decimals }
      : { minimumFractionDigits: decimals, maximumFractionDigits: decimals, useGrouping: group };
    text = new Intl.NumberFormat(localeTag(), fmtOpts).format(v);
  } catch (e) {
    text = v.toFixed(decimals);
  }
  return unitText(text, opts.unit, localeTag());
}

/* Axis scale with honest zero option and 4 to 6 ticks; null when there is no finite range. */
function niceScale(min, max, opts = {}) {
  let lo = Number(min), hi = Number(max);
  if (!Number.isFinite(lo) || !Number.isFinite(hi)) return null;
  const target = opts.target ?? 4, includeZero = opts.includeZero !== false, maxTicks = opts.maxTicks ?? 7;
  if (lo > hi) [lo, hi] = [hi, lo];
  if (includeZero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); }
  if (lo === hi) {
    if (lo === 0) hi = 1;
    else { const pad = Math.abs(lo) * .1 || 1; lo -= pad; hi += pad; }
  }
  const raw = (hi - lo) / Math.max(1, target);
  let best = null;
  if (raw > 0 && Number.isFinite(raw)) {
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    for (const k of [1, 2, 2.5, 5, 10]) {
      const step = k * mag;
      if (!Number.isFinite(step) || step <= 0) continue;
      const nlo = Math.floor(lo / step + 1e-9) * step;
      const nhi = Math.ceil(hi / step - 1e-9) * step;
      const count = Math.round((nhi - nlo) / step) + 1;
      if (count > maxTicks || count < 2) continue;
      const score = Math.abs(count - (target + 1));
      if (!best || score < best.score) best = { step, nlo, nhi, count, score };
    }
  }
  if (!best) {
    const step = (hi - lo) || 1;
    return { lo, hi, step, decimals: Math.min(15, stepDecimals(step)), ticks: [lo, hi] };
  }
  const { step, nlo, nhi } = best;
  const decimals = Math.min(15, stepDecimals(step));
  const clean = v => Object.is(v, -0) ? 0 : Number(v.toFixed(Math.min(15, decimals + 2)));
  const count = Math.round((nhi - nlo) / step) + 1;
  const ticks = [];
  for (let i = 0; i < count; i++) ticks.push(clean(nlo + i * step));
  return { lo: clean(nlo), hi: clean(nhi), step, decimals, ticks };
}

const normDigits = s => String(s)
  .replace(/[\u0660-\u0669]/g, c => String(c.charCodeAt(0) - 0x0660))
  .replace(/[\u06F0-\u06F9]/g, c => String(c.charCodeAt(0) - 0x06F0));

const separators = tag => {
  let dec = '.', grp = ',';
  try {
    for (const part of new Intl.NumberFormat(tag).formatToParts(12345.6)) {
      const raw = normDigits(part.value).replace(/\u066B/g, '.').replace(/\u066C/g, ',');
      if (part.type === 'decimal') dec = raw;
      if (part.type === 'group') grp = raw;
    }
  } catch (e) {}
  if (dec.length !== 1 || dec === grp) dec = '.';
  if (grp.length !== 1 || grp === dec) grp = dec === '.' ? ',' : '.';
  return { dec, grp };
};

/* Read a number written in the deck's locale, with grouping and Arabic-Indic digits. */
function readNumber(text) {
  if (typeof text === 'number') return Number.isFinite(text) ? text : null;
  if (text == null) return null;
  let s = String(text).trim();
  if (!s) return null;
  if (/^\{\{[\w-]+\}\}$/.test(s)) return factNumber(s);
  s = normDigits(s).replace(/\u066B/g, '.').replace(/\u066C/g, ',')
    .replace(/[\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]/g, '').trim();
  let sign = 1;
  if (/^[\-\u2212]/.test(s)) { sign = -1; s = s.slice(1); }
  else if (/^\+/.test(s)) s = s.slice(1);
  s = s.replace(/[\s\u00a0\u2007\u2009\u202f]/g, '');
  if (!/\d/.test(s)) return null;
  s = s.replace(/[^0-9.,]/g, '');
  const { dec, grp } = separators(localeTag());
  const dots = (s.match(/\./g) || []).length, commas = (s.match(/,/g) || []).length;
  let decimalChar = null;
  if (dots && commas) {
    decimalChar = s.lastIndexOf('.') > s.lastIndexOf(',') ? '.' : ',';
  } else if (dots || commas) {
    const ch = dots ? '.' : ',', count = dots || commas;
    const after = s.slice(s.lastIndexOf(ch) + 1).replace(/[^0-9]/g, '');
    if (count > 1) {
      const grouped = s.split(ch).slice(1).every(part => part.length === 3);
      decimalChar = grouped ? null : ch;
    } else if (ch === dec) {
      decimalChar = ch;
    } else if (ch === grp) {
      decimalChar = after.length === 3 && s.split(ch)[0] !== '0' ? null : ch;
    } else {
      decimalChar = ch;
    }
  }
  let num;
  if (!decimalChar) {
    num = s.replace(/[.,]/g, '');
  } else {
    const at = s.lastIndexOf(decimalChar);
    num = s.slice(0, at).replace(/[.,]/g, '') + '.' + s.slice(at + 1).replace(/[.,]/g, '');
  }
  if (!/^\d*(\.\d*)?$/.test(num) || !/\d/.test(num)) return null;
  const n = Number(num);
  return Number.isFinite(n) ? sign * n : null;
}

/* A bar or point value: a number, or "{{id}}" resolved from the fact's numeric value. */
function factNumber(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (value == null) return null;
  const s = String(value).trim();
  const m = s.match(/^\{\{([\w-]+)\}\}$/);
  if (!m) return readNumber(s);
  const fact = F[m[1]];
  if (!fact) return null;
  if (typeof fact.value === 'number') return Number.isFinite(fact.value) ? fact.value : null;
  if (typeof fact.value === 'string' && /^\{\{/.test(fact.value.trim())) return null;
  return readNumber(fact.value);
}

/* old names kept for explore and KIT.fmt */
const fmt = (v, d) => formatNumber(v, {decimals: d});
const ticks = max => {
  const scale = niceScale(0, max);
  return scale ? scale.ticks : [];
};
function box(svg) {
  const w = svg.parentElement.clientWidth || svg.clientWidth;
  const h = svg.clientHeight || svg.parentElement.clientHeight;
  svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
  return [w, h];
}
const at = (points, x) => {
  if (!points || !points.length) return null;
  if (x <= points[0][0]) return points[0][1];
  for (let i = 1; i < points.length; i++) {
    if (x <= points[i][0]) {
      const [a, b] = [points[i - 1], points[i]];
      if (b[0] === a[0]) return b[1];
      return lerp(a[1], b[1], (x - a[0]) / (b[0] - a[0]));
    }
  }
  return points[points.length - 1][1];
};
if (KIT) Object.assign(KIT, {formatNumber, niceScale, readNumber, factNumber});
