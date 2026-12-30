/* Practice run: per-slide timing, a calm summary and cut ideas. Nothing is stored. */

const PRAC_WAITING = new Set(['vote', 'quiz', 'break']);
const PRAC_LONG_MS = 5 * 60 * 1000;
const PRAC_MIN_SPEAK_SEC = 30;
const PRAC_MIN_SPEAK_WORDS = 20;

const pracFill = (text, vars) => String(text).replace(/\{(\w+)\}/g,
  (m, key) => vars && vars[key] != null ? localDigits(vars[key]) : m);
const pracW = (key, vars) => pracFill(W[key] != null ? W[key] : key, vars);
const pracClock = ms => {
  const secs = Math.max(0, Math.round((ms || 0) / 1000));
  return localDigits(Math.floor(secs / 60) + ':' + String(secs % 60).padStart(2, '0'));
};
const pracCountWords = text => (String(text || '').trim().match(/\S+/g) || []).length;
const pracIsWaiting = slide => PRAC_WAITING.has(slide && slide.type);
const pracTitle = slide => plain((slide && (slide.title || slide.question || slide.text)) || '')
  .replace(/\s+/g, ' ').trim();
const pracSlideLabel = i => {
  const slide = L[i] || {};
  const title = pracTitle(slide);
  if (slide.auto) return pracW('practiceSectionSlide', {title: title || pracW('practice')});
  if (i >= MAIN) {
    const n = i - MAIN + 1;
    return pracW(title ? 'practiceBackupTitle' : 'practiceBackupSlide', {n, title});
  }
  const n = slide.n || i + 1;
  return pracW(title ? 'practiceSlideTitle' : 'practiceSlide', {n, title});
};
const pracSlideRef = i => {
  const slide = L[i] || {};
  const n = i >= MAIN ? i - MAIN + 1 : (slide.n || i + 1);
  const title = pracTitle(slide);
  return pracW(title ? 'practiceSlideRefTitle' : 'practiceSlideRef', {n, title});
};
const pracJoinList = items => items.length <= 1 ? items.join('')
  : items.slice(0, -1).join(pracW('practiceListSep')) + pracW('practiceAnd') + items[items.length - 1];

let pracRun = null;
let pracRuns = [];
let pracRunSeq = 0;
let pracHud = null;
let pracDock = null;
let pracNotesEl = null;
let pracTicker = 0;
let pracCopyTimer = 0;
let pracDockObserver = null;

/* Fit the stage above the practice bar, so neither the slide nor the bar is covered. */
function pracScale() {
  if (!pracDock || !pracDock.isConnected) return;
  const dockH = Math.ceil(pracDock.getBoundingClientRect().height);
  const availW = Math.max(1, innerWidth);
  const availH = Math.max(1, innerHeight - dockH - 1);
  const k = Math.min(availW / 1920, availH / 1080);
  const x = (availW - 1920 * k) / 2;
  const y = (availH - 1080 * k) / 2;
  stage.style.transform = `translate(${x}px,${y}px) scale(${k})`;
}

/* Copy the active style tokens and font onto our root, so the UI works inside or outside #stage. */
function pracTokens(root) {
  if (!root) return;
  const cs = getComputedStyle(stage);
  ['--bg', '--ink', '--sub', '--line', '--hi', '--hit', '--onhi', '--panel', '--focus']
    .forEach(name => {
      const value = cs.getPropertyValue(name).trim();
      if (value) root.style.setProperty(name, value);
    });
  const active = $('.slide.on', stage) || $('.slide', stage);
  if (active) root.style.fontFamily = getComputedStyle(active).fontFamily;
}

/* ---------- plan and timing maths ---------- */

function pracPlanOn() {
  if (shortOn) return true;
  try { return !!(KIT.state && KIT.state().short); } catch (_) { return false; }
}

function pracBasePlan() {
  const raw = D && D.plan;
  const pick = raw && typeof raw === 'object'
    ? (pracPlanOn() && raw.short ? raw.short : raw.full) : null;
  const map = new Array(L.length).fill(0);
  const sections = {};
  if (!pick || typeof pick !== 'object') {
    return {map, sections, total: null, hasPlan: false};
  }
  const slides = pick.slides && typeof pick.slides === 'object' ? pick.slides : {};
  L.forEach((slide, i) => {
    const el = els[i];
    const value = el && slides[el.id] != null ? Number(slides[el.id]) : NaN;
    if (Number.isFinite(value) && value > 0) map[i] = value * 1000;
  });
  if (pick.sections && typeof pick.sections === 'object') {
    Object.keys(pick.sections).forEach(k => {
      const value = Number(pick.sections[k]);
      if (Number.isFinite(value)) sections[k] = value * 1000;
    });
  }
  const total = Number(pick.total);
  const hasPlan = pick.planned !== false && Number.isFinite(total) && total > 0;
  return {map, sections, total: hasPlan ? total * 1000 : null, hasPlan};
}

