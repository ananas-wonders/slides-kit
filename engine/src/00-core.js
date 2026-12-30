/* Deck data from the page and shared helpers: DOM lookup, text with facts, numbers, icons, words, direction.
   Offers: SRC, D, F, IC, KIT, ST, $, $$, clamp, lerp, calm, RTL, W, esc, fill, tx, plain, icon. */
const SRC = (() => {
  if (window.KIT_SOURCE) {
    return typeof window.KIT_SOURCE === 'string'
      ? JSON.parse(window.KIT_SOURCE) : window.KIT_SOURCE;
  }
  return JSON.parse(document.getElementById('deck-source').textContent);
})();
const D = SRC.deck;
const F = SRC.facts || {};
const IC = window.KIT_ICONS || {};
const KIT = window.KIT;
const ST = KIT.style;

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
const lerp = (a, b, t) => a + (b - a) * t;

const calm = matchMedia('(prefers-reduced-motion:reduce)').matches;
const RTL = (D.dir || document.documentElement.dir || 'ltr') === 'rtl';
const W = Object.assign({
  next: 'Next', question: 'Question', answer: 'Answer', hands: 'hands',
  example: 'Example votes', thanks: 'Thank you', sec: 's',
  tie: 'Tie', novotes: 'No votes counted', letters: 'ABCD',
  breakStart: 'Start', breakPause: 'Pause', breakResume: 'Resume',
  breakAgain: 'Start again', breakPlus: '+1 minute', breakBack: 'Room continues at',
  breakReady: 'Ready when you are', breakRunning: 'Time left', breakPaused: 'Paused',
  breakDone: 'Time is up', breakTime: 'Time left',
  keyNext: 'Next', keyBack: 'Back', keyFirst: 'First slide', keyLast: 'Last slide',
  keyReplay: 'Replay slide', keyFull: 'Full screen', keyMore: 'Value up',
  keyLess: 'Value down', keyBackup: 'Backup slides', keyPresenter: 'Presenter window',
  keyBlack: 'Black screen',
  keyTurn: 'Turn your phone sideways for the full slide.', keyDismiss: 'Dismiss',
  help: 'Help', helpTitle: 'Keys', helpHint: 'Press ? or Esc to close',
  helpClickerPrompt: 'Press the buttons of your clicker',
  helpClickerWait: 'Press a button to see what it does.',
  helpNothing: 'Does nothing here', helpCloseCard: 'Closes this card', helpClose: 'Close',
  jump: 'Jump to a slide', jumpHint: 'Type a number or letters of a title',
  jumpNone: 'No slide matches', jumpBack: 'Back to slide {n}',
  jumpBackPrev: 'Back to previous slide', jumpOptional: 'Optional',
  jumpBackup: 'Backup slides', jumpBackupSlide: 'Backup',
  jumpSectionSlide: 'Section', jumpClose: 'Close',
  edit: 'Edit text',
  practice: 'Practice', practiceHelp: 'Practice run', practiceAsk: 'Practise this talk?',
  practiceHint: 'Practice shows your notes below the slide and times each slide. ' +
    'Nothing is stored.',
  practiceFromHere: 'Practise from this slide',
  practiceFromStart: 'Practise from the start', practiceCancel: 'Not now',
  practiceEnd: 'End practice', practicePause: 'Pause', practiceResume: 'Resume',
  practicePaused: 'Paused', practiceNotes: 'Practice notes',
  practiceNoNotes: 'No notes for this slide.', practiceSummary: 'Practice summary',
  practiceTotal: '{total}, planned {planned}', practiceTotalNoPlan: 'Total {total}',
  practiceWaiting: 'Waiting: {time}', practiceBackup: 'Backup slides: {time}',
  practiceSections: 'Sections', practiceSpeakers: 'Speakers',
  practiceLongest: 'Slides that took longest compared with the plan',
  practiceAllFitPlan: 'Every slide fitted its plan.',
  practiceNoPlan: 'No time plan was set for this deck.',
  practicePlan: 'planned {time}', practiceSlide: 'Slide {n}',
  practiceSlideTitle: 'Slide {n}: {title}', practiceBackupSlide: 'Backup slide {n}',
  practiceBackupTitle: 'Backup slide {n}: {title}',
  practiceSectionSlide: 'Section title: {title}', practiceSlideRef: 'slide {n}',
  practiceSlideRefTitle: 'slide {n} ({title})', practiceListSep: ', ',
  practiceAnd: ' and ',
  practiceOptional: 'Leaving out {slides} would save {time} and bring the talk to {total}.',
  practiceOptionalStill: 'Leaving out {slides} would save {time}. ' +
    'The talk would still be {over} over.',
  practiceNotesLong: '{slide} has {words} words of notes for {time}. At about {pace} words ' +
    'a minute, the notes need {needs}.',
  practiceSectionOver: 'The talk ran {over} over. The {section} section ran {delta} over ' +
    'its plan.',
  practiceSlideOver: '{slide} ran {delta} over its plan: {actual} (planned {planned}).',
  practiceSuggestions: 'What to try next time',
  practiceFits: 'It fits the plan. No changes needed.',
  practiceLongAsk: '{slide} took {time}. Count it?', practiceCountIt: 'Count it',
  practiceLeaveOut: 'Leave it out', practiceCounted: 'Counted',
  practiceNotCounted: 'Not counted', practicePace: 'Your pace: about {pace} words a minute.',
  practicePaceUse: 'To use this in the word check, add "words_per_minute": {pace} to deck.json.',
  practicePaceUseUpdate: 'To use this in the word check, change "words_per_minute" in deck.json ' +
    'from {set} to {pace}.',
  practicePaceUseDone: 'The deck already sets "words_per_minute": {pace} for the word check.',
  practiceRuns: 'Runs this sitting', practiceRun: 'Run {n}', practiceRowTotal: 'Total',
  practiceRowWaiting: 'Waiting', practiceRowBackup: 'Backup slides',
  practiceCopy: 'Copy summary as text', practiceCopied: 'Copied',
  practiceCopyFailed: 'Could not copy. Select the text below.',
  practiceSave: 'Save summary file', practiceClose: 'Close', practiceText: 'Summary as text',
  presenterTitle: 'Presenter', presenterNotes: 'Notes',
  presenterNoNotes: 'No notes for this slide.', presenterSmallerNotes: 'Smaller notes',
  presenterLargerNotes: 'Larger notes', presenterTimeLeft: 'Time left',
  presenterElapsed: 'Elapsed', presenterThisSection: 'This section', presenterLeft: 'left',
  presenterPlan: 'Plan {time}', presenterBehindMin: '{n} minutes behind',
  presenterBehindOneMin: '1 minute behind', presenterBehindSec: '{n} seconds behind',
  presenterBehindOneSec: '1 second behind', presenterPause: 'Pause',
  presenterResume: 'Resume', presenterReset: 'Reset', presenterNextPress: 'Next press',
  presenterNextSlide: 'Next slide', presenterEndTalk: 'End of the talk',
  presenterBack: 'Back', presenterNextButton: 'Next', presenterBlackScreen: 'Black screen',
  presenterHandover: 'Handover', presenterNextSpeaker: 'Next: {who}',
  presenterSlideOf: 'Slide {n} of {total}', presenterBackupOf: 'Backup {n} of {total}',
  presenterSectionTitle: 'Section title', presenterQaTitle: 'Questions and answers',
  presenterBackupTitle: 'Backup slides', presenterOptionalTitle: 'Optional slides',
  presenterProblemsTitle: 'Problems',
  presenterConnectionLost: 'Connection to the deck is lost. Close this window, open the ' +
    'deck, and press P to open a new presenter window.',
  presenterPopupBlocked: 'Allow pop-ups for this file, then press P again',
  showFinishAnim: 'finish the animation', showRevealAnswer: 'show the answer',
  showRevealResult: 'show the result', showEndTalk: 'end of the talk',
  showEndBackup: 'end of the backup slides', showSectionNext: 'section title: ',
  showStartBreak: 'start the break timer',
  presenterShort: 'Short version',
  presenterFull: 'Full version',
  presenterShortSaves: 'Leaves out: {n}. Saves: {time}.',
  presenterKeyElsewhere: 'This key works in the deck window.',
  presenterJump: 'Jump to a slide',
  readCopy: 'Reading copy',
  readContents: 'Contents',
  readShowSlides: 'Show as slides',
  readPage: 'Reading page',
  readChartData: 'Chart data',
  readNotes: 'Speaker notes',
  readBackup: 'Backup slides',
  readHandout: 'Handout with speaker notes',
  readAnswer: 'Answer',
  readVotes: 'Votes',
  readLabel: 'Label',
  readValue: 'Value',
  readSeries: 'Series',
  readTotal: 'Total',
  readTarget: 'Target',
  readMarker: 'Marker',
  readSlide: 'Slide {n}',
  readSlides: 'Slides',
  chartNoValue: 'no value',
  progress: 'Progress',
  voteMore: 'one more',
  voteFewer: 'one fewer',
  voteMost: 'Most votes',
  voteKeyHelp: 'Count hands',
  announceSlide: 'Slide {n} of {total}',
  announceSection: 'Section',
  announceBackup: 'Backup',
  quizPauseTime: 'Pause timer, {n} seconds left',
  quizResumeTime: 'Resume timer, {n} seconds left',
  quizTimeUp: 'Time is up',
  quizStopped: 'Timer stopped',
  quizPaused: 'Paused',
  helpSpace: 'Space',
  helpEnter: 'Enter',
  helpBackspace: 'Backspace',
  helpEsc: 'Esc',
  helpHome: 'Home',
  helpEnd: 'End',
  helpPageUp: 'PageUp',
  helpPageDown: 'PageDown',
  helpClick: 'Click',
  helpClock: 'Pause or resume the quiz clock',
  helpSlider: 'Move the chart slider',
  jumpCount: 'Slides that match: {n}',
  editShowNotes: 'Show speaker notes',
  editHideNotes: 'Hide speaker notes',
  editUndo: 'Undo',
  editRedo: 'Redo',
  editReset: 'Reset this slide',
  editSave: 'Save a new file',
  editClose: 'Close',
  editUnsaved: 'Unsaved changes',
  editLegend: 'A tag in a field means: "This number comes from ' +
      'the fact list". Click it to change that fact onc' +
      'e for every slide.',
  editChanges: 'Changes made',
  editNoChanges: 'No changes yet.',
  editFactTag: 'This number comes from the fact list',
  editFactTagValue: 'This number comes from the fact list: {value}',
  editFactTitle: 'Fact: {id}',
  editFactChange: 'Fact {id}: shown text changed to "{text}"',
  editSlideChange: '{slide}: {label} changed to "{text}"',
  editFactNoSlides: 'No slide uses it.',
  editFactHint: 'This number comes from the fact list.',
  editFactShow: 'Text on slides',
  editFactUsed: 'Used on',
  editWarning: 'This letter will show in a plain font: {letters}',
  editSaved: 'Saved {name}. Open the new file and press Space ' +
      'once.',
  editCancelled: 'Save cancelled.',
  editHtmlFile: 'HTML file',
  editTitle: 'Title',
  editSubtitle: 'Subtitle',
  editEvent: 'Event',
  editTopRight: 'Top right',
  editTopLeft: 'Top left',
  editName: 'Name {n}',
  editSpeaker: 'Speaker',
  editSource: 'Source',
  editText: 'Text',
  editSubline: 'Sub-line',
  editPointHead: 'Point {n}, heading',
  editPointText: 'Point {n}, text',
  editNumber: 'Number',
  editUnit: 'Unit',
  editSideA: 'First side',
  editSideB: 'Second side',
  editSideHead: '{side}, heading',
  editSideValue: '{side}, value',
  editSideUnit: '{side}, unit',
  editSideText: '{side}, text',
  editVerdict: 'Verdict',
  editCaption: 'Caption',
  editChartText: 'Chart text',
  editBarLabel: 'Bar {n}, label',
  editBarValue: 'Bar {n}, value',
  editSeriesName: 'Series {n}, name',
  editPointLabel: 'Series {n}, point {p}, label',
  editPointValue: 'Series {n}, point {p}, value',
  editXUnit: 'Horizontal unit',
  editKeyLabel: 'Key {n}, label',
  editTargetValue: 'Target line, value',
  editTargetLabel: 'Target line, label',
  editSliderLabel: 'Slider label',
  editSliderUnit: 'Slider unit',
  editQuestion: 'Question',
  editOptionLetter: 'Option {letter}',
  editOptionNumber: 'Option {n}',
  editExplanation: 'Explanation',
  editResultLine: 'Result line',
  editStepWhen: 'Step {n}, label',
  editStepHead: 'Step {n}, heading',
  editStepText: 'Step {n}, text',
  editPictureText: 'Text under the picture',
  editPictureAlt: 'Picture description',
  editQuote: 'Quote',
  editWho: 'Who',
  editRole: 'Role',
  editMinutes: 'Minutes',
  editCode: 'Code',
  editCalloutText: 'Callout {n}, text',
  editColumn: 'Column {n}',
  editRowColumn: 'Row {r}, column {c}',
  readQuote: 'Quote',
  readPicture: 'Picture',
  readSection: 'Section',
  readX: 'x',
}, D.words || {});

