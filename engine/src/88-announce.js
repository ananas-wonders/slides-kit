/* Screen reader announcements, focus, hidden steps, reduced motion and print.
   Keeps only the current slide in the tree and tab order, silences .fx steps
   until they appear, finishes slides at once for reduced motion, and prepares
   every slide for printing with answers shown. */

const live = document.createElement('div');
live.className = 'sr';
live.setAttribute('role', 'status');
live.setAttribute('aria-live', 'polite');
live.setAttribute('aria-atomic', 'true');
document.body.append(live);

const reduceMotion = () => matchMedia('(prefers-reduced-motion: reduce)').matches;
const headingOf = el => $('h1, h2, h3, [data-fit], .say', el);

/* Label each slide by its heading, or its main text, and make that heading a focus stop. */
els.forEach(el => {
  const heading = headingOf(el);
  if (!heading || !heading.textContent.trim()) return;
  if (!heading.id) heading.id = `${el.id}-h`;
  const native = /^H[1-6]$/.test(heading.tagName);
  const top = el.classList.contains('t-cover') || el.classList.contains('t-thanks');
  if (!native) heading.setAttribute('role', 'heading');
  if (!native || !top) heading.setAttribute('aria-level', top ? '1' : '2');
  heading.setAttribute('tabindex', '-1');
  heading.setAttribute('data-slide-heading', '');
  el.setAttribute('aria-labelledby', heading.id);
  el.removeAttribute('aria-label');
});

let activeSlide = -2, focusPending = false, sayTimer = 0, wasRev = false;

/* A shared reading page shows every slide at once and releases them itself. */
const quiet = () => KIT.shared && !document.body.classList.contains('showing');

const keepOnly = i => els.forEach((el, k) => {
  const on = k === i;
  el.toggleAttribute('inert', !on);
  if (on) el.removeAttribute('aria-hidden');
  else el.setAttribute('aria-hidden', 'true');
});

function labelOf(i) {
  const slide = L[i];
  let number = slideNumber(i), total = slideTotal();
  if (number == null || !total) { number = slide.n; total = count; }
  const where = number
    ? wordFill(W.announceSlide, {n: localDigits(number), total: localDigits(total)})
    : slide.auto || slide.type === 'section' ? W.announceSection : W.announceBackup;
  const title = plain(slide.title || slide.question || slide.text || D.title || '');
  const sep = W.practiceListSep != null ? W.practiceListSep : ', ';
  return `${where}${sep}${title}`;
}

function announce(text) {
  clearTimeout(sayTimer);
  if (live.textContent !== text) {
    live.textContent = text;
    return;
  }
  live.textContent = '';
  sayTimer = setTimeout(() => { live.textContent = text; }, 30);
}

function focusHeading() {
  if (!focusPending || current < 0) return;
  const slide = els[current], heading = headingOf(slide);
  if (heading) {
    if (getComputedStyle(heading).visibility !== 'visible') return;
  } else if (!slide.hasAttribute('tabindex')) {
    slide.setAttribute('tabindex', '-1');
  }
  const target = heading || slide;
  target.focus({preventScroll: true});
  if (document.activeElement === target) focusPending = false;
}

function finishNow() {
  finish();
  const part = parts[current];
  if (part.ready && part.leave) part.leave();
}

function revealText(i) {
  const slide = L[i];
  if (slide.type === 'quiz') {
    const option = slide.options && slide.options[slide.answer];
    const raw = typeof option === 'string' ? option : option && (option.head || option.text);
    const answer = `${W.answer}: ${plain(raw || '')}`;
    const why = plain(slide.why || '');
    return why ? `${answer}. ${why}` : answer;
  }
  if (slide.type === 'vote') return plain(slide.verdict || '');
  return '';
}

if (!quiet()) keepOnly(current);

on('change', () => {
  if (current < 0 || quiet()) return;
  keepOnly(current);
  const revNow = els[current].classList.contains('rev');
  if (activeSlide !== current) {
    activeSlide = current;
    document.title = labelOf(current);
    focusPending = true;
    wasRev = revNow;
  } else if (revNow && !wasRev) {
    wasRev = true;
    const text = revealText(current);
    if (text) announce(text);
  } else if (!revNow) {
    wasRev = false;
  }
  focusHeading();
});

on('show', () => {
  if (current < 0 || quiet()) return;
  if (reduceMotion() && playing) finishNow();
  keepOnly(current);
  if (activeSlide !== current) {
    activeSlide = current;
    document.title = labelOf(current);
  }
  focusPending = true;
  wasRev = els[current].classList.contains('rev');
  announce(labelOf(current));
  focusHeading();
});

matchMedia('(prefers-reduced-motion: reduce)').addEventListener('change', event => {
  if (event.matches && playing && current >= 0 && !quiet()) finishNow();
});

