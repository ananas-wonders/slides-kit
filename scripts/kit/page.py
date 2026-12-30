"""Put the offline HTML page together."""
import base64
import html
import json
import re
import sys
from pathlib import Path

from . import brand as brand_module
from . import images as images_module
from . import languages, timing
from .errors import KitError, display, need_folder, read_json, read_text, write_text
from .fonts import NEUTRAL_FAMILIES, font_css, neutral_css
from .minify import filter_css, minify_css, minify_js
from .notes import notes_md, notes_title_prefixes
from .schema import validate
from .source import source_json

KIT = Path(__file__).resolve().parent.parent.parent
VERSION = (KIT / 'VERSION').read_text(encoding='utf-8').strip()
STYLES = sorted(p.parent.name for p in KIT.glob('styles/*/style.css'))
_LANG_RE = re.compile(r'^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$')
_FACT_RE = re.compile(r'\{\{([\w-]+)\}\}')

# ---------- engine ----------

_JS_TYPES = {
    '22-charts.js': ('chart',),
    '40-explore.js': ('explore',),
    '42-quiz.js': ('quiz',),
    '44-vote.js': ('vote',),
}
_CSS_TYPES = {
    '22-charts.css': ('chart',),
    '40-explore.css': ('explore',),
    '42-quiz.css': ('quiz',),
    '44-vote.css': ('vote',),
}
_MORE_TYPES = {'table', 'quote', 'break', 'code', 'callouts'}


def _deck_slides(deck):
    slides = []
    if isinstance(deck, dict):
        for section in deck.get('sections') or []:
            if isinstance(section, dict):
                for slide in section.get('slides') or []:
                    if isinstance(slide, dict):
                        slides.append(slide)
        for slide in deck.get('backup') or []:
            if isinstance(slide, dict):
                slides.append(slide)
    return slides


def _features(deck, brand=None):
    """Return which optional engine files the deck can use."""
    slides = _deck_slides(deck)
    types = {str(slide.get('type', 'custom')) for slide in slides}
    more = bool(types & _MORE_TYPES) or any(slide.get('image') for slide in slides)
    has_notes = any(isinstance(slide.get('notes'), str) and slide['notes'].strip()
                    for slide in slides)
    brand_used = isinstance(brand, dict) and bool(brand.get('logo') or brand.get('footer'))
    return {
        'types': types,
        'more': more,
        'notes': has_notes,
        'brand': brand_used,
    }


def _js_used(name, features):
    if name == '22-charts.js':
        return bool(features['types'] & {'chart', 'explore'})
    if name == '46-picture.js':
        return 'picture' in features['types'] or features['more']
    if name in _JS_TYPES:
        return any(kind in features['types'] for kind in _JS_TYPES[name])
    if name == '32-more-slides.js':
        return features['more']
    if name == '34-brand.js':
        return features['brand']
    if name == '92-edit.js':
        return features['notes']
    return True


def _css_used(name, features):
    if name == '22-charts.css':
        return bool(features['types'] & {'chart', 'explore'})
    if name in _CSS_TYPES:
        return any(kind in features['types'] for kind in _CSS_TYPES[name])
    if name == '60-types.css':
        return features['more']
    if name == '92-edit.css':
        return features['notes']
    return True


def engine_js(deck=None, readable=True, brand=None):
    """Join engine/src/*.js in name order inside one closure."""
    folder = KIT / 'engine' / 'src'
    files = sorted(p for p in folder.glob('*.js') if p.is_file()) if folder.is_dir() else []
    if not files:
        raise KitError(f'Engine files not found in {folder}.',
                       hint='The kit is incomplete; keep engine/src next to scripts/.')
    if deck is not None and not readable:
        features = _features(deck, brand)
        files = [p for p in files if _js_used(p.name, features)]
    parts = [p.read_text(encoding='utf-8') for p in files]
    if deck is not None and not readable and not any(p.name == '22-charts.js' for p in files):
        # The shared PART registry lives in the charts file; declare it here when left out.
        parts.insert(0, 'const PART = {};')
    joined = "(()=>{'use strict';\n" + '\n'.join(parts) + '\n})();'
    return joined if readable else minify_js(joined)


