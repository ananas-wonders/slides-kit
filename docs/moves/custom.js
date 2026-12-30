
const who = (x, y, z, c, key) => `<g${key ? ` data-morph="${key}"` : ''}>${KIT.style.person(x, y, z, c)}</g>`;
KIT_ART.one = (w, h) => `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="One person">
  <g class="fx" data-s="1">${who(w * .5, h * .94, h * .8, 'var(--hi)', 'asker')}</g></svg>`;
KIT_ART.team = (w, h) => { const x = i => w * (.14 + .18 * i), y = h * .92, z = h * .42;
  return `<svg viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" role="img" aria-label="Five people joined by a line">
  <g class="fx" data-s="1">${[0, 1, 2, 3, 4].map(i => who(x(i), y, z, i ? 'var(--ink)' : 'var(--hi)', i ? '' : 'asker')).join('')}</g>
  <g class="fx" data-s="2">${[0, 1, 2, 3].map(i => `<path d="M${x(i)} ${y - z - 24}C${x(i) + 60} ${y - z - 130} ${x(i + 1) - 60} ${y - z - 130} ${x(i + 1)} ${y - z - 24}" fill="none" stroke="var(--ink)" stroke-width="7"/>`).join('')}</g></svg>`; };
