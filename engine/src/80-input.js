/* Keys, mouse, touch and the stage scale that fits the window.
   Every key lives in bindKey (with a short help text from words) so the help card can read it. */
const inputWord = name => W[name] != null ? String(W[name]) : '';
const inputNothing = () => {};

const inputEditable = target => {
  if (!target || !target.closest) return null;
  const el = target.closest('input,textarea,select,[contenteditable]');
  return el && !el.matches('[contenteditable="false"]') ? el : null;
};
const inputControl = target => target && target.closest
  && target.closest('button,a[href],[role="button"],summary,[role="slider"],[role="option"]');
const inputLive = 'button,a,input,textarea,select,label,summary,[contenteditable],[data-live],.sl,.tal,' +
  '#tl,#panel';

function key(event) {
  if (event.defaultPrevented) return;
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const target = event.target;
  if (inputEditable(target)) {
    if (event.key === 'Escape') {
      inputEditable(target).blur();
      event.preventDefault();
      event.stopImmediatePropagation();
    }
    return;
  }
  if (panelOpen()) return;
  /* a slider or a vote may use the key first, also when it is held down */
  const part = current >= 0 && !curtainUp() ? parts[current] : null;
  if (part && part.key && safely(current, 'key', () => part.key(event))) {
    event.preventDefault();
    return;
  }
  if (event.repeat) return;
  if (event.key === ' ' || event.key === 'Enter') {
    if (inputControl(target)) return;
  }
  if (curtainUp()) {
    const name = keyName(event);
    if (name !== 'b' && name !== '.' && name !== 'f') {
      const bound = keyFor(event);
      if (bound && bound.action !== inputNothing) { event.preventDefault(); revealCurtain(); return; }
      if (name === 'escape' || name === 'f5' || name === 'n') return;
      return;
    }
  }
  if (current < 0) return;
  const bound = keyFor(event);
  if (!bound) return;
  event.preventDefault();
  bound.action(event);
}
addEventListener('keydown', key);

function inputNext() { next(); }
function inputPrev() { prev(); }
function inputFirst() { show(0); }
function inputLast() {
  const i = lastMainSlide();
  if (i >= 0) show(i, {full: true});
}
function inputReplay() { show(current); }
function inputNudge(d) {
  const part = parts[current];
  if (part && part.nudge) part.nudge(d);
}
function inputFull() {
  document.fullscreenElement
    ? document.exitFullscreen()
    : document.documentElement.requestFullscreen?.().catch(() => {});
}
function inputBackup() {
  backupSlides();
}

const inputNextArrow = RTL ? 'ArrowLeft' : 'ArrowRight';
const inputBackArrow = RTL ? 'ArrowRight' : 'ArrowLeft';
bindKey([inputNextArrow, 'ArrowDown', 'PageDown', ' ', 'Enter'],
  inputWord('keyNext'), inputNext);
bindKey([inputBackArrow, 'ArrowUp', 'PageUp', 'Backspace'],
  inputWord('keyBack'), inputPrev);
bindKey('Home', inputWord('keyFirst'), inputFirst);
bindKey('End', inputWord('keyLast'), inputLast);
bindKey('r', inputWord('keyReplay'), inputReplay);
bindKey('f', inputWord('keyFull'), inputFull);
if (parts.some(part => part && part.nudge)) {
  bindKey(['+', '='], inputWord('keyMore'), () => inputNudge(1));
  bindKey('-', inputWord('keyLess'), () => inputNudge(-1));
}
if (L.length > MAIN) bindKey('x', inputWord('keyBackup'), inputBackup);
if (!KIT.shared && !boundKeys.has('p')) {
  bindKey('p', inputWord('keyPresenter'), presenter);
}
if (!KIT.shared) bindKey('n', '', inputNothing);
bindKey('F5', '', inputNothing);
bindKey('Escape', '', inputNothing);

/* Clicks: edge back is measured on the slide; the timeline opens a section;
   live parts, links, fields and buttons keep their own clicks; drags are not clicks. */
let inputDown = null;
stage.addEventListener('pointerdown', event => {
  inputDown = {x: event.clientX, y: event.clientY, moved: false};
});
addEventListener('pointermove', event => {
  if (inputDown && Math.hypot(event.clientX - inputDown.x, event.clientY - inputDown.y) > 8) {
    inputDown.moved = true;
  }
});
stage.addEventListener('click', event => {
  const press = inputDown;
  const moved = press && press.moved;
  inputDown = null;
  if (curtainUp()) { revealCurtain(); return; }
  const target = event.target;
  if (!target || !target.closest) return;
  if (target.closest('#panel')) return;
  if (panelOpen()) return;
  const button = target.closest('button');
  if (button && event.detail > 0) button.blur();
  if (target.closest('#tl')) {
    const item = target.closest('#tl ol li');
    if (item) {
      const k = [...item.parentElement.children].indexOf(item);
      const i = L.findIndex((slide, index) => index < MAIN && slide.k === k);
      if (i >= 0) show(i);
    }
    return;
  }
  if (moved) return;
  if (window.getSelection && String(window.getSelection()).trim()) return;
  if (target.closest(inputLive)) return;
  const rect = stage.getBoundingClientRect();
  const x = rect.width ? (event.clientX - rect.left) / rect.width : .5;
  (RTL ? x > .85 : x < .15) ? prev() : next();
});

let inputTouchX = null;
addEventListener('touchstart', event => {
  if (panelOpen() || curtainUp() || event.touches.length !== 1) { inputTouchX = null; return; }
  const target = event.target;
  inputTouchX = target && target.closest && target.closest(inputLive)
    ? null : event.touches[0].clientX;
}, {passive: true});
addEventListener('touchmove', event => {
  if (event.touches.length > 1) inputTouchX = null;
}, {passive: true});
addEventListener('touchend', event => {
  if (inputTouchX == null) return;
  if (event.changedTouches.length !== 1) { inputTouchX = null; return; }
  const d = event.changedTouches[0].clientX - inputTouchX;
  inputTouchX = null;
  if (Math.abs(d) > 50) ((d < 0) !== RTL) ? next() : prev();
});

const scale = () => {
  const k = Math.min(innerWidth / 1920, innerHeight / 1080);
  stage.style.transform =
    `translate(${(innerWidth - 1920 * k) / 2}px,${(innerHeight - 1080 * k) / 2}px) scale(${k})`;
};
addEventListener('resize', scale);
scale();

/* Portrait phone or tablet: a dismissible hint to turn it sideways. */
const turnHint = document.createElement('aside');
turnHint.id = 'turn-hint';
turnHint.setAttribute('role', 'note');
turnHint.innerHTML =
  `<span>${esc(inputWord('keyTurn'))}</span>` +
  `<button type="button">${esc(inputWord('keyDismiss'))}</button>`;
$('button', turnHint).addEventListener('click', () => turnHint.remove());
document.body.append(turnHint);