function pracRunPlan(run, base) {
  const map = base.map.slice();
  if (!base.hasPlan) return {map, sections: {}, total: null, hasPlan: false};
  const start = Math.max(0, Math.min(run.startIndex || 0, L.length));
  if (start === 0) return {map, sections: base.sections, total: base.total, hasPlan: true};
  const sections = {};
  let total = 0, anyMain = false;
  L.forEach((slide, i) => {
    if (i < start || i >= MAIN) return;
    anyMain = true;
    const value = map[i] || 0;
    total += value;
    if (value > 0) sections[slide.k] = (sections[slide.k] || 0) + value;
  });
  return {map, sections, total: anyMain ? total : null, hasPlan: anyMain};
}

function pracCore(run) {
  const plan = pracRunPlan(run, pracBasePlan());
  const counted = i => run.excluded.has(i) ? 0 : (run.times[i] || 0);
  const visited = [...run.visited].sort((a, b) => a - b);
  const main = visited.filter(i => i < MAIN);
  const includedMain = main.filter(i => !run.excluded.has(i));
  const totalMs = main.reduce((sum, i) => sum + counted(i), 0);
  const backupMs = visited.filter(i => i >= MAIN).reduce((sum, i) => sum + counted(i), 0);
  const waitingMs = includedMain.filter(i => pracIsWaiting(L[i]))
    .reduce((sum, i) => sum + counted(i), 0);
  const speakingIdx = includedMain.filter(i => !pracIsWaiting(L[i]));
  const speakingMs = speakingIdx.reduce((sum, i) => sum + counted(i), 0);
  const words = speakingIdx.reduce((sum, i) => sum + pracCountWords(plain(L[i].notes || '')), 0);
  const pace = speakingMs >= PRAC_MIN_SPEAK_SEC * 1000 && words >= PRAC_MIN_SPEAK_WORDS
    ? Math.round(words * 60000 / speakingMs) : null;
  const sections = [];
  D.sections.forEach((section, k) => {
    const inSection = main.filter(i => L[i].k === k);
    if (!inSection.length) return;
    sections.push({
      k,
      title: section.title || '',
      speaker: section.speaker || '',
      actualMs: inSection.reduce((sum, i) => sum + counted(i), 0),
      plannedMs: plan.sections[k] || 0
    });
  });
  const bySpeaker = new Map();
  sections.forEach(section => {
    const name = String(section.speaker || '').trim();
    if (!name) return;
    const row = bySpeaker.get(name) || {name, actualMs: 0, plannedMs: 0};
    row.actualMs += section.actualMs;
    row.plannedMs += section.plannedMs;
    bySpeaker.set(name, row);
  });
  return {
    run, plan, counted, visited, main, includedMain, speakingIdx, totalMs, backupMs,
    waitingMs, speakingMs, words, pace, sections, speakers: [...bySpeaker.values()]
  };
}

