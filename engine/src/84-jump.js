/* Jump (G): type a number or letters of a title, arrows and Enter to go.
   The list groups slides by section, marks optional and backup slides, and scrolls when long.
   G G or KIT.jumpBack() returns to the slide the last jump left. */
let jumpFrom = null, jumpQuery = '', jumpActive = 0, jumpItems = [];

const jumpTitle = slide => plain(slide.title || slide.question || slide.text || '')
  || (slide.type === 'cover' ? plain(D.title) : slide.type);

function jumpBackLabel() {
  const slide = jumpFrom != null ? L[jumpFrom] : null;
  if (slide && slide.n) return inputWord('jumpBack').replace('{n}', localDigits(slide.n));
  return inputWord('jumpBackPrev');
}

function jumpHtml() {
  const groups = [];
  D.sections.forEach((section, k) => {
    const items = [];
    for (let i = 0; i < MAIN; i++) if (L[i].k === k) items.push(i);
    if (items.length) groups.push({title: section.title || '', items});
  });
  if (L.length > MAIN) {
    const items = [];
    for (let i = MAIN; i < L.length; i++) items.push(i);
    groups.push({title: inputWord('jumpBackup'), items});
  }
  const body = groups.map(group => {
    const rows = group.items.map(i => {
      const slide = L[i];
      const badges = [];
      const badge = text => `<span class="jump-badge">${esc(text)}</span>`;
      if (slide.optional) badges.push(badge(inputWord('jumpOptional')));
      if (i >= MAIN) badges.push(badge(inputWord('jumpBackupSlide')));
      if (slide.auto) badges.push(badge(inputWord('jumpSectionSlide')));
      const num = slide.n
        ? `<span class="jump-num num">${localDigits(slide.n)}</span>`
        : '<span class="jump-num"></span>';
      const cls = slide.auto ? 'jump-row jump-section' : 'jump-row';
      return `<li data-item="${i}"><button type="button" class="${cls}" data-i="${i}">` +
        `${num}<span class="jump-title">${esc(jumpTitle(slide))}</span>${badges.join('')}</button></li>`;
    }).join('');
    const head = group.items.some(i => L[i].auto)
      ? '' : `<h3>${esc(plain(group.title))}</h3>`;
    return `<section class="jump-group">${head}<ul>${rows}</ul></section>`;
  }).join('');
  const back = jumpFrom != null && L[jumpFrom]
    ? `<button type="button" class="jump-back" data-jump-back>${esc(jumpBackLabel())}</button>` : '';
  const label = esc(inputWord('jump'));
  const close = `<button type="button" class="panel-close" data-close ` +
    `aria-label="${esc(inputWord('jumpClose'))}">×</button>`;
  const empty = `<p class="jump-empty" hidden dir="auto">` +
    `${esc(inputWord('jumpNone'))}</p>`;
  const count = `<p class="jump-count sr" role="status" aria-live="polite"></p>`;
  return `<header class="panel-head"><div>` +
    `<h2 dir="auto">${label}</h2>` +
    `<p class="panel-sub jump-query"><span class="jump-typed"></span></p></div>` +
    `<div class="jump-head-actions">${back}${close}</div></header>` +
    `<div class="jump-list">${body}${empty}${count}</div>`;
}

function renderJump() {
  if (!isPanel('jump')) return;
  const list = $('#panel .jump-list');
  if (!list) return;
  const q = jumpQuery.trim();
  const ql = normDigits(q.toLowerCase());
  const numeric = /^\d+$/.test(ql);
  const shown = [];
  $$('.jump-group', list).forEach(group => {
    let any = false;
    $$('li', group).forEach(item => {
      const i = +item.dataset.item, slide = L[i];
      const title = normDigits(jumpTitle(slide).toLowerCase());
      const num = slide.n ? normDigits(String(slide.n)) : '';
      const match = !ql || (numeric
        ? (num && num.startsWith(ql)) || title.includes(ql)
        : title.includes(ql));
      item.hidden = !match;
      if (match) { any = true; shown.push(i); }
    });
    group.hidden = !any;
  });
  jumpItems = shown;
  const empty = $('.jump-empty', list);
  if (empty) empty.hidden = jumpItems.length > 0;
  const counter = $('.jump-count', list);
  if (counter) counter.textContent = wordFill(W.jumpCount, {n: localDigits(shown.length)});
  const typed = $('#panel .jump-typed');
  if (typed) {
    typed.textContent = jumpQuery || inputWord('jumpHint');
    typed.classList.toggle('empty', !jumpQuery);
  }
  const exact = numeric
    ? jumpItems.findIndex(i => L[i].n && normDigits(String(L[i].n)) === ql) : -1;
  jumpActive = exact >= 0 ? exact : 0;
  paintJump();
}

