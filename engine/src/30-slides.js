/* The inside of each slide type: T maps a type name to the HTML for its slide content.
   Offers T and helpers fx, head, src, art, ownArt, photoTag, many, names, slider. */
const fx = (step, cls = '', delay = 0) =>
  `class="fx ${cls}" data-s="${step}"${delay ? ` style="--d:${delay}s"` : ''}`;
const head = slide => slide.title
  ? `<header class="h"><h2 ${fx(0)} data-fit>${tx(slide.title)}</h2></header>`
  : '';
const src = slide => slide.source ? `<p class="src">${tx(slide.source)}</p>` : '';
/* Style drawings are decorative and alone may be mirrored in RTL. */
const ownArt = html => {
  const text = String(html ?? '');
  if (!text) return text;
  return text.replace(/<([a-zA-Z][\w:-]*)([^<>]*?)>/, (all, tag, attrs) => {
    let rest = attrs.replace(/\s+aria-hidden\s*=\s*("[^"]*"|'[^']*'|[^\s>]+)/i, '');
    let cls = '';
    rest = rest.replace(/\s+class\s*=\s*"([^"]*)"/i, (m, v) => { cls = v; return ''; })
      .replace(/\s+class\s*=\s*'([^']*)'/i, (m, v) => { cls = v; return ''; });
    const list = (cls.trim() ? cls.trim() + ' ' : '') + 'art-own';
    return `<${tag}${rest} class="${list}" aria-hidden="true">`;
  });
};
const art = (slide, w, h) => {
  const name = slide.art;
  if (!name) return '';
  const deck = (window.KIT_ART || {})[name];
  const draw = deck || (ST.art || {})[name];
  if (!draw) return `<div class="art miss">art "${esc(name)}" not found</div>`;
  const svg = draw(w, h, slide);
  return deck ? svg : ownArt(svg);
};
const photoTag = (slide, extra = '') => {
  const fit = slide.image_fit === 'cover' ? 'cover'
    : slide.image_fit === 'contain' ? 'contain' : 'auto';
  const cls = ['photo', extra, fit === 'auto' ? 'fit-auto' : 'fit-' + fit]
    .filter(Boolean).join(' ');
  return `<img class="${cls}" src="${esc(slide.image || '')}" ` +
    `alt="${esc(plain(slide.image_alt || ''))}" decoding="async">`;
};
const many = () => (D.names || []).length > 4 ? ' many' : '';
const names = () => (D.names || []).map(name => `<span>${tx(name)}</span>`).join('');
const slider = option =>
  `<div class="sl"><span class="lab">${tx(option.label || '')} <b class="sv num"></b></span>` +
  `<div class="trk"><i class="fil"></i><div class="hit"></div>` +
  `<button class="knb" role="slider" aria-label="${esc(option.label || 'Value')}" ` +
  `aria-valuemin="${option.min}" aria-valuemax="${option.max}">${ownArt(ST.knob)}</button></div></div>`;