function pracSummaryData(run) {
  const core = pracCore(run);
  const plannedMs = core.plan.hasPlan ? core.plan.total : null;
  const totalLine = plannedMs != null
    ? pracW('practiceTotal', {total: pracClock(core.totalMs), planned: pracClock(plannedMs)})
    : pracW('practiceTotalNoPlan', {total: pracClock(core.totalMs)});
  const long = [...run.visited].filter(i => (run.times[i] || 0) > PRAC_LONG_MS)
    .sort((a, b) => a - b)
    .map(i => ({
      i,
      label: pracSlideLabel(i),
      timeMs: run.times[i] || 0,
      excluded: run.excluded.has(i)
    }));
  const longest = [];
  if (plannedMs != null) {
    core.main.filter(i => !L[i].auto && core.counted(i) > 0 && core.plan.map[i] > 0)
      .map(i => ({
        i,
        label: pracSlideLabel(i),
        actualMs: core.counted(i),
        plannedMs: core.plan.map[i],
        delta: core.counted(i) - core.plan.map[i]
      }))
      .sort((a, b) => b.delta - a.delta || b.actualMs - a.actualMs)
      .slice(0, 3)
      .forEach(row => { if (row.delta > 0) longest.push(row); });
  }
  let suggestions = [];
  const chosenOptional = new Set();
  const overMs = plannedMs != null ? core.totalMs - plannedMs : 0;
  const fits = plannedMs != null && core.totalMs <= plannedMs;
  if (!fits) {
    if (plannedMs != null && overMs > 0) {
      const optional = core.main
        .filter(i => !L[i].auto && L[i].optional && core.counted(i) > 0)
        .sort((a, b) => core.counted(b) - core.counted(a));
      const chosen = [];
      let saved = 0;
      for (const i of optional) {
        chosen.push(i);
        chosenOptional.add(i);
        saved += core.counted(i);
        if (saved >= overMs) break;
      }
      if (chosen.length) {
        const refs = pracJoinList(chosen.map(pracSlideRef));
        const vars = {
          slides: refs,
          time: pracClock(saved),
          total: pracClock(Math.max(0, core.totalMs - saved)),
          over: pracClock(Math.max(0, overMs - saved))
        };
        suggestions.push(pracW(saved >= overMs ? 'practiceOptional' : 'practiceOptionalStill', vars));
      }
    }
    const baseline = core.pace || (D.words_per_minute > 0 ? Math.round(D.words_per_minute) : 125);
    core.speakingIdx.map(i => {
      const ms = core.counted(i);
      if (ms < 1000) return null;
      const words = pracCountWords(plain(L[i].notes || ''));
      if (words < PRAC_MIN_SPEAK_WORDS) return null;
      const seconds = ms / 1000;
      const needs = words / baseline * 60;
      const excess = needs - seconds;
      if (excess >= 15 && words / (seconds / 60) >= baseline * 1.5) {
        return {i, words, ms, needs, excess};
      }
      return null;
    }).filter(Boolean).sort((a, b) => b.excess - a.excess).slice(0, 2).forEach(item => {
      suggestions.push(pracW('practiceNotesLong', {
        slide: pracSlideLabel(item.i),
        words: item.words,
        time: pracClock(item.ms),
        pace: baseline,
        needs: pracClock(item.needs * 1000)
      }));
    });
    if (plannedMs != null && overMs > 0 && suggestions.length < 2) {
      const section = core.sections.map(row => ({...row, delta: row.actualMs - row.plannedMs}))
        .filter(row => row.delta > 0).sort((a, b) => b.delta - a.delta)[0];
      if (section) {
        suggestions.push(pracW('practiceSectionOver', {
          over: pracClock(overMs),
          section: String(section.title || '').replace(/\s+/g, ' ').trim(),
          delta: pracClock(section.delta)
        }));
      }
    }
    if (plannedMs != null && overMs > 0 && suggestions.length < 2) {
      for (const row of longest) {
        if (suggestions.length >= 2) break;
        if (chosenOptional.has(row.i)) continue;
        suggestions.push(pracW('practiceSlideOver', {
          slide: row.label,
          delta: pracClock(row.delta),
          actual: pracClock(row.actualMs),
          planned: pracClock(row.plannedMs)
        }));
      }
    }
    suggestions = suggestions.slice(0, 3);
  }
  let paceLine = null;
  let paceUse = null;
  if (core.pace != null) {
    paceLine = pracW('practicePace', {pace: core.pace});
    const set = typeof D.words_per_minute === 'number' && D.words_per_minute > 0
      ? Math.round(D.words_per_minute) : null;
    paceUse = set == null ? pracW('practicePaceUse', {pace: core.pace})
      : set === core.pace ? pracW('practicePaceUseDone', {pace: core.pace})
        : pracW('practicePaceUseUpdate', {set, pace: core.pace});
  }
  const runRows = pracRuns.map((item, index) => ({
    n: index + 1,
    core: item === run ? core : pracCore(item)
  }));
  return {
    run, core, totalLine, plannedMs, longest, suggestions, fits, long, paceLine, paceUse,
    runs: runRows, hasPlan: plannedMs != null
  };
}

function pracTotalLine(item) {
  const planned = item.plan.hasPlan ? item.plan.total : null;
  return planned != null
    ? pracW('practiceTotal', {total: pracClock(item.totalMs), planned: pracClock(planned)})
    : pracW('practiceTotalNoPlan', {total: pracClock(item.totalMs)});
}

/* ---------- summary text and html ---------- */

