/* Vote slide HTML and live part: typed counts, digit keys, largest-remainder
   percentages, ties, examples and result labels. Adds T.vote and PART.vote. */
const voteNum = (value, options = {}) => formatNumber(value, options);
const votePercentSign = (() => {
  try {
    const opt = {style: 'percent', maximumFractionDigits: 0};
    const part = new Intl.NumberFormat(localeTag(), opt).formatToParts(.5)
      .find(item => item.type === 'percentSign');
    return part ? part.value : '%';
  } catch (_) {
    return '%';
  }
})();
const votePercent = n => voteNum(n, {decimals: 0}) + votePercentSign;

const voteParse = value => {
  const parsed = readNumber(value);
  return Number.isFinite(+parsed) ? +parsed : 0;
};

const voteShares = (counts, total) => {
  const exact = counts.map(n => n / total * 100);
  const out = exact.map(Math.floor);
  let left = Math.max(0, 100 - out.reduce((sum, n) => sum + n, 0));
  const order = exact.map((n, k) => [n - Math.floor(n), k])
    .sort((a, b) => b[0] - a[0] || a[1] - b[1]);
  for (let k = 0; left > 0; k++, left--) out[order[k % order.length][1]]++;
  return out;
};

const voteSummary = (slide, hands) => {
  const totalOptions = slide.options.length;
  const real = hands.some(n => n > 0);
  const example = !real && Array.isArray(slide.example) &&
    slide.example.length === totalOptions &&
    slide.example.some(n => Number(n) > 0);
  const counts = real ? hands
    : example ? slide.example.map(n => Math.max(0, Math.round(Number(n) || 0))) : null;
  const total = counts ? counts.reduce((sum, n) => sum + n, 0) : 0;
  const shares = total > 0 && counts ? voteShares(counts, total) : null;
  const top = counts ? Math.max(...counts) : 0;
  const tie = !!counts && total > 0 && counts.filter(n => n === top).length > 1;
  return {real, example, counts, total, shares, top, tie};
};

T.vote = slide => {
  const totalOptions = slide.options.length;
  const zero = voteNum(0, {decimals: 0});
  return head(slide) +
    `<div class="b vts n${totalOptions}">` +
    slide.options.map((option, k) => {
      const title = option.head || option;
      const name = esc(plain(title));
      const count = `<span data-live>${tx(W.hands)}: ` +
        `<b class="num cnt" contenteditable="true" role="textbox" ` +
        `inputmode="numeric" spellcheck="false" data-i="${k}" data-live ` +
        `aria-label="${name}, ${esc(W.hands)}">${zero}</b></span>`;
      return `<div ${fx(1, 'vo v' + k + (option.art ? '' : ' na'), k * .12)}>` +
        `<h3>${tx(title)}</h3>` +
        `<span class="vwin">${tx(W.voteMost)}</span>` +
        (option.art ? '<div class="va"></div>' : '') +
        `<div class="bar"><i></i><b class="num pct"></b></div>` +
        `<div class="tal" data-live><button type="button" data-i="${k}" data-d="-1" ` +
        `aria-label="${name}, ${esc(W.voteFewer)}">&#8722;</button>` + count +
        `<button type="button" data-i="${k}" data-d="1" ` +
        `aria-label="${name}, ${esc(W.voteMore)}">+</button>` +
        `</div></div>`;
    }).join('') +
    `</div>` +
    `<p class="verdict" hidden><span class="vnote"><span class="ex-label"></span>` +
    `<span class="tie-label"></span><span class="novotes-label"></span></span>` +
    `<span class="vt">${tx(slide.verdict || '')}</span></p>`;
};