def engine_css(deck=None, style=None, readable=True, brand=None):
    """Join engine/css/*.css in name order."""
    folder = KIT / 'engine' / 'css'
    files = sorted(p for p in folder.glob('*.css') if p.is_file()) if folder.is_dir() else []
    if not files:
        raise KitError(f'Engine stylesheets not found in {folder}.',
                       hint='The kit is incomplete; keep engine/css next to scripts/.')
    if deck is not None and not readable:
        features = _features(deck, brand)
        files = [p for p in files if _css_used(p.name, features)]
    parts = []
    for path in files:
        parts.append(path.read_text(encoding='utf-8'))
        own = _style_part(style, path)
        if own.is_file():
            parts.append(own.read_text(encoding='utf-8'))
    text = '\n'.join(parts)
    if readable:
        return text
    return minify_css(filter_css(text, style))


def _style_part(style, engine_file):
    """A style's own rules for one engine file: 60-types.css goes with styles/<name>/types.css."""
    return KIT / 'styles' / (style or '-') / engine_file.name.split('-', 1)[1]


def used_icons(deck):
    """Return the icons the deck asks for, sorted by name."""
    icons = read_json(KIT / 'engine' / 'icons.json', 'Icons file')
    want = set(re.findall(r'"icon"\s*:\s*"([\w-]+)"', json.dumps(deck)))
    missing = want - set(icons)
    if missing:
        raise KitError('Unknown icons: ' + ', '.join(sorted(missing))
                       + '. Names are in engine/icons.json.')
    return {k: icons[k] for k in sorted(want)}


def refs_ok(deck, facts):
    """Check that every {{fact}} used by the deck exists in facts.json."""
    bad = sorted(set(re.findall(r'\{\{([\w-]+)\}\}', json.dumps(deck, ensure_ascii=False)))
                 - set(facts))
    if bad:
        raise KitError('These facts are used in deck.json but not in facts.json: '
                       + ', '.join(bad))


# ---------- brand colour ----------

def brand_css(accent, accent_text=None):
    """Return the #stage rule with the brand variables, or '' without an accent."""
    if accent is None or accent == '':
        return ''
    colours = brand_module.colours(accent, accent_text)
    pairs = ';'.join(f'{key}:{value}' for key, value in colours.items())
    return f'#stage{{{pairs}}}'


def _brand_warnings(*results):
    seen = []
    for result in results:
        for warning in getattr(result, 'warnings', ()) or ():
            if warning not in seen:
                seen.append(warning)
    for warning in seen:
        print(f'Warning: {warning}', file=sys.stderr)


def _resolve_brand(deck, folder):
    """Return (brand settings or None, brand_file, tint CSS)."""
    raw = deck.get('brand')
    brand_file = raw if isinstance(raw, str) else None
    resolved = brand_module.resolve(deck, folder)
    settings = resolved.get('brand') if isinstance(resolved, dict) else None
    accent = settings.get('accent') if isinstance(settings, dict) else None
    accent_text = settings.get('accent_text') if isinstance(settings, dict) else None
    colours = brand_module.colours(accent, accent_text, style=deck.get('style'))
    _brand_warnings(resolved, colours)
    if not colours:
        tint = ''
    else:
        pairs = ';'.join(f'{key}:{value}' for key, value in colours.items())
        tint = f'#stage{{{pairs}}}'
    return settings, brand_file, tint

# ---------- images ----------

def _prepare_assets(deck, facts, raw_js, raw_css, folder, brand):
    """Find every picture with kit.images, prepare each once, and return assets + report."""
    report = images_module.Report()
    refs = []
    for value, is_json in ((deck, True), (facts, True), (brand, True),
                           (raw_js, False), (raw_css, False)):
        if value in (None, '', {}):
            continue
        text = json.dumps(value, ensure_ascii=False) if is_json else value
        for ref in images_module.find_refs(text):
            if ref not in refs:
                refs.append(ref)
    assets = []
    prepared = {}
    for ref in sorted(refs):
        path = images_module.resolve(ref, folder)
        key = str(path.resolve())
        if key not in prepared:
            mime, clean, info = images_module.load(path)
            report.add(ref, path, mime, info)
            original = path.read_bytes()
            unchanged = (not info.get('removed') and not info.get('resized')
                         and not info.get('turned'))
            if unchanged and _bytes_match_mime(original, mime):
                clean = original
            payload = base64.b64encode(clean).decode('ascii')
            prepared[key] = f'data:{mime};base64,{payload}'
        assets.append({'path': ref, 'data': prepared[key]})
    return assets, report