function pracSummaryText(data) {
  const core = data.core;
  const lines = [pracW('practiceSummary'), data.totalLine];
  if (core.waitingMs > 0) lines.push(pracW('practiceWaiting', {time: pracClock(core.waitingMs)}));
  if (core.backupMs > 0) lines.push(pracW('practiceBackup', {time: pracClock(core.backupMs)}));
  data.long.forEach(item => {
    const answer = pracW(item.excluded ? 'practiceNotCounted' : 'practiceCounted');
    lines.push(pracW('practiceLongAsk', {slide: item.label, time: pracClock(item.timeMs)}) + ' ' + answer);
  });
  if (core.sections.length) {
    lines.push('', pracW('practiceSections'));
    core.sections.forEach(section => {
      let line = (plain(section.title || '') || '');
      if (section.speaker) line += ' (' + plain(section.speaker) + ')';
      line += ': ' + pracClock(section.actualMs);
      if (data.hasPlan && section.plannedMs > 0) {
        line += ' (' + pracW('practicePlan', {time: pracClock(section.plannedMs)}) + ')';
      }
      lines.push(line);
    });
  }
  if (core.speakers.length) {
    lines.push('', pracW('practiceSpeakers'));
    core.speakers.forEach(speaker => {
      let line = plain(speaker.name) + ': ' + pracClock(speaker.actualMs);
      if (data.hasPlan && speaker.plannedMs > 0) {
        line += ' (' + pracW('practicePlan', {time: pracClock(speaker.plannedMs)}) + ')';
      }
      lines.push(line);
    });
  }
  lines.push('', pracW('practiceLongest'));
  if (!data.hasPlan) lines.push(pracW('practiceNoPlan'));
  else if (!data.longest.length) lines.push(pracW('practiceAllFitPlan'));
  else data.longest.forEach(row => {
    let line = row.label + ': ' + pracClock(row.actualMs);
    line += ' (' + pracW('practicePlan', {time: pracClock(row.plannedMs)}) + ')';
    lines.push(line);
  });
  if (data.fits) {
    lines.push('', pracW('practiceFits'));
  } else if (data.suggestions.length) {
    lines.push('', pracW('practiceSuggestions'));
    data.suggestions.forEach(item => lines.push('- ' + item));
  }
  if (data.paceLine) lines.push('', data.paceLine, data.paceUse);
  if (data.runs.length > 1) {
    lines.push('', pracW('practiceRuns'));
    data.runs.forEach(row => {
      lines.push(pracW('practiceRun', {n: row.n}) + ': ' + pracTotalLine(row.core));
    });
  }
  return lines.join('\n');
}

function pracRowHtml(label, cells, timeCell) {
  return '<tr><td dir="auto">' + esc(label) + '</td>' + cells.map(cell =>
    '<td' + (timeCell ? ' dir="ltr"' : '') + '>' + esc(cell) + '</td>').join('') + '</tr>';
}

