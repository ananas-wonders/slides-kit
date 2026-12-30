/* One dialog on the audience screen for jump, help, edit and practice.
   Offers openPanel(name, html), closePanel(), panelOpen() and isPanel(name).
   Focus moves in and back, Escape closes, and the talk's keys pause. Never shows notes. */
let panelEl = null, panelCurrent = null, panelReturn = null;

function panelOpen() { return panelCurrent !== null; }
function isPanel(name) { return panelCurrent === name; }

const panelLabel = name => ({
  jump: W.jump, help: W.help, edit: W.edit, practice: W.practice
}[name] || name);

const panelFocusable = () => panelEl ? $$(
  'button:not([disabled]),a[href],input:not([type="hidden"]):not([disabled]),' +
  'select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"]),' +
  '[contenteditable="true"]', panelEl
).filter(el => el.getClientRects().length) : [];

function trapPanelFocus(event) {
  const list = panelFocusable();
  if (!list.length) { event.preventDefault(); panelEl.focus(); return; }
  const first = list[0], last = list[list.length - 1], active = document.activeElement;
  const inside = panelEl.contains(active);
  if (event.shiftKey) {
    if (!inside || active === first || active === panelEl) { event.preventDefault(); last.focus(); }
  } else if (!inside || active === last) { event.preventDefault(); first.focus(); }
}

function openPanel(name, html) {
  if (!panelEl) {
    panelEl = document.createElement('div');
    panelEl.id = 'panel';
    panelEl.tabIndex = -1;
    panelEl.setAttribute('role', 'dialog');
    panelEl.setAttribute('aria-modal', 'true');
    panelEl.addEventListener('click', event => {
      if (event.target.closest && event.target.closest('[data-close]')) {
        event.preventDefault();
        event.stopPropagation();
        closePanel();
      }
    });
    stage.append(panelEl);
  }
  if (!panelCurrent) {
    const active = document.activeElement;
    panelReturn = active && active !== document.body && active !== document.documentElement
      ? active : null;
  }
  panelCurrent = name;
  panelEl.className = 'panel panel-' + name;
  panelEl.dataset.panel = name;
  panelEl.setAttribute('aria-label', panelLabel(name));
  const slide = current >= 0 && els[current]
    ? getComputedStyle(els[current]).fontFamily : '';
  panelEl.style.fontFamily = slide || 'system-ui, sans-serif';
  panelEl.innerHTML = `<div class="panel-card panel-card-${name}">${html}</div>`;
  const auto = $('[autofocus]', panelEl)
    || $('input:not([type="hidden"]):not([disabled]),textarea:not([disabled]),' +
      'select:not([disabled]),[contenteditable="true"]', panelEl)
    || panelEl;
  auto.focus({preventScroll: true});
  return panelEl;
}

function closePanel() {
  if (!panelCurrent || !panelEl) return false;
  panelCurrent = null;
  const back = panelReturn;
  panelReturn = null;
  const hadFocus = panelEl.contains(document.activeElement);
  panelEl.innerHTML = '';
  panelEl.className = '';
  panelEl.removeAttribute('data-panel');
  panelEl.removeAttribute('aria-label');
  panelEl.style.fontFamily = '';
  let focused = false;
  const backSlide = back && back.closest ? back.closest('.slide') : null;
  const sameSlide = !backSlide || (current >= 0 && backSlide === els[current]);
  if (back && back.isConnected && sameSlide && typeof back.focus === 'function') {
    back.focus({preventScroll: true});
    focused = document.activeElement === back;
  }
  if (!focused && current >= 0 && els[current]) focused = focusSlideHeading(els[current]);
  if (!focused && hadFocus) panelEl.blur();
  return true;
}

addEventListener('keydown', event => {
  if (!panelOpen()) return;
  if (event.key === 'Tab') { trapPanelFocus(event); return; }
  if (event.key !== 'Escape') return;
  const target = event.target;
  if (target && target.closest
    && target.closest('input,textarea,select,[contenteditable]:not([contenteditable="false"])')) return;
  event.preventDefault();
  closePanel();
});

Object.assign(KIT, {openPanel, closePanel, panelOpen});