def _bytes_match_mime(data, mime):
    head = data[:512]
    if mime == 'image/png':
        return head.startswith(b'\x89PNG\r\n\x1a\n')
    if mime == 'image/jpeg':
        return head.startswith(b'\xff\xd8\xff')
    if mime == 'image/gif':
        return head[:6] in (b'GIF87a', b'GIF89a')
    if mime == 'image/webp':
        return len(head) >= 12 and head[:4] == b'RIFF' and head[8:12] == b'WEBP'
    if mime == 'image/svg+xml':
        text = head.lstrip(b'\xef\xbb\xbf \t\r\n').lower()
        return text.startswith(b'<svg') or text.startswith(b'<?xml')
    if mime == 'image/avif':
        return len(head) >= 12 and head[4:8] == b'ftyp' and b'avif' in head[:32]
    if mime == 'image/bmp':
        return head.startswith(b'BM')
    if mime == 'image/x-icon':
        return head.startswith(b'\x00\x00\x01\x00')
    return False


def _print_image_report(report):
    if report is None:
        return
    if callable(getattr(report, 'text', None)):
        text = report.text()
        if text:
            print(text, file=sys.stderr)
        return
    summary = report.summary() if callable(getattr(report, 'summary', None)) else ''
    if summary:
        print(summary, file=sys.stderr)
    for warning in getattr(report, 'warnings', ()) or ():
        print(f'Warning: {warning}', file=sys.stderr)


# ---------- page values ----------

def _attr(value):
    return html.escape(str(value), quote=True)


def _json_for_script(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).replace('<', '\\u003c')


def _lang_value(deck):
    if 'lang' not in deck or deck.get('lang') is None:
        return 'en'
    value = deck['lang']
    if not isinstance(value, str) or not _LANG_RE.match(value):
        raise KitError(f'The deck "lang" is not a language code: {value!r}. '
                       'Write a language code like "en", "ar" or "de-DE".')
    return value


def _dir_value(deck):
    if 'dir' not in deck or deck.get('dir') is None:
        return 'ltr'
    value = deck['dir']
    if value not in ('ltr', 'rtl'):
        raise KitError(f'The deck "dir" must be "ltr" or "rtl", not {value!r}. '
                       'Write "ltr" for left to right or "rtl" for right to left.')
    return value


def _loose_fill(value, facts):
    text = str(value or '')

    def rep(match):
        fact = facts.get(match.group(1)) if isinstance(facts, dict) else None
        if isinstance(fact, dict):
            shown = fact.get('show')
            if shown is None:
                shown = fact.get('value')
            if shown is not None:
                return str(shown)
        return match.group(0)

    return _FACT_RE.sub(rep, text).replace('**', '')


def _finding_line(finding):
    path = finding.get('path', '') or 'deck'
    slide = finding.get('slide', '-')
    problem = str(finding.get('problem', '')).strip()
    fix = str(finding.get('fix', '')).strip()
    if path == 'style':
        match = re.match(r'There is no style "(.*)"\.', problem)
        if match:
            problem = f"Unknown style '{match.group(1)}'."
    if path in ('accent', 'accent_text'):
        match = re.match(r'"' + path + r'" must be a hex colour like "#0A6E5C", not "(.*)"\.',
                         problem)
        if match:
            problem = f'The deck "{path}" is not a colour: {match.group(1)!r}.'
            fix = 'Write a hex colour like "#0A6E5C".'
    where = f'slide "{slide}" ({path})' if slide and slide != '-' else path
    line = f'  - {display(where)}: {display(problem)}'
    if fix:
        line += ' ' + display(fix)
    return line


def format_must(findings):
    lines = [_finding_line(item) for item in findings[:8]]
    extra = len(findings) - len(lines)
    if extra > 0:
        lines.append(f'  - ... and {extra} more')
    count = len(findings)
    head = f'The deck has {count} problem{"s" if count != 1 else ""} to fix first:'
    return '\n'.join([head] + lines)


# ---------- licence notices ----------

def _one_line(text):
    return ' '.join(str(text).split())


def _comment_safe(text):
    return text.replace('--', '- -').replace('\r', '')


