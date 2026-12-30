/* Brand logo and footer from deck.brand. Wraps slide builders so a deck without a brand
   keeps the same markup; picks the logo form and footer ink from the ground they stand on. */
{
const brand = D.brand || {};
const hasBrandLogo = !!brand.logo;
const hasBrandFoot = !!brand.footer;
const brandLong = hasBrandFoot && brand.footer.length > 70;
const brandBand = hasBrandFoot || (hasBrandLogo && brand.logo_everywhere === true);
const stageBox = document.getElementById('stage');
if (stageBox && brandBand) {
  stageBox.classList.add('has-brand-foot');
  if (brandLong) stageBox.classList.add('has-brand-foot-long');
}
const isBrandEdge = slide => slide.type === 'cover' || slide.type === 'thanks';
const brandImg = () =>
  `<img class="brand-img" src="${esc(brand.logo)}" alt="${esc(brand.logo_alt || '')}">`;
const brandSlide = slide => {
  if (!hasBrandLogo && !hasBrandFoot) return '';
  if (isBrandEdge(slide)) {
    if (!hasBrandLogo) return '';
    return `<div class="brand-logo brand-logo-hero">${brandImg()}</div>`;
  }
  const showLogo = hasBrandLogo && brand.logo_everywhere === true;
  const showFoot = hasBrandFoot && slide.type !== 'section';
  if (!showLogo && !showFoot) return '';
  const foot = showFoot ? `<span class="brand-foot" dir="auto">${tx(brand.footer)}</span>` : '';
  const mini = showLogo
    ? `<span class="brand-logo brand-logo-mini">${brandImg()}</span>`
    : '';
  const long = showFoot && brandLong ? ' brand-corner-long' : '';
  return `<div class="brand-corner${showFoot ? '' : ' brand-corner-logo'}${long}">${foot}${mini}</div>`;
};
if (hasBrandLogo || hasBrandFoot) {
  Object.keys(T).forEach(type => {
    const build = T[type];
    T[type] = slide => brandSlide(slide) + build(slide);
  });
  /* Quiz and vote builders load in 42-quiz.js and 44-vote.js, after this file. */
  ['quiz', 'vote'].forEach(type => {
    if (type in T) return;
    let build;
    Object.defineProperty(T, type, {
      configurable: true, enumerable: true,
      get() { return build ? slide => brandSlide(slide) + build(slide) : undefined; },
      set(fn) { build = fn; },
    });
  });
}

const brandRgb = value => {
  const text = String(value || '').trim();
  if (!text || text === 'none' || text === 'transparent') return null;
  if (/^#[0-9a-f]{3,8}$/i.test(text)) {
    let hex = text.slice(1);
    if (hex.length === 3 || hex.length === 4) hex = hex.split('').map(c => c + c).join('');
    if (hex.length !== 6 && hex.length !== 8) return null;
    const n = i => parseInt(hex.slice(i, i + 2), 16);
    return {r: n(0), g: n(2), b: n(4), a: hex.length === 8 ? n(6) / 255 : 1};
  }
  const nums = text.match(/-?[\d.]+/g);
  if (!nums || nums.length < 3) return null;
  const raw = nums.slice(0, 4).map(Number);
  const srgb = /^color\(/i.test(text);
  const scale = (v, i) => srgb ? v * 255 : (text.includes('%') && i < 3 ? v * 2.55 : v);
  const pctA = text.slice(text.lastIndexOf('/')).includes('%');
  const a = raw.length > 3 ? (pctA ? raw[3] / 100 : raw[3]) : 1;
  const out = {r: scale(raw[0], 0), g: scale(raw[1], 1), b: scale(raw[2], 2), a};
  return [out.r, out.g, out.b].every(v => Number.isFinite(v)) ? out : null;
};
const brandLinear = value => {
  const v = value / 255;
  return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4;
};
const brandLum = rgb => .2126 * brandLinear(rgb.r) + .7152 * brandLinear(rgb.g)
  + .0722 * brandLinear(rgb.b);
const brandRatio = (a, b) => {
  const hi = Math.max(brandLum(a), brandLum(b));
  const lo = Math.min(brandLum(a), brandLum(b));
  return (hi + .05) / (lo + .05);
};
const brandOver = (base, top) => {
  if (!top || top.a <= .02) return base;
  if (!base) return top.a >= .98 ? {r: top.r, g: top.g, b: top.b, a: 1} : null;
  const a = top.a;
  return {r: base.r * (1 - a) + top.r * a, g: base.g * (1 - a) + top.g * a,
    b: base.b * (1 - a) + top.b * a, a: 1};
};
const brandFilled = colour => {
  const rgb = brandRgb(colour);
  return !!rgb && rgb.a > .05;
};
const brandIsDark = rgb => brandLum(rgb) < .45 && brandRatio(rgb, {r: 255, g: 255, b: 255}) >= 3;
const brandTextOn = rgb => {
  const white = {r: 255, g: 255, b: 255};
  const dark = {r: 0x10, g: 0x12, b: 0x16};
  const black = {r: 0, g: 0, b: 0};
  const w = brandRatio(rgb, white), d = brandRatio(rgb, dark);
  if (Math.max(w, d) >= 4.5) return w >= d ? '#FFFFFF' : '#101216';
  return brandRatio(rgb, black) >= 4.5 ? '#000000' : (w >= d ? '#FFFFFF' : '#101216');
};

const BRAND_STAGE = document.getElementById('stage');
const brandScale = () => {
  const r = BRAND_STAGE ? BRAND_STAGE.getBoundingClientRect() : {left: 0, top: 0, width: 1920};
  return {base: r, k: r.width / 1920 || 1};
};
const brandBox = el => {
  const r = el.getBoundingClientRect();
  const {base, k} = brandScale();
  return {l: (r.left - base.left) / k, t: (r.top - base.top) / k,
    r: (r.right - base.left) / k, b: (r.bottom - base.top) / k,
    w: r.width / k, h: r.height / k};
};
const brandPseudoBox = (el, pseudo) => {
  const ps = getComputedStyle(el, pseudo);
  if (!ps || ps.content === 'none' || ps.display === 'none' || ps.visibility === 'hidden') {
    return null;
  }
  if (ps.position !== 'absolute' && ps.position !== 'fixed') return null;
  const bg = brandRgb(ps.backgroundColor);
  if (!bg || bg.a <= .02) return null;
  const w = parseFloat(ps.width), h = parseFloat(ps.height);
  if (!(w > 0) || !(h > 0)) return null;
  const eb = brandBox(el);
  const left = parseFloat(ps.left), right = parseFloat(ps.right);
  const top = parseFloat(ps.top), bottom = parseFloat(ps.bottom);
  const x = Number.isFinite(left) ? eb.l + left
    : Number.isFinite(right) ? eb.l + eb.w - right - w : eb.l;
  const y = Number.isFinite(top) ? eb.t + top
    : Number.isFinite(bottom) ? eb.t + eb.h - bottom - h : eb.t;
  return {box: {l: x, t: y, r: x + w, b: y + h}, color: brandRgb(ps.backgroundColor)};
};
const brandLayers = slide => {
  const layers = [];
  const slideBox = brandBox(slide);
  const style = getComputedStyle(slide);
  let base = brandRgb(style.backgroundColor);
  if (!base || base.a <= .02) {
    if (style.backgroundImage && style.backgroundImage !== 'none') {
      base = brandRgb(style.getPropertyValue('--bg'));
    }
    if (!base || base.a <= .02) {
      const ink = brandRgb(style.color);
      base = ink && brandLum(ink) > .5 ? {r: 6, g: 12, b: 30, a: 1} : {r: 241, g: 242, b: 236, a: 1};
    }
  }
  layers.push({box: slideBox, color: base});
  for (const pseudo of ['::before', '::after']) {
    const found = brandPseudoBox(slide, pseudo);
    if (found) layers.push(found);
  }
  slide.querySelectorAll('*').forEach(el => {
    if (el.closest('.brand-corner,.brand-logo,.sr,.chart-data')) return;
    const box = brandBox(el);
    if (box.r - box.l < 1 || box.b - box.t < 1) return;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || +cs.opacity < .05) return;
    let colour = brandRgb(cs.backgroundColor);
    if (!colour || colour.a <= .02) {
      if (cs.backgroundImage && cs.backgroundImage !== 'none' &&
          el.matches('.panel-card,.b,.fig,.side,.pic,.one,.cmp,.cal-fig,.qmain,.team,.slide')) {
        colour = brandRgb(cs.getPropertyValue('--bg'));
      }
    }
    if (colour && colour.a > .02) layers.push({box, color: colour});
  });
  return layers;
};
const brandGroundAt = (layers, box) => {
  const x = (box.l + box.r) / 2, y = (box.t + box.b) / 2;
  let ground = null;
  for (const layer of layers) {
    if (x < layer.box.l || x > layer.box.r || y < layer.box.t || y > layer.box.b) continue;
    ground = brandOver(ground, layer.color);
    if (ground && ground.a >= .98) ground = {r: ground.r, g: ground.g, b: ground.b, a: 1};
  }
  return ground || {r: 255, g: 255, b: 255, a: 1};
};
const brandGround = all => {
  const slides = all === false ? $$('.slide.on') : $$('.slide');
  slides.forEach(slide => {
    const layers = brandLayers(slide);
    $$('.brand-logo', slide).forEach(box => {
      const img = $('.brand-img', box);
      if (!img) return;
      const ground = brandGroundAt(layers, brandBox(box));
      const dark = brandIsDark(ground);
      box.classList.toggle('brand-plate', dark && !brand.logo_dark);
      const want = dark && brand.logo_dark ? brand.logo_dark : brand.logo;
      if (img.getAttribute('src') !== want) img.setAttribute('src', want);
    });
    const corner = $('.brand-corner', slide);
    if (corner && $('.brand-foot', corner)) {
      const ground = brandGroundAt(layers, brandBox(corner));
      corner.style.color = brandTextOn(ground);
    }
  });
};

const brandGap = 24;
const brandMoveY = (el, dy) => {
  if (!el || !Number.isFinite(dy) || Math.abs(dy) < .5) return false;
  const top = parseFloat(getComputedStyle(el).top);
  if (!Number.isFinite(top)) return false;
  el.style.top = `${top + dy}px`;
  return true;
};
const brandHits = (a, b, tol = 2) =>
  Math.min(a.r, b.r) - Math.max(a.l, b.l) > tol &&
  Math.min(a.b, b.b) - Math.max(a.t, b.t) > tol;
const brandCoverFit = () => {
  const slide = $('.slide.on');
  if (!slide || !isBrandEdge({type: (slide.className.match(/t-(\w+)/) || [])[1]})) return;
  const hero = $('.brand-logo-hero', slide);
  if (!hero) return;
  const title = $('h1', slide);
  const top = $('.top', slide);
  const sub = $('.sub', slide);
  const names = $('.names', slide);
  if (!title) return;
  for (let round = 0; round < 12; round++) {
    let changed = false;
    const tb = top && top.offsetParent !== null ? brandBox(top) : null;
    const hb = brandBox(title);
    const lb = brandBox(hero);
    const sb = sub && sub.offsetParent !== null ? brandBox(sub) : null;
    const nb = names && names.offsetParent !== null ? brandBox(names) : null;
    if (tb && brandHits(tb, lb)) {
      changed = brandMoveY(top, lb.b + 18 - tb.t) || changed;
    }
    if (tb && brandHits(tb, hb) && brandMoveY(title, tb.b + brandGap - hb.t)) changed = true;
    if (sb && brandHits(sb, hb)) {
      changed = brandMoveY(sub, hb.b + brandGap - sb.t) || changed;
    }
    if (hb && nb && brandHits(hb, nb)) {
      const ns = parseFloat(getComputedStyle(names).fontSize);
      if (ns > 15) {
        names.style.fontSize = `${Math.max(15, ns * .92)}px`;
        changed = true;
      } else {
        const hs = parseFloat(getComputedStyle(title).fontSize);
        if (hs > 40) {
          title.style.fontSize = `${Math.max(40, hs * .95)}px`;
          changed = true;
        }
      }
    }
    if (sb && nb && brandHits(sb, nb)) {
      const free = nb.t - brandGap - sb.h;
      const titleGap = hb.b + brandGap;
      if (free >= titleGap) {
        const top = parseFloat(getComputedStyle(sub).top);
        sub.style.top = `${Math.max(titleGap, free)}px`;
        changed = changed || Math.abs(parseFloat(getComputedStyle(sub).top) - top) > .5;
      } else {
        const size = parseFloat(getComputedStyle(sub).fontSize);
        if (size > 26) {
          sub.style.fontSize = `${Math.max(26, size * .94)}px`;
          changed = true;
        } else {
          const ns = parseFloat(getComputedStyle(names).fontSize);
          if (ns > 18) {
            names.style.fontSize = `${Math.max(18, ns * .94)}px`;
            changed = true;
          }
        }
      }
    }
    if (nb && lb && brandHits(nb, lb)) {
      const ns = parseFloat(getComputedStyle(names).fontSize);
      if (ns > 18) {
        names.style.fontSize = `${Math.max(18, ns * .94)}px`;
        changed = true;
      }
    }
    if (sb && lb && brandHits(sb, lb)) {
      changed = brandMoveY(sub, lb.b + 18 - sb.t) || changed;
    }
    if (!changed) break;
  }
};
if (hasBrandLogo || hasBrandFoot) {
  on('ready', () => { brandGround(true); brandCoverFit(); });
  on('show', () => { brandGround(false); brandCoverFit(); });
}
}