function paintJump() {
  if (!isPanel('jump')) return;
  const active = jumpItems[jumpActive];
  $$('#panel .jump-row').forEach(row => {
    const on = +row.dataset.i === active;
    row.classList.toggle('on', on);
    if (on) row.setAttribute('aria-current', 'true');
    else row.removeAttribute('aria-current');
    if (on) row.scrollIntoView({block: 'nearest'});
  });
}

function moveJump(delta) {
  if (!jumpItems.length) return;
  jumpActive = (jumpActive + delta + jumpItems.length) % jumpItems.length;
  paintJump();
}

function setJumpQuery(text) {
  jumpQuery = text;
  renderJump();
}

function jumpGo(index) {
  if (index < 0 || index >= L.length) return;
  const from = current;
  if (panelOpen()) closePanel();
  if (index === from) return;
  if (index >= MAIN && from < MAIN) returnTo = from;
  jumpFrom = from;
  revisit(index);
}

function jumpBack() {
  if (jumpFrom == null || jumpFrom < 0 || jumpFrom >= L.length) return false;
  const target = jumpFrom;
  jumpFrom = null;
  if (panelOpen()) closePanel();
  if (target >= MAIN && current < MAIN) returnTo = current;
  if (current >= MAIN && target < MAIN) returnTo = target;
  if (current !== target) revisit(target);
  return true;
}

function openJump() {
  if (isPanel('jump')) { closePanel(); return; }
  jumpQuery = '';
  openPanel('jump', jumpHtml());
  renderJump();
  const at = jumpItems.indexOf(current);
  if (at >= 0) { jumpActive = at; paintJump(); }
}

bindKey('g', inputWord('jump'), openJump);
Object.assign(KIT, {openJump, jumpBack, jumpBackLabel});

addEventListener('click', event => {
  if (!isPanel('jump')) return;
  const target = event.target;
  if (!target || !target.closest) return;
  if (target.closest('[data-jump-back]')) { event.preventDefault(); jumpBack(); return; }
  const row = target.closest('.jump-row');
  if (row) { event.preventDefault(); jumpGo(+row.dataset.i); }
});

addEventListener('keydown', event => {
  if (event.defaultPrevented || !isPanel('jump')) return;
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const k = event.key;
  if (k === 'Tab' || k === 'Escape') return;
  const target = event.target;
  if (target && target.closest && target.closest('button,a,[role="button"]')
    && (k === 'Enter' || k === ' ')) return;
  event.preventDefault();
  event.stopPropagation();
  if (k === 'Enter') { if (jumpItems.length) jumpGo(jumpItems[jumpActive]); return; }
  if (k === 'Home') { if (jumpItems.length) { jumpActive = 0; paintJump(); } return; }
  if (k === 'End') {
    if (jumpItems.length) { jumpActive = jumpItems.length - 1; paintJump(); }
    return;
  }
  if (k === 'ArrowDown' || k === 'PageDown' || (!RTL && k === 'ArrowRight') || (RTL && k === 'ArrowLeft')) {
    moveJump(1); return;
  }
  if (k === 'ArrowUp' || k === 'PageUp' || (!RTL && k === 'ArrowLeft') || (RTL && k === 'ArrowRight')) {
    moveJump(-1); return;
  }
  if (k === 'Backspace') { setJumpQuery(jumpQuery.slice(0, -1)); return; }
  if (k.toLowerCase() === 'g' && jumpQuery === '') {
    if (jumpFrom != null) jumpBack(); else closePanel();
    return;
  }
  if (k.length === 1) setJumpQuery(jumpQuery + k);
});