def _notices_comment(style):
    font_dir = KIT / 'styles' / style / 'fonts'
    copyrights = set()
    for path in sorted(font_dir.glob('*-LICENSE.txt')) if font_dir.is_dir() else []:
        text = path.read_text(encoding='utf-8', errors='replace')
        for line in text.splitlines():
            line = _one_line(line)
            if line.startswith('This Font Software'):
                break
            if line.startswith('Copyright'):
                copyrights.add(line)
    out = ['Font and icon licence notices for this file.']
    if copyrights:
        out.append('Fonts:')
        for line in sorted(copyrights):
            out.append('  ' + line)
        out.append('  This Font Software is licensed under the SIL Open Font License, '
                   'Version 1.1. https://openfontlicense.org/')
    icons_path = KIT / 'engine' / 'ICONS-LICENSE.txt'
    if icons_path.exists():
        lines = [_one_line(line) for line in
                 icons_path.read_text(encoding='utf-8', errors='replace').splitlines()]
        keep = []
        after_rule = False
        mit = False
        for line in lines:
            if line.strip() == '---':
                after_rule = True
                continue
            if not after_rule:
                if line:
                    keep.append(line)
                continue
            if line.startswith('The MIT License'):
                if not mit:
                    keep.append('Icons derived from the Feather project are under the MIT License:')
                mit = True
            if mit and line:
                keep.append(line)
        if keep:
            out.append('Icons:')
            for line in keep:
                out.append('  ' + line)
    body = _comment_safe('\n'.join(out))
    return '<!--\n' + body + '\n-->'


# ---------- page script ----------

_BOOT_JS = r"""
window.KIT={};window.KIT_ART={};window.KIT_PARTS={};window.KIT_ICONS=/*ICONS*/;
(function(){
  var neutral=/*FAMILIES*/;
  function neutralText(text){
    if(typeof text!=='string'||!text||!neutral)return text;
    var out=text;
    Object.keys(neutral).forEach(function(old){
      if(out.indexOf(old)>=0)out=out.split(old).join(neutral[old]);
    });
    return out;
  }
  var el=document.getElementById('deck-source');
  var source=JSON.parse(el.textContent);
  function clone(value){return JSON.parse(JSON.stringify(value));}
  window.KIT.source=function(){return clone(source);};
  var map={};
  (source.assets||[]).forEach(function(a){
    if(a&&typeof a.path==='string'&&typeof a.data==='string')map[a.path]=a.data;
  });
  function lookup(value){
    if(Object.prototype.hasOwnProperty.call(map,value))return map[value];
    if(value.indexOf('./')===0){
      var bare=value.slice(2);
      if(Object.prototype.hasOwnProperty.call(map,bare))return map[bare];
    }
    return undefined;
  }
  function swapMarkup(text){
    if(typeof text!=='string'||!text)return text;
    if(Object.keys(map).length===0)return text;
    var pattern=new RegExp(
      '(\\b(?:src|href|poster|data-src)\\s*=\\s*)(?:(["\\\'])(.*?)\\2|([^\\s>]+))'
      + '|(url\\(\\s*)(?:(["\\\'])(.*?)\\6|((?:[^()\\s]+|\\([^()\\s]*\\))+))(\\s*\\))','gi');
    return text.replace(pattern,
      function(all,pre,q,quoted,bare,upre,uq,uquoted,ubare,utail){
        var value=quoted!==undefined?quoted:(bare!==undefined?bare:
          (uquoted!==undefined?uquoted:ubare));
        if(!value)return all;
        var data=lookup(value);
        if(data===undefined)return all;
        if(upre!==undefined)return upre+(uq||'')+data+(uq||'')+(utail||'');
        return pre+(q||'')+data+(q||'');
      });
  }
  function swapQuoted(text){
    if(typeof text!=='string'||!text)return text;
    var out=text;
    Object.keys(map).forEach(function(path){
      ['"',"'"].forEach(function(quote){
        var needle=quote+path+quote;
        if(out.indexOf(needle)>=0)out=out.split(needle).join(quote+map[path]+quote);
      });
    });
    return out;
  }
  function swapValue(value,key){
    if(typeof value==='string'){
      if(key==='notes'||key==='source')return value;
      var exact=lookup(value);
      if(exact!==undefined)return exact;
      if(key==='html')return swapQuoted(swapMarkup(value));
      return swapMarkup(value);
    }
    if(Array.isArray(value))return value.map(function(item){return swapValue(item,key);});
    if(value&&typeof value==='object'){
      var out={};
      Object.keys(value).forEach(function(k){out[k]=swapValue(value[k],k);});
      return out;
    }
    return value;
  }
  var deck=swapValue(source.deck||{},'');
  if(source.plan)deck.plan=source.plan;
  if(!Array.isArray(deck.sections))deck.sections=[];
  var runtime={
    kit:source.kit,
    deck:deck,
    facts:source.facts||{},
    custom_js:neutralText(swapQuoted(swapMarkup(source.custom_js||''))),
    custom_css:neutralText(swapQuoted(swapMarkup(source.custom_css||'')))
  };
  if(source.brand){
    runtime.deck.brand=swapValue(source.brand,'brand');
    runtime.brand=runtime.deck.brand;
  }
  el.textContent=JSON.stringify(runtime);
  if(runtime.custom_css){
    var style=document.createElement('style');
    style.textContent=runtime.custom_css;
    document.head.appendChild(style);
  }
})();
"""