function pracSummaryBody(data) {
  const core = data.core;
  let html = '<div class="pr-head"><div>' +
    '<p class="pr-kicker" dir="auto">' + esc(pracW('practice')) + '</p>' +
    '<p class="pr-title" role="heading" aria-level="2" dir="auto">' +
    esc(pracW('practiceSummary')) + '</p></div>' +
    '<button type="button" class="pr-btn pr-small pr-quiet" data-pr-action="close">' +
    esc(pracW('practiceClose')) + '</button></div>' +
    '<p class="pr-total" dir="auto">' + esc(data.totalLine) + '</p>';
  if (core.waitingMs > 0) {
    html += '<p class="pr-apart" dir="auto">' +
      esc(pracW('practiceWaiting', {time: pracClock(core.waitingMs)})) + '</p>';
  }
  if (core.backupMs > 0) {
    html += '<p class="pr-apart" dir="auto">' +
      esc(pracW('practiceBackup', {time: pracClock(core.backupMs)})) + '</p>';
  }
  if (data.long.length) {
    html += '<div class="pr-longs">';
    data.long.forEach(item => {
      html += '<div class="pr-long">' +
        '<p class="pr-long-q" dir="auto">' +
        esc(pracW('practiceLongAsk', {slide: item.label, time: pracClock(item.timeMs)})) + '</p>' +
        '<div class="pr-actions pr-small-actions">' +
        '<button type="button" class="pr-btn pr-small' + (item.excluded ? '' : ' pr-on') +
        '" aria-pressed="' + (item.excluded ? 'false' : 'true') +
        '" data-pr-action="long" data-pr-slide="' + item.i + '" data-pr-count="1">' +
        esc(pracW('practiceCountIt')) + '</button>' +
        '<button type="button" class="pr-btn pr-small' + (item.excluded ? ' pr-on' : '') +
        '" aria-pressed="' + (item.excluded ? 'true' : 'false') +
        '" data-pr-action="long" data-pr-slide="' + item.i + '" data-pr-count="0">' +
        esc(pracW('practiceLeaveOut')) + '</button>' +
        '<span class="pr-state-tag" dir="auto">' +
        esc(pracW(item.excluded ? 'practiceNotCounted' : 'practiceCounted')) + '</span>' +
        '</div></div>';
    });
    html += '</div>';
  }
  if (core.sections.length) {
    html += '<p class="pr-h" role="heading" aria-level="3" dir="auto">' +
      esc(pracW('practiceSections')) + '</p><ul class="pr-list">';
    core.sections.forEach(section => {
      const name = esc(plain(section.title || ''));
      const speaker = section.speaker
        ? ' <span class="pr-sub" dir="auto">' + esc(plain(section.speaker)) + '</span>' : '';
      const planned = data.hasPlan && section.plannedMs > 0
        ? ' <span class="pr-sub">(' +
          esc(pracW('practicePlan', {time: pracClock(section.plannedMs)})) + ')</span>' : '';
      html += '<li class="pr-row"><span class="pr-name" dir="auto">' + name + speaker +
        '</span><span class="pr-val"><span class="pr-time" dir="ltr">' +
        pracClock(section.actualMs) + '</span>' + planned + '</span></li>';
    });
    html += '</ul>';
  }
  if (core.speakers.length) {
    html += '<p class="pr-h" role="heading" aria-level="3" dir="auto">' +
      esc(pracW('practiceSpeakers')) + '</p><ul class="pr-list">';
    core.speakers.forEach(speaker => {
      const planned = data.hasPlan && speaker.plannedMs > 0
        ? ' <span class="pr-sub">(' +
          esc(pracW('practicePlan', {time: pracClock(speaker.plannedMs)})) + ')</span>' : '';
      html += '<li class="pr-row"><span class="pr-name" dir="auto">' +
        esc(plain(speaker.name)) + '</span><span class="pr-val"><span class="pr-time" dir="ltr">' +
        pracClock(speaker.actualMs) + '</span>' + planned + '</span></li>';
    });
    html += '</ul>';
  }
  html += '<p class="pr-h" role="heading" aria-level="3" dir="auto">' +
    esc(pracW('practiceLongest')) + '</p>';
  if (!data.hasPlan) {
    html += '<p class="pr-note" dir="auto">' + esc(pracW('practiceNoPlan')) + '</p>';
  } else if (!data.longest.length) {
    html += '<p class="pr-note" dir="auto">' + esc(pracW('practiceAllFitPlan')) + '</p>';
  } else {
    html += '<ul class="pr-list">';
    data.longest.forEach(row => {
      html += '<li class="pr-row"><span class="pr-name" dir="auto">' + esc(row.label) +
        '</span><span class="pr-val"><span class="pr-time" dir="ltr">' + pracClock(row.actualMs) +
        '</span> <span class="pr-sub">(' +
        esc(pracW('practicePlan', {time: pracClock(row.plannedMs)})) + ')</span></span></li>';
    });
    html += '</ul>';
  }
  if (data.fits) {
    html += '<p class="pr-note pr-fits" dir="auto">' + esc(pracW('practiceFits')) + '</p>';
  } else if (data.suggestions.length) {
    html += '<p class="pr-h" role="heading" aria-level="3" dir="auto">' +
      esc(pracW('practiceSuggestions')) + '</p><ul class="pr-suggestions">';
    data.suggestions.forEach(item => {
      html += '<li dir="auto">' + esc(item) + '</li>';
    });
    html += '</ul>';
  }
  if (data.paceLine) {
    html += '<div class="pr-pace"><p class="pr-pace-line" dir="auto">' +
      esc(data.paceLine) + '</p><p class="pr-note" dir="auto">' + esc(data.paceUse) + '</p></div>';
  }
  if (data.runs.length > 1) {
    const keys = [];
    data.runs.forEach(row => row.core.sections.forEach(section => {
      if (!keys.some(item => item.k === section.k)) keys.push({k: section.k, title: section.title});
    }));
    keys.sort((a, b) => a.k - b.k);
    const anyWaiting = data.runs.some(row => row.core.waitingMs > 0);
    const anyBackup = data.runs.some(row => row.core.backupMs > 0);
    html += '<p class="pr-h" role="heading" aria-level="3" dir="auto">' +
      esc(pracW('practiceRuns')) + '</p><div class="pr-scroll"><table class="pr-table"><thead><tr><th></th>' +
      data.runs.map(row => '<th scope="col" dir="auto">' +
        esc(pracW('practiceRun', {n: row.n})) + '</th>').join('') +
      '</tr></thead><tbody>' +
      pracRowHtml(pracW('practiceRowTotal'), data.runs.map(row => pracClock(row.core.totalMs)), true);
    if (anyWaiting) {
      html += pracRowHtml(pracW('practiceRowWaiting'),
        data.runs.map(row => pracClock(row.core.waitingMs)), true);
    }
    if (anyBackup) {
      html += pracRowHtml(pracW('practiceRowBackup'),
        data.runs.map(row => row.core.backupMs ? pracClock(row.core.backupMs) : '-'), true);
    }
    keys.forEach(key => {
      html += pracRowHtml(plain(key.title || '') || '-', data.runs.map(row => {
        const found = row.core.sections.find(section => section.k === key.k);
        return found ? pracClock(found.actualMs) : '-';
      }), true);
    });
    html += '</tbody></table></div>';
  }
  const text = pracSummaryText(data);
  html += '<div class="pr-actions pr-end-actions">' +
    '<button type="button" class="pr-btn pr-primary" data-pr-action="copy">' +
    esc(pracW('practiceCopy')) + '</button>' +
    '<button type="button" class="pr-btn" data-pr-action="save">' +
    esc(pracW('practiceSave')) + '</button></div>' +
    '<details class="pr-details"><summary dir="auto">' + esc(pracW('practiceText')) +
    '</summary><pre class="pr-plain" dir="auto">' + esc(text) + '</pre></details>';
  return html;
}

