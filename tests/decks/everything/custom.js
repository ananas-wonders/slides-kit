KIT_ART.badge = (w, h) => `<svg width="${w}" height="${h}" viewBox="0 0 640 700" role="img" aria-label="Circle badge">`
  + `<circle cx="320" cy="310" r="210" fill="none" stroke="var(--hi)" stroke-width="18"/>`
  + `<text x="320" y="350" text-anchor="middle" font-size="120" font-weight="700" fill="var(--ink)">OK</text></svg>`;
KIT_PARTS.tap = (s, el) => {
  let n = 0;
  const b = el.querySelector('.tap');
  const show = () => { b.textContent = 'Pressed ' + n + ' times'; };
  b.addEventListener('click', () => { n += 1; show(); });
  return { reset() { n = 0; show(); } };
};