_CUSTOM_JS = r"""
(function(){
  var code='';
  try{code=JSON.parse(document.getElementById('deck-source').textContent).custom_js||'';}
  catch(error){}
  if(!code)return;
  var script=document.createElement('script');
  script.textContent='try{\n'+code+'\n}catch(error){\n'+
    'var k=window.KIT=window.KIT||{};'+
    'var p=k.problems=Array.isArray(k.problems)?k.problems:[];'+
    'var e=(error&&error.name&&error.name!=="Error"?error.name+": ":"")+'+
    '(error&&error.message?error.message:String(error));'+
    'p.push({slide:"-",index:-1,what:"custom.js",error:e});'+
    'setTimeout(function(){throw error;},0);'+
    '}';
  document.head.appendChild(script);
})();
"""


# ---------- output ownership ----------

def _plain_file(path, label):
    if path.is_symlink():
        raise KitError(f'{label} is a link, not a plain file: {path}',
                       hint='Copy the file itself into the deck folder.')


def _head_text(path, size=65536):
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as handle:
            return handle.read(size)
    except OSError as error:
        raise KitError(f'Could not read {path}: {error.strerror or error}') from None


def _check_output(out):
    if out.is_symlink():
        raise KitError(f'{out} is a link, not a plain file.',
                       hint='Remove the link or choose another output path with -o.')
    if out.exists():
        if out.is_dir():
            raise KitError(f'{out} is a folder, not a file.',
                           hint='Choose a file path with -o.')
        if '<meta name="generator" content="slides-kit ' not in _head_text(out):
            raise KitError(f'{out} already exists and was not made by slides-kit.',
                           hint='Choose another output path with -o, or move that file first.')


def _check_notes(notes, deck=None):
    if notes.is_symlink():
        raise KitError(f'{notes} is a link, not a plain file.',
                       hint='Remove the link or choose another output folder with -o.')
    if notes.exists():
        if notes.is_dir():
            raise KitError(f'{notes} is a folder, not a file.')
        try:
            with open(notes, 'r', encoding='utf-8', errors='replace') as handle:
                first = handle.readline()
        except OSError as error:
            raise KitError(f'Could not read {notes}: {error.strerror or error}') from None
        if not first.startswith(notes_title_prefixes(deck if isinstance(deck, dict) else {})):
            raise KitError(f'{notes} already exists and was not made by slides-kit.',
                           hint='Move that file first, or choose another output folder with -o.')


# ---------- build ----------