/* ---------- panels ---------- */

function pracOpenPanel(kind, html) {
  openPanel('practice', html);
  const id = kind === 'summary' ? 'pr-summary-root' : 'pr-start-root';
  const root = document.getElementById(id);
  if (root) {
    pracTokens(root);
    const card = root.closest('.panel-card');
    if (card) card.classList.add(kind === 'summary' ? 'pr-card-summary' : 'pr-card-start');
  }
}

function pracClosePanel() {
  if (panelOpen()) closePanel();
}

function pracOpenStart() {
  if (pracRun && pracRun.active) return;
  pracClosePanel();
  const html = '<div class="pr-root pr-start" id="pr-start-root" data-live>' +
    '<p class="pr-kicker" dir="auto">' + esc(pracW('practice')) + '</p>' +
    '<p class="pr-title" role="heading" aria-level="2" dir="auto">' +
    esc(pracW('practiceAsk')) + '</p>' +
    '<p class="pr-note" dir="auto">' + esc(pracW('practiceHint')) + '</p>' +
    '<div class="pr-actions">' +
    '<button type="button" class="pr-btn pr-primary" data-pr-action="start" ' +
    'data-pr-where="here">' + esc(pracW('practiceFromHere')) + '</button>' +
    '<button type="button" class="pr-btn" data-pr-action="start" data-pr-where="start">' +
    esc(pracW('practiceFromStart')) + '</button>' +
    '<button type="button" class="pr-btn pr-quiet" data-pr-action="cancel">' +
    esc(pracW('practiceCancel')) + '</button></div></div>';
  pracOpenPanel('start', html);
}

function pracRenderSummary(focusIndex, focusCount) {
  const root = document.getElementById('pr-summary-root');
  if (!root || !pracRun) return;
  root.innerHTML = pracSummaryBody(pracSummaryData(pracRun));
  if (focusIndex != null) {
    const selector = '[data-pr-action="long"][data-pr-slide="' + focusIndex +
      '"][data-pr-count="' + (focusCount ? '1' : '0') + '"]';
    const button = $(selector, root);
    if (button) button.focus();
  }
}

function pracOpenSummary(run) {
  const data = pracSummaryData(run);
  const html = '<div class="pr-root pr-summary" id="pr-summary-root" data-live>' +
    pracSummaryBody(data) + '</div>';
  pracOpenPanel('summary', html);
  const root = document.getElementById('pr-summary-root');
  if (root) {
    root.addEventListener('touchstart', event => event.stopPropagation(), {passive: true});
    root.addEventListener('touchend', event => event.stopPropagation(), {passive: true});
  }
}

function pracCopyText(button, text) {
  const done = () => {
    if (!button) return;
    button.textContent = pracW('practiceCopied');
    clearTimeout(pracCopyTimer);
    pracCopyTimer = setTimeout(() => { button.textContent = pracW('practiceCopy'); }, 2500);
  };
  const failed = () => {
    if (button) button.textContent = pracW('practiceCopyFailed');
    const details = $('.pr-details');
    if (details) details.open = true;
  };
  const fallback = () => {
    try {
      const area = document.createElement('textarea');
      area.value = text;
      area.setAttribute('readonly', '');
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.append(area);
      area.select();
      const ok = document.execCommand('copy');
      area.remove();
      ok ? done() : failed();
    } catch (_) {
      failed();
    }
  };
  if (navigator.clipboard && navigator.clipboard.writeText) {
    navigator.clipboard.writeText(text).then(done, fallback);
  } else {
    fallback();
  }
}