const wordFill = (text, vars) => String(text == null ? '' : text)
  .replace(/\{(\w+)\}/g, (m, k) => vars && vars[k] != null ? String(vars[k]) : m);
const focusSlideHeading = slideEl => {
  if (!slideEl) return false;
  const head = $('[data-slide-heading], h1, h2, h3, [data-fit], .say', slideEl) || slideEl;
  if (!head.hasAttribute('tabindex')) head.setAttribute('tabindex', '-1');
  try { head.focus({preventScroll: true}); } catch (_) {}
  return document.activeElement === head;
};

const esc = s => String(s ?? '').replace(/[&<>"]/g,
  c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
const pctWrap = html => html.replace(/٪/g, '<i class="ar-pct">٪</i>');

/* Plain numbers get the locale's grouping from 10,000; shown text stays as written. */
const groupPlain = value => typeof value === 'number' && Number.isFinite(value) &&
  Math.abs(value) >= 10000 ? formatNumber(value, {}) : String(value ?? '');
const factShow = fact => fact.show != null
  ? String(fact.show) : groupPlain(fact.value);

/* text: {{id}} pulls a value from facts.json, **bold** is allowed, \n breaks a line */
const fillWith = (s, show) => typeof s === 'number'
  ? groupPlain(s)
  : String(s ?? '').replace(/\{\{([\w-]+)\}\}/g, (m, key) => F[key] ? show(F[key]) : m);
const fill = s => fillWith(s, factShow);
const fillRaw = s => fillWith(s, fact => String(fact.show ?? fact.value ?? ''));
const txPlain = s => esc(fill(s))
  .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
  .replace(/\n/g, '<br>');
const tx = s => pctWrap(txPlain(s));
/* a value that is one whole fact can travel to the next slide that shows the same fact */
/* one sentence as one piece, so a flex bar keeps the spaces around bold and hyphenated words */
const run1 = s => {
  const text = tx(s || '');
  return text && `<span class="run">${text}</span>`;
};
const factMorph = s => {
  const key = String(s ?? '').match(/^\s*\{\{([\w-]+)\}\}\s*$/);
  return key ? ` data-morph="fact ${esc(key[1])}"` : '';
};
const plain = s => fill(s).replace(/\*\*/g, '').replace(/\n/g, ' ');

const icon = name => IC[name]
  ? `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" ` +
    `stroke-width="${ST.stroke || 2}" stroke-linecap="${ST.cap || 'round'}" ` +
    `stroke-linejoin="${ST.cap === 'butt' ? 'miter' : 'round'}" aria-hidden="true">${IC[name]}</svg>`
  : '';