/* Print: reveal answers and fill vote results for every slide, then put it all back. */
let printSnap = null;

function printCount(text) {
  return voteParse(text);
  return parseInt(String(text).replace(/\D/g, ''), 10) || 0;
}

function answerSnapshot(el) {
  return {
    hidden: $$('[hidden]', el),
    rev: el.classList.contains('rev'),
    ex: el.classList.contains('ex'),
    tie: el.classList.contains('tie'),
    novotes: el.classList.contains('novotes'),
    exData: el.getAttribute('data-ex'),
    notes: $$('.vnote span', el).map(node => node.textContent),
    rows: $$('.vo', el).map(vo => ({
      vo,
      style: vo.getAttribute('style'),
      bar: $('.bar b', vo).textContent,
      win: vo.classList.contains('win'),
      onFill: !!$('.bar b.on-fill', vo)
    }))
  };
}

function showAnswers(el, snap) {
  snap.hidden.forEach(node => node.removeAttribute('hidden'));
  if (!snap.rev) el.classList.add('rev');
}

function prepareVote(el, slide, snap) {
  showAnswers(el, snap);
  const hands = $$('.tal .cnt, .tal span b', el).map(node => printCount(node.textContent));
  const {example, counts, total, shares, top, tie} = voteSummary(slide, hands);
  el.classList.toggle('ex', example);
  el.classList.toggle('tie', tie);
  el.classList.toggle('novotes', !counts);
  if (example) el.dataset.ex = W.example;
  else el.removeAttribute('data-ex');
  const labels = {ex: '.ex-label', tie: '.tie-label', novotes: '.novotes-label'};
  const words = {ex: example ? W.example : '', tie: tie ? W.tie : '',
    novotes: counts ? '' : W.novotes};
  Object.keys(labels).forEach(name => {
    const node = $(labels[name], el);
    if (node) node.textContent = words[name];
  });
  const pct = n => votePercent(n);
  $$('.vo', el).forEach((vo, k) => {
    const n = counts ? counts[k] : 0;
    vo.style.setProperty('--v', total > 0 ? n / total : 0);
    vo.classList.toggle('win', !tie && total > 0 && top > 0 && n === top);
    const label = $('.bar b', vo);
    if (label) label.textContent = shares ? pct(shares[k]) : '';
  });
  markOnFill(el);
}

function markOnFill(el) {
  const still = el.classList.contains('still');
  el.classList.add('still');
  $$('.vo', el).forEach(vo => {
    const label = $('.bar b', vo), fill = $('.bar i', vo);
    if (!label) return;
    label.classList.remove('on-fill');
    if (!fill || !label.textContent) return;
    const a = fill.getBoundingClientRect(), b = label.getBoundingClientRect();
    const overlaps = Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1
      && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
    if (overlaps) label.classList.add('on-fill');
  });
  if (!still) el.classList.remove('still');
}

function restoreAnswers(el, snap) {
  snap.hidden.forEach(node => node.setAttribute('hidden', ''));
  el.classList.toggle('rev', snap.rev);
  el.classList.toggle('ex', snap.ex);
  el.classList.toggle('tie', snap.tie);
  el.classList.toggle('novotes', snap.novotes);
  if (snap.exData == null) el.removeAttribute('data-ex');
  else el.setAttribute('data-ex', snap.exData);
  $$('.vnote span', el).forEach((node, k) => {
    if (snap.notes[k] != null) node.textContent = snap.notes[k];
  });
  snap.rows.forEach(row => {
    row.vo.classList.toggle('win', row.win);
    const label = $('.bar b', row.vo);
    if (label) {
      label.textContent = row.bar;
      label.classList.toggle('on-fill', row.onFill);
    }
    if (row.style == null) row.vo.removeAttribute('style');
    else row.vo.setAttribute('style', row.style);
  });
}

function preparePrint() {
  if (printSnap) return;
  printSnap = [];
  document.documentElement.classList.add('printing');
  els.forEach((el, i) => {
    const slide = L[i];
    if (slide.type === 'quiz') {
      const snap = answerSnapshot(el);
      showAnswers(el, snap);
      printSnap.push({kind: 'quiz', el, snap});
    } else if (slide.type === 'vote') {
      const snap = answerSnapshot(el);
      prepareVote(el, slide, snap);
      printSnap.push({kind: 'vote', el, snap});
    }
  });
}

function restorePrint() {
  if (!printSnap) return;
  document.documentElement.classList.remove('printing');
  printSnap.forEach(item => restoreAnswers(item.el, item.snap));
  printSnap = null;
  dispatchEvent(new Event('resize'));
}

addEventListener('beforeprint', preparePrint);
addEventListener('afterprint', restorePrint);
