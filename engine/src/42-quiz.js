/* Quiz slide HTML and live part: letters, clickable clock, answer marks and the explanation.
   Adds T.quiz and PART.quiz. */
const quizLetters = () => {
  const custom = W.letters;
  return Array.isArray(custom) ? custom : String(custom);
};

const quizNum = (value, options = {}) => formatNumber(value, options);

T.quiz = slide => {
  const letters = quizLetters();
  const seconds = slide.seconds ?? 20;
  const secText = quizNum(seconds, {decimals: 0});
  const clock = seconds === 0 ? '' :
    `<button type="button" class="cd" ` +
    `aria-label="${esc(wordFill(W.quizPauseTime, {n: secText}))}" ` +
    `aria-pressed="false"><b class="num">${secText}</b>` +
    `<span class="u">${esc(W.sec)}</span>` +
    `<span class="ps" hidden>${esc(W.quizPaused)}</span><i></i></button>`;
  return `<header class="h"><p class="kick">${tx(W.question)}</p>` +
    `<h2 ${fx(0)} data-fit>${tx(slide.question)}</h2></header>` + clock +
    `<ol class="b opts">` +
    slide.options.map((option, i) => {
      const ok = i === slide.answer;
      const mark = ok
        ? `<span class="mark" hidden><span class="sg" aria-hidden="true"><span class="ch">✓</span></span>` +
          `<span class="wd">${tx(W.answer)}</span></span>`
        : `<span class="mark" aria-hidden="true" hidden>` +
          `<span class="sg"><span class="ch">✕</span></span></span>`;
      return `<li ${fx(1, ok ? 'ok' : 'no', i * .12)}>` +
        `<span class="k">${esc(letters[i] ?? '')}</span><span class="t">${tx(option)}</span>` +
        mark + `</li>`;
    }).join('') +
    `</ol><p class="ans" hidden>${run1(slide.why)}</p>`;
};

PART.quiz = (slide, el) => {
  const i = +el.dataset.i;
  const cd = $('.cd', el);
  const counter = cd ? $('b', cd) : null;
  const pauseWord = cd ? $('.ps', cd) : null;
  const ans = $('.ans', el);
  const marks = $$('.opts .mark', el);
  const seconds = slide.seconds ?? 20;
  let shown = false, paused = false, id = null, endAt = 0;
  let msLeft = seconds * 1000, secShown = seconds;

  const clockLabel = () => {
    if (!cd) return;
    const n = quizNum(Math.max(0, Math.ceil(msLeft / 1000)), {decimals: 0});
    let text;
    if (shown) text = W.quizStopped;
    else if (paused) text = wordFill(W.quizResumeTime, {n});
    else if (msLeft <= 0) text = W.quizTimeUp;
    else text = wordFill(W.quizPauseTime, {n});
    cd.setAttribute('aria-label', text);
    if (pauseWord) pauseWord.hidden = !paused || shown;
  };
  const showNumber = n => {
    secShown = n;
    if (counter) counter.textContent = quizNum(n, {decimals: 0});
    clockLabel();
  };
  const stop = () => {
    if (id) clearInterval(id);
    id = null;
  };
  const clear = () => {
    stop();
    endAt = 0;
    paused = false;
    if (cd) {
      cd.classList.remove('run', 'paused');
      cd.setAttribute('aria-pressed', 'false');
    }
    clockLabel();
  };
  const paint = () => {
    const n = Math.max(0, Math.ceil(msLeft / 1000));
    if (n !== secShown) showNumber(n);
  };
  const endClock = () => {
    stop();
    endAt = 0;
    paused = false;
    if (cd) {
      cd.classList.remove('paused');
      cd.setAttribute('aria-pressed', 'false');
    }
    clockLabel();
  };
  const tick = () => {
    if (!endAt) return;
    msLeft = Math.max(0, endAt - Date.now());
    paint();
    if (msLeft <= 0) {
      endClock();
      emit('change');
    }
  };
  const start = () => {
    if (!cd || shown || seconds === 0 || msLeft <= 0) return;
    stop();
    endAt = Date.now() + msLeft;
    paused = false;
    cd.classList.remove('paused');
    cd.setAttribute('aria-pressed', 'false');
    clockLabel();
    if (!cd.classList.contains('run')) {
      void cd.offsetWidth;
      cd.classList.add('run');
    }
    id = setInterval(tick, 200);
  };
  const pause = () => {
    if (!cd || !id) return;
    stop();
    msLeft = Math.max(0, endAt - Date.now());
    endAt = 0;
    paint();
    if (msLeft <= 0) {
      endClock();
      emit('change');
      return;
    }
    paused = true;
    cd.classList.add('paused');
    cd.setAttribute('aria-pressed', 'true');
    clockLabel();
    emit('change');
  };
  const toggleClock = () => {
    if (!cd || shown || seconds === 0 || msLeft <= 0) return;
    if (paused) start();
    else if (id) pause();
  };
  if (cd) {
    cd.setAttribute('aria-pressed', 'false');
    cd.addEventListener('click', () => safely(i, 'quiz clock click', () => {
      toggleClock();
    }));
  }
  const reveal = () => {
    if (shown) return false;
    shown = true;
    clear();
    turnOver($('.opts .ok', el), () => {
      el.classList.add('rev');
      if (ans) ans.hidden = false;
      marks.forEach(mark => { mark.hidden = false; });
    }, ans);
    return true;
  };
  return {
    gate: true,
    reset() {
      safely(i, 'quiz reset', () => {
        clear();
        shown = false;
        msLeft = seconds * 1000;
        secShown = seconds;
        el.classList.remove('rev');
        if (ans) ans.hidden = true;
        marks.forEach(mark => { mark.hidden = true; });
        if (cd) {
          cd.style.setProperty('--sec', seconds + 's');
          cd.setAttribute('aria-pressed', 'false');
          showNumber(seconds);
        }
      });
    },
    ready() {
      safely(i, 'quiz clock start', () => {
        if (shown || seconds === 0 || !cd || paused) return;
        start();
      });
    },
    next() { return safely(i, 'quiz answer', reveal); },
    full() {
      safely(i, 'quiz full', () => {
        clear();
        shown = false;
        msLeft = seconds * 1000;
        secShown = seconds;
        if (ans) ans.hidden = true;
        marks.forEach(mark => { mark.hidden = true; });
        if (cd) {
          cd.style.setProperty('--sec', seconds + 's');
          showNumber(seconds);
        }
        reveal();
      });
    },
    leave() {
      safely(i, 'quiz leave', () => {
        if (endAt) msLeft = Math.max(0, endAt - Date.now());
        stop();
        endAt = 0;
        paint();
        if (cd) {
          cd.classList.remove('run');
          cd.classList.toggle('paused', paused);
          cd.setAttribute('aria-pressed', paused ? 'true' : 'false');
        }
        clockLabel();
      });
    }
  };
};