function pracSaveText(text) {
  const blob = new Blob([text], {type: 'text/plain;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'practice-summary.txt';
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ---------- active run and HUD ---------- */

function pracLiveElapsed() {
  if (!pracRun) return 0;
  const done = Object.keys(pracRun.times).reduce((sum, key) => sum + (pracRun.times[key] || 0), 0);
  return done + (pracRun.enteredAt != null ? Math.max(0, Date.now() - pracRun.enteredAt) : 0);
}

function pracUpdateHud() {
  if (!pracHud || !pracRun) return;
  const clock = $('#pr-clock', pracHud);
  if (clock) clock.textContent = pracClock(pracLiveElapsed());
  const state = $('#pr-state', pracHud);
  if (state) {
    state.hidden = !pracRun.paused;
    state.textContent = pracRun.paused ? pracW('practicePaused') : '';
  }
  const pause = $('[data-pr-action="pause"]', pracHud);
  if (pause) {
    pause.textContent = pracW(pracRun.paused ? 'practiceResume' : 'practicePause');
    pause.setAttribute('aria-pressed', pracRun.paused ? 'true' : 'false');
  }
  pracHud.dataset.paused = pracRun.paused ? 'true' : 'false';
  pracHud.dataset.slide = String(current);
}

function pracRefreshNotes() {
  if (!pracNotesEl) return;
  const slide = L[current];
  const body = $('.pr-notes-text', pracNotesEl);
  if (body) body.textContent = (slide && plain(slide.notes || '')) || pracW('practiceNoNotes');
}

function pracCreateHud() {
  pracRemoveHud();
  const dock = document.createElement('div');
  dock.id = 'pr-dock';
  dock.className = 'pr-dock';
  dock.setAttribute('data-live', '');
  dock.addEventListener('touchstart', event => event.stopPropagation(), {passive: true});
  dock.addEventListener('touchend', event => event.stopPropagation(), {passive: true});
  const hud = document.createElement('div');
  hud.id = 'pr-hud';
  hud.className = 'pr-hud';
  hud.setAttribute('data-live', '');
  hud.innerHTML = '<span class="pr-badge" dir="auto">' + esc(pracW('practice')) + '</span>' +
    '<span class="pr-clock" id="pr-clock" dir="ltr">0:00</span>' +
    '<span class="pr-state" id="pr-state" dir="auto" hidden></span>' +
    '<button type="button" class="pr-btn pr-small" data-pr-action="pause">' +
    esc(pracW('practicePause')) + '</button>' +
    '<button type="button" class="pr-btn pr-small" data-pr-action="end">' +
    esc(pracW('practiceEnd')) + '</button>';
  const notes = document.createElement('div');
  notes.id = 'pr-notes';
  notes.className = 'pr-notes';
  notes.setAttribute('data-live', '');
  notes.setAttribute('role', 'note');
  notes.setAttribute('aria-label', pracW('practiceNotes'));
  notes.innerHTML = '<span class="pr-notes-label" dir="auto">' + esc(pracW('practiceNotes')) +
    '</span><p class="pr-notes-text" dir="auto"></p>';
  dock.append(hud, notes);
  document.body.append(dock);
  pracTokens(dock);
  pracHud = hud;
  pracNotesEl = notes;
  pracDock = dock;
  if (window.ResizeObserver) {
    pracDockObserver = new ResizeObserver(() => { if (pracDock) pracScale(); });
    pracDockObserver.observe(dock);
  }
  pracTicker = setInterval(pracUpdateHud, 250);
  pracUpdateHud();
  pracRefreshNotes();
  pracScale();
}

function pracRemoveHud() {
  clearInterval(pracTicker);
  pracTicker = 0;
  if (pracDockObserver) {
    pracDockObserver.disconnect();
    pracDockObserver = null;
  }
  if (pracDock) pracDock.remove();
  pracDock = null;
  pracHud = null;
  pracNotesEl = null;
  if (typeof scale === 'function') scale();
}

function pracCloseVisit(index) {
  if (!pracRun || pracRun.enteredAt == null) return;
  const at = index == null ? pracRun.at : index;
  const dt = Math.max(0, Date.now() - pracRun.enteredAt);
  if (at != null && at >= 0) pracRun.times[at] = (pracRun.times[at] || 0) + dt;
  pracRun.enteredAt = null;
}

function pracStart(fromStart) {
  if (current < 0) return;
  pracClosePanel();
  const run = {
    id: ++pracRunSeq,
    startIndex: fromStart ? 0 : current,
    times: {},
    visited: new Set(),
    at: current,
    enteredAt: null,
    paused: false,
    active: false,
    excluded: new Set()
  };
  pracRun = run;
  prInPractice = true;
  if (fromStart && current !== 0) show(0);
  run.active = true;
  run.at = current;
  run.visited.add(current);
  if (current >= 0) run.enteredAt = Date.now();
  pracCreateHud();
}

function pracEndRun() {
  if (!pracRun || !pracRun.active) return;
  pracCloseVisit(pracRun.at);
  pracRun.active = false;
  prInPractice = false;
  pracRemoveHud();
  pracRuns.push(pracRun);
  if (typeof prResetTalk === 'function') prResetTalk();
  pracOpenSummary(pracRun);
}

function pracSetPaused(value) {
  if (!pracRun || !pracRun.active || pracRun.paused === value) return;
  if (value) {
    pracCloseVisit(pracRun.at);
    pracRun.paused = true;
  } else {
    pracRun.paused = false;
    pracRun.at = current;
    if (current >= 0) pracRun.visited.add(current);
    pracRun.enteredAt = Date.now();
  }
  pracUpdateHud();
}

function pracToggle(event) {
  if (KIT.shared) return;
  if (event && event.target && event.target.closest &&
      event.target.closest('input,textarea,select,[contenteditable]')) return;
  if (pracRun && pracRun.active) pracEndRun();
  else pracOpenStart();
}

function pracHandleAction(button) {
  const action = button.dataset.prAction;
  if (action === 'start' && !(pracRun && pracRun.active)) {
    pracStart(button.dataset.prWhere === 'start');
  } else if (action === 'cancel' || action === 'close') {
    pracClosePanel();
  } else if (action === 'end') {
    pracEndRun();
  } else if (action === 'pause' && pracRun && pracRun.active) {
    pracSetPaused(!pracRun.paused);
  } else if (action === 'long' && pracRun) {
    const index = Number(button.dataset.prSlide);
    const count = button.dataset.prCount === '1';
    if (count) pracRun.excluded.delete(index);
    else pracRun.excluded.add(index);
    pracRenderSummary(index, count);
  } else if (action === 'copy' && pracRun) {
    const text = pracSummaryText(pracSummaryData(pracRun));
    pracCopyText(button, text);
  } else if (action === 'save' && pracRun) {
    pracSaveText(pracSummaryText(pracSummaryData(pracRun)));
  }
}

/* ---------- events and keys ---------- */

on('leave', i => {
  if (!pracRun || !pracRun.active) return;
  pracCloseVisit(i);
});

on('show', i => {
  if (!pracRun || !pracRun.active) return;
  pracRun.at = i;
  pracRun.visited.add(i);
  if (!pracRun.paused) pracRun.enteredAt = Date.now();
  pracRefreshNotes();
  pracUpdateHud();
  pracScale();
});

if (!KIT.shared) bindKey('t', pracW('practiceHelp'), pracToggle);

document.addEventListener('click', event => {
  const button = event.target && event.target.closest
    ? event.target.closest('[data-pr-action]') : null;
  if (!button) return;
  event.preventDefault();
  pracHandleAction(button);
});

/* Pressing next at the real end of the talk ends the run, after any animation and gate. */
const pracIsAdvance = event => {
  if (event.ctrlKey || event.metaKey || event.altKey || event.repeat) return false;
  if ([' ', 'PageDown', 'Enter', 'ArrowDown'].includes(event.key)) return true;
  return event.key === (RTL ? 'ArrowLeft' : 'ArrowRight');
};

function pracBlocked() {
  return panelOpen() || curtainUp();
}

function pracAtEnd() {
  if (current < 0 || playing) return false;
  const part = parts[current] || {};
  if (part.gate && !els[current].classList.contains('rev')) return false;
  if (part.next && !part.gate) {
    const says = typeof part.says === 'function'
      ? safely(current, 'says', () => part.says()) : '';
    if (says) return false;
    const breakBox = $('.brk', els[current]);
    if (breakBox && breakBox.dataset.state === 'idle') return false;
  }
  return nextSlideIndex(current) < 0;
}

addEventListener('resize', () => { if (pracDock) pracScale(); });

addEventListener('keydown', event => {
  if (!pracRun || !pracRun.active || pracBlocked()) return;
  if (event.target && event.target.closest &&
      event.target.closest('button,a,input,textarea,select,[contenteditable]')) return;
  if (!pracIsAdvance(event) || !pracAtEnd()) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  pracEndRun();
}, true);

stage.addEventListener('click', event => {
  if (!pracRun || !pracRun.active || pracBlocked()) return;
  if (event.target.closest && event.target.closest('button,a,input,.sl,[data-live]')) return;
  if (!pracAtEnd()) return;
  const box = stage.getBoundingClientRect();
  const x = box.width ? (event.clientX - box.left) / box.width : 0;
  const back = RTL ? x > .85 : x < .15;
  if (back) return;
  event.preventDefault();
  event.stopImmediatePropagation();
  pracEndRun();
}, true);