def build(folder, style=None, out=None, deck=None, force=False, readable=False):
    """Build one offline HTML file and its notes.md from a deck folder."""
    folder = need_folder(folder, 'Deck folder')
    deck_path = folder / 'deck.json'
    if deck is None:
        _plain_file(deck_path, 'Deck file')
        deck = read_json(deck_path, 'Deck file')
    facts_path = folder / 'facts.json'
    if facts_path.is_symlink() or facts_path.exists():
        _plain_file(facts_path, 'Facts file')
    facts = read_json(facts_path, 'Facts file') if facts_path.exists() else {}
    deck = languages.for_deck(deck)
    findings = validate(deck, facts)
    must = [item for item in findings if item.get('level') == 'must']
    should = [item for item in findings if item.get('level') == 'should']
    if should:
        print(f'{len(should)} should finding{"s" if len(should) != 1 else ""}.', file=sys.stderr)
    if must and not force:
        raise KitError(format_must(must),
                       hint='Fix these in deck.json or facts.json, or pass --force to build anyway.')
    if must and force:
        print(f'Building anyway: {len(must)} must finding{"s" if len(must) != 1 else ""} '
              'ignored (--force).', file=sys.stderr)
    if not isinstance(deck, dict):
        raise KitError('The deck file must hold a JSON object.', where=deck_path)
    if not isinstance(facts, dict):
        raise KitError('The facts file must hold a JSON object.', where=facts_path)
    style = style or (deck.get('style') if isinstance(deck.get('style'), str)
                      and deck.get('style') else 'bureau')
    if style not in STYLES:
        raise KitError(f"Unknown style '{style}'. Choose from: {', '.join(STYLES)}")
    lang = _lang_value(deck)
    direction = _dir_value(deck)
    deck = {**deck, 'style': style}
    title = _loose_fill(deck.get('title', ''), facts).replace('\r', ' ').replace('\n', ' ')

    def read_optional(name):
        path = folder / name
        if path.is_symlink() or path.exists():
            _plain_file(path, name)
        return read_text(path, name) if path.exists() else ''

    raw_js = read_optional('custom.js')
    raw_css = read_optional('custom.css')
    settings, brand_file, tint = _resolve_brand(deck, folder)
    assets, image_report = _prepare_assets(deck, facts, raw_js, raw_css, folder, settings)
    _print_image_report(image_report)
    source = source_json(deck, facts, raw_js, raw_css, VERSION,
                         brand=settings, brand_file=brand_file, assets=assets)
    plan_json = timing.page_plan(deck, facts)
    data = json.loads(source)
    data['plan'] = plan_json
    source = json.dumps(data, ensure_ascii=False,
                        separators=(',', ':')).replace('<', '\\u003c')
    icons_json = _json_for_script(used_icons(deck))

    out = Path(out) if out else folder / 'out' / f'{folder.resolve().name}-{style}.html'
    _check_output(out)
    notes_path = out.parent / 'notes.md'
    _check_notes(notes_path, deck)
    try:
        out.parent.mkdir(parents=True, exist_ok=True)
    except OSError as error:
        raise KitError(f'Could not create folder {out.parent}: {error.strerror or error}') from None

    style_dir = KIT / 'styles' / style
    neutral_json = json.dumps(NEUTRAL_FAMILIES, ensure_ascii=False, sort_keys=True)
    boot = (_BOOT_JS.replace('/*ICONS*/', icons_json)
            .replace('/*FAMILIES*/', neutral_json))
    if not readable:
        boot = minify_js(boot)
    engine_style = neutral_css(engine_css(deck, style, readable, settings))
    page_style = neutral_css(read_text(style_dir / 'style.css'))
    page_script = neutral_css(read_text(style_dir / 'style.js'))
    engine_code = engine_js(deck, readable, settings)
    if not readable:
        page_style = minify_css(filter_css(page_style, style))
        page_script = minify_js(page_script)
    page_html = (
        '<!DOCTYPE html>\n'
        f'<html lang="{_attr(lang)}" dir="{_attr(direction)}">'
        '<head><meta charset="utf-8"><meta name="viewport" '
        'content="width=device-width, initial-scale=1">'
        f'<title>{html.escape(title, quote=True)}</title>\n'
        f'<meta name="generator" content="slides-kit {_attr(VERSION)}, style {_attr(style)}">\n'
        f'{_notices_comment(style)}\n'
        f'<style>{font_css(style, source)}\n'
        f'{engine_style}\n'
        f'{page_style}\n'
        f'{tint}</style></head><body>\n'
        '<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>'
        '<filter id="glow" x="-30%" y="-30%" width="160%" height="160%">'
        '<feGaussianBlur stdDeviation="9" result="b"/><feMerge>'
        '<feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
        '</defs></svg>\n'
        f'<main id="stage" class="style-{_attr(style)}"></main>\n'
        f'<script type="application/json" id="deck-source">{source}</script>\n'
        f'<script>{boot}</script>\n'
        f'<script>{page_script}</script>\n'
        f'<script>{_CUSTOM_JS if readable else minify_js(_CUSTOM_JS)}</script>\n'
        f'<script>{engine_code}</script>\n'
        '</body></html>'
    )
    write_text(out, page_html)
    try:
        notes_text = notes_md(deck, facts)
    except (KeyError, TypeError, AttributeError, IndexError):
        notes_text = f'# Speaker notes: {_loose_fill(deck.get("title", ""), facts)}\n'
    write_text(notes_path, notes_text)
    return out