PART.vote = (slide, el) => {
  const i = +el.dataset.i;
  const totalOptions = slide.options.length;
  const hands = Array(totalOptions).fill(0);
  const boxes = $$('.vo', el);
  const fields = boxes.map(box => $('.tal .cnt', box));
  const labels = boxes.map(box => $('.bar b.pct', box));
  const verdict = $('.verdict', el);
  const exWord = $('.vnote .ex-label', el);
  const tieWord = $('.vnote .tie-label', el);
  const noWord = $('.vnote .novotes-label', el);
  let shown = false, fullShown = false;

  const fmtCount = n => voteNum(n, {decimals: 0});
  const sync = (k, force) => {
    const field = fields[k];
    if (field && (force || document.activeElement !== field)) field.textContent = fmtCount(hands[k]);
  };
  const syncAll = force => hands.forEach((_, k) => sync(k, force));

  const filledLabels = () => {
    const copy = el.cloneNode(true);
    copy.removeAttribute('id');
    copy.classList.remove('on');
    copy.classList.add('still');
    copy.setAttribute('aria-hidden', 'true');
    copy.style.visibility = 'hidden';
    copy.style.pointerEvents = 'none';
    stage.append(copy);
    const out = $$('.vo', copy).map(box => {
      const label = $('.bar b.pct', box), fill = $('.bar i', box);
      if (!label || !fill || !label.textContent) return false;
      const a = fill.getBoundingClientRect(), b = label.getBoundingClientRect();
      const w = Math.min(a.right, b.right) - Math.max(a.left, b.left);
      const h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      return w > 1 && h > 1;
    });
    copy.remove();
    return out;
  };

  const result = announce => {
    const {example, counts, total, shares, top: max, tie} = voteSummary(slide, hands);
    const exText = W.example;
    el.classList.toggle('ex', example);
    el.classList.toggle('tie', tie);
    el.classList.toggle('novotes', !counts);
    if (example) el.dataset.ex = exText;
    else delete el.dataset.ex;
    exWord.textContent = example ? exText : '';
    tieWord.textContent = tie ? W.tie : '';
    noWord.textContent = counts ? '' : W.novotes;
    boxes.forEach((box, k) => {
      const n = counts ? counts[k] : 0;
      box.style.setProperty('--v', total > 0 ? n / total : 0);
      box.classList.toggle('win', !tie && total > 0 && max > 0 && n === max);
      const label = labels[k];
      if (!label) return;
      label.textContent = shares ? votePercent(shares[k]) : '';
      label.classList.remove('on-fill');
    });
    if (shares) {
      const fits = filledLabels();
      boxes.forEach((box, k) => {
        if (fits[k] && labels[k]) labels[k].classList.add('on-fill');
      });
    }
    if (verdict) verdict.hidden = false;
    if (announce) emit('change');
  };

  const clearResult = () => {
    el.classList.remove('rev', 'ex', 'tie', 'novotes');
    delete el.dataset.ex;
    if (exWord) exWord.textContent = '';
    if (tieWord) tieWord.textContent = '';
    if (noWord) noWord.textContent = '';
    boxes.forEach((box, k) => {
      box.classList.remove('win');
      box.style.setProperty('--v', 0);
      const label = labels[k];
      if (label) {
        label.textContent = '';
        label.classList.remove('on-fill');
      }
    });
    if (verdict) verdict.hidden = true;
  };

  const setCount = (k, value) => {
    if (k < 0 || k >= totalOptions) return;
    hands[k] = clamp(Math.round(Number(value) || 0), 0, 999);
    sync(k);
    if (shown) result(true);
  };

  const commitField = (k, field) => {
    hands[k] = clamp(Math.round(voteParse(field.textContent)), 0, 999);
    field.textContent = fmtCount(hands[k]);
    return hands[k];
  };

  const showResult = () => {
    if (shown) return false;
    shown = true;
    el.classList.add('rev');
    result(false);
    return true;
  };

  const unshow = () => {
    if (!shown) return;
    shown = false;
    fullShown = false;
    clearResult();
    emit('change');
  };

  const onKey = event => {
    const target = event.target;
    if (target && target.closest &&
        target.closest('input,textarea,select,[contenteditable]')) return false;
    const typed = keyChar(event.key);
    const digit = event.code ? /^(?:Digit|Numpad)([1-4])$/.exec(event.code) : null;
    const pick = digit ? +digit[1] : (/^[1-4]$/.test(typed) ? +typed : 0);
    if (pick) {
      if (shown || pick > totalOptions) return false;
      setCount(pick - 1, hands[pick - 1] + (event.shiftKey ? -1 : 1));
      return true;
    }
    const back = event.key === 'PageUp' || event.key === 'Backspace' ||
      event.key === 'ArrowUp' || (RTL ? event.key === 'ArrowRight' : event.key === 'ArrowLeft');
    if (back && shown && !fullShown) {
      unshow();
      return true;
    }
    return false;
  };

  /* Added before the global key handler so held digits repeat for counting. */
  addEventListener('keydown', event => safely(i, 'vote key', () => {
    if (!el.classList.contains('on') || panelOpen() || curtainUp()) return;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (onKey(event)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }));

  const selectAll = node => {
    const range = document.createRange(), sel = getSelection();
    range.selectNodeContents(node);
    sel.removeAllRanges();
    sel.addRange(range);
  };

  const caretEnd = node => {
    const range = document.createRange(), sel = getSelection();
    range.selectNodeContents(node);
    range.collapse(false);
    sel.removeAllRanges();
    sel.addRange(range);
  };

  boxes.forEach((box, k) => {
    const field = fields[k];
    if (field) {
      field.addEventListener('focus', () => safely(i, 'vote count focus', () => selectAll(field)));
      field.addEventListener('click', event => {
        event.preventDefault();
        event.stopPropagation();
        safely(i, 'vote count click', () => {
          field.focus();
          selectAll(field);
        });
      });
      field.addEventListener('input', () => safely(i, 'vote count type', () => {
        const raw = field.textContent || '';
        const clean = raw.replace(/[^0-9٠-٩۰-۹]/g, '');
        if (clean !== raw) {
          field.textContent = clean;
          caretEnd(field);
        }
        hands[k] = clamp(Math.round(voteParse(clean)), 0, 999);
        if (shown) result(true);
      }));
      field.addEventListener('blur', () => safely(i, 'vote count blur', () => {
        commitField(k, field);
        if (getSelection) getSelection().removeAllRanges();
        if (shown) result(true);
      }));
      field.addEventListener('keydown', event => safely(i, 'vote count key', () => {
        event.stopPropagation();
        if (event.ctrlKey || event.metaKey || event.altKey) return;
        if (event.key === 'Enter' || event.key === ' ' || event.key === 'Escape') {
          event.preventDefault();
          commitField(k, field);
          field.blur();
          focusSlideHeading(el);
          if (event.key === ' ' && !shown) next();
          return;
        }
        if (event.key === 'Tab') return;
        if (event.key.length === 1 && !/[0-9٠-٩۰-۹]/.test(event.key)) event.preventDefault();
      }));
    }
    $$('.tal button', box).forEach(button => button.addEventListener('click', () =>
      safely(i, 'vote count button', () => {
        const at = +button.dataset.i;
        setCount(at, hands[at] + (+button.dataset.d));
      })));
  });

  return {
    gate: true,
    draw() {
      safely(i, 'vote drawings', () => {
        boxes.forEach((box, k) => {
          const area = $('.va', box);
          if (!area || !area.clientWidth) return;
          area.innerHTML = '';
          area.innerHTML = art(slide.options[k], area.clientWidth, area.clientHeight);
          if (typeof hideArt === 'function') hideArt(area);
        });
      });
    },
    reset() {
      safely(i, 'vote reset', () => {
        hands.fill(0);
        syncAll(true);
        shown = false;
        fullShown = false;
        clearResult();
      });
    },
    next() { return safely(i, 'vote result', showResult); },
    revisit() { fullShown = false; },
    full() {
      safely(i, 'vote full', () => {
        hands.fill(0);
        syncAll(true);
        shown = false;
        clearResult();
        if (showResult()) fullShown = true;
      });
    },
    key(event) { return safely(i, 'vote key', () => onKey(event)); }
  };
};
