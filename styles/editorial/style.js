/* Editorial: a magazine. Flat illustration, people cut from paper, no faces.
   Green field, amber for what matters. Every colour is a token in style.css. */
{
/* Cut paper: every person is two shapes cut by hand, a head and a body, 100 units tall.
   No arms, legs or faces. The one that matters always has the same cut, so it stays the same person. */
const HEADS = [
  'M-16 -79C-15 -96 13 -98 16 -80C18 -64 6 -56 -3 -57C-13 -58 -17 -67 -16 -79Z',
  'M-15 -82C-11 -99 15 -96 16 -79C17 -65 3 -55 -7 -59C-15 -62 -17 -72 -15 -82Z',
  'M-14 -84C-8 -98 11 -99 15 -85C19 -71 9 -57 -2 -57C-14 -57 -18 -72 -14 -84Z'
];
const BODIES = [
  'M-31 0C-34 -29 -22 -49 -2 -51C19 -53 34 -33 30 0Z',
  'M-29 0C-32 -33 -17 -52 4 -50C24 -48 33 -28 31 0Z',
  'M-30 0C-31 -26 -25 -46 -6 -50C14 -54 31 -38 30 0Z'
];
const LONG = [
  'M-44 260L-42 -6C-41 -33 -24 -49 -2 -51C22 -53 43 -35 42 -4L45 260Z',
  'M-42 260L-43 -2C-42 -36 -17 -52 5 -50C28 -48 42 -30 43 -6L42 260Z',
  'M-45 260L-41 -8C-40 -30 -26 -46 -6 -50C16 -54 41 -40 42 -2L44 260Z'
];
let seat = 0;
/* somebody in the audience: only head and shoulders, the rest is behind the next row */
const bust = (k, x, y, z, coat, hair) => {
  const n = seat++ % 3;
  return `<g transform="translate(${x} ${y}) scale(${z * 3.3}) translate(0 70)">`
    + `<path fill="${coat}" d="${LONG[n]}"/><path fill="${hair}" d="${HEADS[n]}"/></g>`;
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
/* small figures for diagrams */
const TONE = ['var(--g6)','var(--g11)','var(--g14)','var(--g3)'];
let q = 0;
const person = (x, y, h, c, o = '') => {
  const n = c === 'var(--hi)' ? 0 : ++q % 3;
  return `<g transform="translate(${x} ${y}) scale(${h / 100})" fill="${c || TONE[q % 4]}" ${o}>`
    + `<path d="${BODIES[n]}"/><path d="${HEADS[n]}"/></g>`;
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
  motion: { gap: 130, ms: 950, far: 12 },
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
