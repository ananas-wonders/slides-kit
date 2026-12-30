/* Editorial: a magazine. Flat illustration, people seen from behind, no faces.
   Green field, amber for what matters. Every colour is a token in style.css. */
{
const path = {
  shoulders: 'M-150 900V420C-150 150 -120 112 -52 88C-34 80 -30 62 -30 34'
    + 'H30C30 62 34 80 52 88C120 112 150 150 150 420V900Z',
  neck: 'M-28 8H28V62C28 84 14 96 0 96S-28 84 -28 62Z',
  longHair: 'M-60 -36C-62 -116 62 -116 60 -36L70 104C40 124 -40 124 -70 104Z',
  scarf: 'M-62 -36C-64 -120 64 -120 62 -36C62 28 88 62 112 118'
    + 'C60 160 -60 160 -112 118C-88 62 -62 28 -62 -36Z',
  hatCrown: 'M-54 -44C-56 -112 56 -112 54 -44Z'
};
const bust = (k, x, y, z, coat, hair, neck) => {
  const sh = `<path fill="${coat}" d="${path.shoulders}"/>`;
  const nk = `<path fill="${neck}" d="${path.neck}"/>`;
  const h = {
    short: `<ellipse cy="-34" rx="54" ry="66" fill="${hair}"/>`,
    bun: `<ellipse cy="-34" rx="54" ry="64" fill="${hair}"/>`
      + `<circle cy="-108" r="28" fill="${hair}"/>`,
    long: `<path fill="${hair}" d="${path.longHair}"/>`,
    scarf: `<path fill="${hair}" d="${path.scarf}"/>`,
    hat: `<ellipse cy="-20" rx="52" ry="56" fill="${neck}"/>`
      + `<path fill="${hair}" d="${path.hatCrown}"/>`
      + `<rect x="-80" y="-52" width="160" height="17" rx="8.5" fill="${hair}"/>`
  }[k];
  const shownNeck = k == 'scarf' || k == 'long' ? '' : nk;
  return `<g transform="translate(${x} ${y}) scale(${z})">${sh}${shownNeck}${h}</g>`;
};
const R = (y, z, c, l, x0, dx) => l.map((k, i) => bust(
  k, x0 + i * dx, y + (i % 2 ? 14 * z : 0), z, ...c[i % c.length]
)).join('');
/* the audience, seen from the back row, looking at a lit screen: works for any talk */
const hall = (end) => {
  const mark = end
    ? '<path class="tick" d="M470 200L525 255L640 140" fill="none" stroke="var(--g4)" stroke-width="26"/>'
    : '<path d="M260 140H640M260 200H760M260 260H540" stroke="var(--g4)" stroke-width="20"/>';
  const lines = [
    [['var(--g14)','var(--g8)','var(--g17)'],
     ['var(--g15)','var(--g6)','var(--g19)'],
     ['var(--g13)','var(--g4)','var(--g17)']],
    [['var(--g11)','var(--g3)','var(--g16)'],
     ['var(--hi)','var(--hi-deep)','var(--hi-soft)'],
     ['var(--g10)','var(--g2)','var(--g16)'],
     ['var(--g12)','var(--g4)','var(--g16)']],
    [['var(--g3)','var(--g0)','var(--g11)'],
     ['var(--g5)','var(--g1)','var(--g11)'],
     ['var(--g2)','var(--g5)','var(--g11)']]
  ];
  return `<svg width="1090" height="1080">`
    + `<rect width="1090" height="1080" fill="var(--gr)"/>`
    + `<path d="M0 0H1090V420H0z" fill="var(--g4)"/>`
    + `<path d="M190 70H900V330H190z" fill="var(--lit)"/>`
    + `<path d="M190 330H900L1090 640H0z" fill="var(--g7)"/>`
    + `<path d="M190 330H900L970 440H120z" fill="var(--g9)"/>`
    + mark
    + R(500, .62, lines[0], ['short','scarf','hat','long','short','bun','scarf'], 70, 160)
    + R(650, .98, lines[1], ['hat','long','short','scarf','bun'], 60, 250)
    + R(870, 1.5, lines[2], ['scarf','short','bun'], 150, 400)
    + '</svg>';
};
/* small standing figures for diagrams: same shoulders, full length */
const TONE = ['var(--g6)','var(--g11)','var(--g14)','var(--g3)'];
const KIND = ['short','bun','long','hat','scarf'];
let q = 0;
const person = (x, y, h, c, o = '') => {
  const i = q++;
  const col = c || TONE[i % 4];
  const hair = c ? `color-mix(in srgb,${c} 30%,var(--shade))` : 'var(--ink)';
  const bun = KIND[i % 5] === 'bun' ? `<circle cy="-104" r="26" fill="${hair}"/>` : '';
  return `<g transform="translate(${x} ${y}) scale(${h / 470})" ${o}>`
    + `<path fill="${col}" d="M-104 0V-190C-104 -262 -84 -286 -40 -300`
    + `C-26 -306 -24 -316 -24 -334H24C24 -316 26 -306 40 -300`
    + `C84 -286 104 -262 104 -190V0Z"/>`
    + `<g transform="translate(0 -372) scale(.86)">`
    + `<ellipse cy="-34" rx="54" ry="64" fill="${hair}"/>${bun}</g></g>`;
};
/* A title whose last line holds one word gets the last two words kept together on that
   line when they fit, so no heading ends on a lonely word. */
const wordEndsAlone = node => {
  const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
  const lines = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) {
    const re = /\S+/g, raw = n.textContent;
    let m;
    while ((m = re.exec(raw))) {
      const range = document.createRange();
      range.setStart(n, m.index);
      range.setEnd(n, m.index + m[0].length);
      const rect = range.getClientRects()[0];
      if (!rect) continue;
      const line = lines.find(item => Math.abs(item.y - rect.top) < 4);
      if (line) line.words++;
      else lines.push({y: rect.top, words: 1});
    }
  }
  return lines.length > 1 && lines[lines.length - 1].words === 1;
};
const keepLastTwo = node => {
  if (node.dataset.widow || node.children.length) return;
  const words = node.textContent.trim().split(/\s+/);
  if (words.length < 4 || !wordEndsAlone(node)) return;
  const pair = document.createElement('span');
  pair.style.whiteSpace = 'nowrap';
  pair.textContent = words.slice(-2).join(' ');
  node.textContent = words.slice(0, -2).join(' ') + ' ';
  node.appendChild(pair);
  if (pair.getBoundingClientRect().width > node.clientWidth + 1) node.textContent = words.join(' ');
  else node.dataset.widow = '1';
};
KIT.style = {
  name: 'editorial',
  pace: 1000,
  stroke: 1.5,
  person,
  chart: { size: 31, stroke: 7, dot: 9, width: .7 },
  knob: '<svg width="44" height="44" viewBox="0 0 44 44">'
    + '<path d="M16 12L6 22L16 32M28 12L38 22L28 32" fill="none" stroke="var(--onhi)"'
    + ' stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  desk: (x, y, z) => `<path d="M${x} ${y}V${y - z * .62}H${x + z * .8}V${y}z" fill="var(--ink)"/>`
    + `<path d="M${x - z * .06} ${y - z * .62}H${x + z * .86}V${y - z * .74}H${x - z * .06}z"`
    + ` fill="var(--hi)"/>`,
  each(el, slide) {
    if (!el.querySelector) return;
    if (slide && slide.type === 'picture') {
      const say = el.querySelector(':scope > .say');
      const src = el.querySelector(':scope > .src');
      el.style.setProperty('--say-h', (say ? say.offsetHeight : 0) + 'px');
      el.style.setProperty('--src-h', (src ? src.offsetHeight : 0) + 'px');
      el.style.setProperty('--say-lift', say && src ? 36 + src.offsetHeight + 'px' : '0px');
    }
    const ownSrc = el.querySelector(':scope > .src');
    if (ownSrc) {
      const names = el.querySelector(':scope > .names');
      el.style.setProperty('--names-h', (names ? names.offsetHeight : 0) + 'px');
    }
    el.querySelectorAll('h1, .h h2, .t-section h2').forEach(keepLastTwo);
  },
  cover: (s, D, end) => hall(end),
  section: () => `<svg width="760" height="1080"><g>`
    + R(560, 2.1, [['var(--g5)','var(--g2)','var(--g11)'],
      ['var(--hi)','var(--hi-deep)','var(--hi-soft)']], ['bun'], 520, 300)
    + R(700, 2.4, [['var(--g3)','var(--g0)','var(--g11)']], ['short'], 180, 300)
    + `</g></svg>`
};
}