const T = {
  cover: slide =>
    `<div class="top"><span>${tx(slide.left || D.event || '')}</span>` +
    `<span>${tx(slide.right || '')}</span></div>` +
    `<h1 ${fx(0)} data-fit>${tx(slide.title || D.title)}</h1>` +
    `<p ${fx(1, 'sub')}>${tx(slide.subtitle || D.subtitle || '')}</p>` +
    `<div ${fx(1, 'names' + many(), .15)}>${names()}</div>` +
    `<div ${fx(1, slide.art ? 'art art-custom' : 'art', .1)}>` +
    `${slide.art ? art(slide, 1100, 1080) : ownArt(ST.cover ? ST.cover(slide, D) : '')}</div>`,
  section: slide =>
    `<p ${fx(0, 'nx')}>${tx(W.next)}</p>` +
    `<h2 ${fx(0, '', .1)} data-fit>${tx(slide.title)}</h2>` +
    `<p ${fx(1, 'who')}>${tx(slide.speaker || '')}</p>` +
    `<div ${fx(1, 'art')}>${ownArt(ST.section ? ST.section(slide, D) : '')}</div>`,
  statement: slide =>
    `<p ${fx(0, 'say')} data-fit>${tx(slide.text || slide.title)}</p>` +
    (slide.sub ? `<p ${fx(1, 'sub')}>${tx(slide.sub)}</p>` : '') +
    `<div ${fx(1, slide.art ? 'art art-custom' : 'art')}>` +
    `${slide.art ? art(slide, 640, 700) : ownArt(ST.mark ? ST.mark(slide) : '')}</div>`,
  points: slide => head(slide) +
    `<ol class="b pts n${slide.items.length}">` +
    slide.items.map((point, i) =>
      `<li ${fx(i + 1)}>${icon(point.icon)}<div><h3>${tx(point.head)}</h3>` +
      `<p>${tx(point.text || '')}</p></div></li>`
    ).join('') + '</ol>',
  number: slide => {
    const digits = plain(slide.number || '')
      .replace(/[^0-9\u0660-\u0669\u06F0-\u06F9]/g, '').length;
    const long = plain(slide.unit || '').length > 18 || digits >= 7;
    return head(slide) +
      `<div class="b one${long ? ' long' : ''}"><div ${fx(1, 'big')} data-fit>` +
      `<b data-to="${esc(fill(slide.number))}"${factMorph(slide.number)}>${tx(slide.number)}</b>` +
      `<span>${tx(slide.unit || '')}</span></div>` +
      `<p ${fx(2, 'say')}>${run1(slide.text)}</p></div>`;
  },
  compare: slide => {
    const hi = slide.hi === 'a' ? 'a' : slide.hi === 'none' ? '' : 'b';
    return head(slide) +
      `<div class="b cmp">` +
      [slide.a, slide.b].map((side, i) => {
        const key = 'ab'[i];
        return `<div ${fx(i + 1, 'side ' + key + (hi === key ? ' hi' : ''))}>` +
          `<h3>${tx(side.head)}</h3>` +
          `<p class="val${/[a-z]{3}/i.test(fill(side.value)) ? ' word' : ''}">` +
          `<b${factMorph(side.value)}>${tx(side.value || '')}</b><span>${tx(side.unit || '')}</span></p>` +
          `<p class="t">${tx(side.text || '')}</p></div>`;
      }).join('') +
      `</div><p ${fx(3, 'verdict')}>${run1(slide.verdict)}</p>`;
  },
  chart: slide => head(slide) +
    `<figure class="b fig ${slide.say ? 'half' : ''}">` +
    `<figcaption>${tx(slide.caption || '')}</figcaption>` +
    `<div class="plot"><svg ${fx(1, 'cht')} role="img" ` +
    `aria-label="${esc(plain(slide.title))}"></svg></div>` +
    `</figure>` +
    (slide.say ? `<p ${fx(2, 'say')}>${run1(slide.say)}</p>` : ''),
  explore: slide => head(slide) +
    `<figure class="b fig half"><figcaption>${tx(slide.caption || '')}</figcaption>` +
    `<div class="plot"><svg ${fx(0, 'cht')} role="img" ` +
    `aria-label="${esc(plain(slide.title))}"></svg></div>` +
    `</figure><p ${fx(0, 'say read')}></p>` + slider(slide.x),
  steps: slide => head(slide) +
    `<ol class="b stp n${slide.items.length}">` +
    slide.items.map((step, i) =>
      `<li ${fx(i + 1)}><i class="n">${typeof step.when === 'number'
        ? localDigits(step.when) : tx(step.when || localDigits(i + 1))}</i>` +
      `<div><h3>${tx(step.head)}</h3><p>${tx(step.text || '')}</p></div></li>`
    ).join('') + '</ol>',
  picture: slide => head(slide) +
    `<figure class="b pic"></figure>` +
    (slide.say ? `<p ${fx(2, 'say')}>${run1(slide.say)}</p>` : ''),
  thanks: slide =>
    `<div class="top"><span>${tx(D.event || '')}</span><span></span></div>` +
    `<h1 ${fx(0)} data-fit>${tx(slide.title || W.thanks)}</h1>` +
    `<p ${fx(1, 'sub')}>${tx(slide.text || '')}</p>` +
    `<div ${fx(1, 'names' + many(), .15)}>${names()}</div>` +
    `<div ${fx(1, slide.art ? 'art art-custom' : 'art', .1)}>` +
    `${slide.art ? art(slide, 1100, 1080) : ownArt(ST.cover ? ST.cover(slide, D, true) : '')}</div>`,
  custom: slide => {
    const html = fill(String(slide.html ?? ''));
    const plainText = html.replace(/<[^>]*>/g, ' ').replace(/&nbsp;/g, ' ').replace(/\s+/g, ' ').trim();
    const rich = /<(button|a\b|input|select|textarea|img|svg|table|video|audio|canvas|iframe|ul|ol)/i;
    const bare = plainText.length <= 24 && !rich.test(html);
    return head(slide) + `<div class="b cus${bare ? ' bare' : ''}">${html}</div>`;
  }
};
