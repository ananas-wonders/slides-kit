/* Black screen (B or .): fades to black and back without touching the slide,
   so its clock, video and timers keep running. Any move key first brings the picture back. */
let curtainState = false, curtainEl = null;

function curtainUp() { return curtainState; }

function curtainMake() {
  if (curtainEl) return curtainEl;
  curtainEl = document.createElement('div');
  curtainEl.id = 'curtain';
  curtainEl.setAttribute('aria-hidden', 'true');
  curtainEl.addEventListener('click', () => { if (curtainState) revealCurtain(); });
  document.body.append(curtainEl);
  return curtainEl;
}

function showCurtain() {
  curtainMake();
  curtainState = true;
  curtainEl.classList.add('on');
}

function revealCurtain() {
  curtainState = false;
  if (curtainEl) curtainEl.classList.remove('on');
}

function toggleCurtain() {
  curtainState ? revealCurtain() : showCurtain();
}

bindKey(['b', '.'], inputWord('keyBlack'), toggleCurtain);
/* P under the black screen opens or focuses the presenter window and keeps the picture hidden. */
addEventListener('keydown', event => {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
  if (!curtainState || (!/^p$/i.test(event.key || '') && event.code !== 'KeyP')) return;
  const target = event.target;
  if (target && target.closest &&
      target.closest('input,textarea,select,[contenteditable]')) return;
  if (typeof panelOpen === 'function' && panelOpen()) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  if (typeof presenter === 'function') presenter();
}, true);
Object.assign(KIT, {curtainUp, toggleCurtain});
