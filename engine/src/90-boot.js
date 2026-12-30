/* Public KIT object, the first show, hash links and a start that never waits for ever. */
let booted = false;
let fontsLate = false;
let fontTimer = null;
const FONT_WAIT = 3000;


Object.assign(KIT, {
  L, els, parts, D, F, show, next, prev, finish, MAIN,
  state: showState,
  tx, plain, fmt, fx, icon
});


const earlyKey = event => {
  if (booted) return;
  event.preventDefault();
  event.stopImmediatePropagation();
};
addEventListener('keydown', earlyKey, true);

if (SRC && typeof SRC.custom_js === 'string' && SRC.custom_js.trim()) {
  safely(-1, 'custom.js', () => new Function(SRC.custom_js));
}

function start() {
  if (booted) return;
  booted = true;
  if (fontTimer != null) {
    clearTimeout(fontTimer);
    fontTimer = null;
  }
  removeEventListener('keydown', earlyKey, true);
  try {
    safely(-1, 'layout', () => layout());
    if (L.length) safely(-1, 'show', () => show(0));
  } catch (error) {
    recordProblem(-1, 'start', error);
  }
  document.documentElement.dataset.ready = '1';
  try { emit('ready'); } catch (error) { recordProblem(-1, 'ready', error); }
}

const onFonts = () => {
  if (!booted) { start(); return; }
  if (fontsLate) {
    fontsLate = false;
    safely(-1, 'layout', () => layout());
  }
};
const onFontsError = error => {
  recordProblem(-1, 'fonts', error);
  if (!booted) start();
};

let fonts = null;
let fontsReady = null;
try {
  fonts = document.fonts;
  fontsReady = fonts && fonts.ready;
} catch (error) {
  onFontsError(error);
}
if (fontsReady && typeof fontsReady.then === 'function') {
  fontTimer = setTimeout(() => {
    fontTimer = null;
    fontsLate = true;
    start();
  }, FONT_WAIT);
  try {
    fontsReady.then(onFonts, onFontsError);
  } catch (error) {
    onFontsError(error);
  }
} else {
  start();
}

