/* Help card (?): the keys this deck actually has, read from bindKey, and a clicker test
   that names what each button will do without moving the talk. */
const helpKeyNames = {
  ' ': 'helpSpace', pagedown: 'helpPageDown', pageup: 'helpPageUp', enter: 'helpEnter',
  backspace: 'helpBackspace', escape: 'helpEsc', home: 'helpHome', end: 'helpEnd'
};
const helpSymbols = {
  arrowleft: '←', arrowright: '→', arrowup: '↑', arrowdown: '↓',
  '.': '.', '+': '+', '-': '−', '=': '+', '?': '?'
};
const helpKeyLabel = k => {
  if (helpKeyNames[k]) return inputWord(helpKeyNames[k]);
  if (helpSymbols[k]) return helpSymbols[k];
  if (/^f\d+$/.test(k)) return k.toUpperCase();
  if (k.length === 1) return k.toUpperCase();
  return k ? k.charAt(0).toUpperCase() + k.slice(1) : k;
};
const helpRank = k => {
  if ([' ', 'pagedown', 'pageup', 'backspace', 'arrowleft', 'arrowright', 'arrowup', 'arrowdown',
    'enter'].includes(k)) return k === ' ' ? 1 : k === 'pagedown' ? 2 : 3;
  if (k === 'b' || k === '.') return 4;
  if (k === 'x') return 5;
  if (k === 'g') return 6;
  if (k === '?') return 7;
  if (k === 'f') return 8;
  if (k === 'r') return 9;
  if (k === 'home' || k === 'end') return 10;
  if (k === '+' || k === '=' || k === '-') return 11;
  if (k === 'p') return 12;
  if (k === 'e') return 13;
  if (k === 't') return 14;
  if (/^[1-4]$/.test(k)) return 15;
  return 20;
};

let helpRowsData = [], helpActionLabel = new Map(), helpRowIndex = new Map();

function helpFeatureRows() {
  const rows = [];
  const hasVote = L.some(slide => slide && slide.type === 'vote');
  const hasSlider = L.some(slide => slide && slide.type === 'explore' && slide.x);
  const hasClock = L.some(slide => slide && slide.type === 'quiz' &&
    (slide.seconds ?? 20) > 0);
  if (hasVote) rows.push({help: inputWord('voteKeyHelp'), action: '__vote',
    keys: ['1', '2', '3', '4'], labels: ['1', '2', '3', '4']});
  if (hasSlider) rows.push({help: inputWord('helpSlider'), action: '__slider',
    keys: ['arrowleft', 'arrowright', 'arrowup', 'arrowdown'],
    labels: ['arrowleft', 'arrowright', 'arrowup', 'arrowdown'].map(helpKeyLabel)});
  if (hasClock) rows.push({help: inputWord('helpClock'), action: '__clock',
    keys: ['click'], labels: [inputWord('helpClick')]});
  return rows;
}

function buildHelpRows() {
  const byAction = new Map(), rows = [];
  for (const [key, entry] of boundKeys) {
    if (entry.action === inputNothing) continue;
    if (KIT.shared && ['p', 't', 'e', 'n'].includes(key)) continue;
    let row = byAction.get(entry.action);
    if (!row) {
      row = {help: '', action: entry.action, keys: []};
      byAction.set(entry.action, row);
      rows.push(row);
    }
    if (entry.help) row.help = entry.help;
    row.keys.push(key);
  }
  const live = rows.filter(row => row.help && row.keys.length)
    .map(row => ({...row, labels: [...new Set(row.keys.map(helpKeyLabel))]}));
  live.sort((a, b) =>
    Math.min(...a.keys.map(helpRank)) - Math.min(...b.keys.map(helpRank)));
  return live.concat(helpFeatureRows());
}

function helpHtml() {
  const rows = helpRowsData.map((row, i) => {
    const caps = row.labels.map(label => `<kbd dir="ltr">${esc(label)}</kbd>`).join('');
    return `<li class="key-row" data-row="${i}"><span class="key-caps">${caps}</span>` +
      `<span class="key-what">${esc(row.help)}</span></li>`;
  }).join('');
  const close = `<button type="button" class="panel-close" data-close ` +
    `aria-label="${esc(inputWord('helpClose'))}">×</button>`;
  return `<header class="panel-head"><div>` +
    `<h2 dir="auto">${esc(inputWord('helpTitle'))}</h2>` +
    `<p class="panel-sub" dir="auto">${esc(inputWord('helpHint'))}</p></div>` +
    `${close}</header>` +
    `<div class="help-body"><ul class="key-list">${rows}</ul>` +
    `<section class="clicker">` +
    `<h3 dir="auto">${esc(inputWord('helpClickerPrompt'))}</h3>` +
    `<p class="clicker-result" aria-live="polite" dir="auto">` +
    `${esc(inputWord('helpClickerWait'))}</p>` +
    `</section></div>`;
}

function openHelp() {
  helpRowsData = buildHelpRows();
  helpActionLabel = new Map(helpRowsData.map(row => [row.action, row.help]));
  helpRowIndex = new Map(helpRowsData.map((row, i) => [row.action, i]));
  openPanel('help', helpHtml());
}

function showClickerResult(key) {
  const low = String(key || '').toLowerCase();
  const entry = boundKeys.get(low);
  let label = inputWord('helpNothing'), idx = -1;
  if (low === '?' || low === 'escape') {
    label = inputWord('helpCloseCard');
  } else if (/^[1-4]$/.test(low) && helpRowIndex.has('__vote')) {
    label = helpActionLabel.get('__vote');
    idx = helpRowIndex.get('__vote');
  } else if (entry && helpActionLabel.has(entry.action)) {
    label = helpActionLabel.get(entry.action);
    idx = helpRowIndex.get(entry.action);
  }
  const result = $('#panel .clicker-result');
  if (result) {
    result.textContent = `${helpKeyLabel(low)}: ${label}`;
    result.dataset.key = low;
  }
  $$('#panel .key-row').forEach((row, i) => row.classList.toggle('on', i === idx));
}

bindKey('?', inputWord('help'), openHelp);

addEventListener('keydown', event => {
  if (event.defaultPrevented || !isPanel('help')) return;
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.key === 'Tab' || event.key === 'Escape') return;
  const typed = keyName(event);
  if (typed === '?' || event.key === '؟') { event.preventDefault(); closePanel(); return; }
  const target = event.target;
  if (target && target.closest && target.closest('button,a,[role="button"]')
    && (event.key === 'Enter' || event.key === ' ')) return;
  event.preventDefault();
  event.stopPropagation();
  showClickerResult(typed || event.key);
});
