/* Four concept sketches for the first vote, in the style tokens. */
(function () {
  const A = window.KIT_ART;
  const box = (w, h, body) => `<svg viewBox="0 0 360 220" width="${w || 360}" height="${h || 220}" preserveAspectRatio="xMidYMid meet" stroke-linejoin="round">${body}</svg>`;
  A.harbour = (w, h) => box(w, h,
    `<path d="M24 156h312v46H24z" fill="var(--c2,#1F5FA8)"/>` +
    `<rect x="92" y="32" width="176" height="124" fill="var(--ink)"/>` +
    `<rect x="112" y="52" width="62" height="84" fill="var(--hi)"/>` +
    `<rect x="190" y="52" width="58" height="48" fill="var(--bg)"/>` +
    `<path d="M40 164c26-18 52-18 78 0s52 18 78 0 52-18 78 0 38 16 62 4" fill="none" stroke="var(--bg)" stroke-width="8" stroke-linecap="round"/>`);
  A.hill = (w, h) => box(w, h,
    `<path d="M0 190L118 78l64 54 78-86 100 144z" fill="var(--c4,#5C6E4F)"/>` +
    `<path d="M24 188C96 152 162 124 232 96s88-32 118-44" fill="none" stroke="var(--hi)" stroke-width="14" stroke-linecap="round"/>` +
    `<circle cx="256" cy="80" r="17" fill="var(--ink)"/>`);
  A.depot = (w, h) => box(w, h,
    `<path d="M40 88L180 28l140 60v106H40z" fill="var(--ink)"/>` +
    `<rect x="78" y="108" width="204" height="72" fill="var(--bg)"/>` +
    `<rect x="101" y="126" width="62" height="40" fill="var(--hi)"/>` +
    `<rect x="185" y="126" width="76" height="40" fill="var(--c3,#B03A52)"/>` +
    `<circle cx="106" cy="190" r="14" fill="var(--ink)"/><circle cx="254" cy="190" r="14" fill="var(--ink)"/>`);
  A.seafront = (w, h) => box(w, h,
    `<circle cx="264" cy="62" r="38" fill="var(--hi)"/>` +
    `<path d="M0 168c42-26 84-26 126 0s84 26 126 0 84-26 108-12v64H0z" fill="var(--c2,#1F5FA8)"/>` +
    `<path d="M34 204V120M90 204V120M146 204V120M202 204V120M258 204V120M314 204V120" stroke="var(--ink)" stroke-width="9"/>` +
    `<path d="M22 124H330" stroke="var(--ink)" stroke-width="10"/>`);
})();
