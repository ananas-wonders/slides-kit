#!/usr/bin/env python3
"""Tests for scripts/kit/schema.py (lane w1-schema)."""
import copy
import importlib.util
import json
import math
import random
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    'kit_schema', ROOT / 'scripts' / 'kit' / 'schema.py')
schema = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(schema)


def good_deck():
    return {
        'title': 'A talk',
        'style': 'bureau',
        'sections': [
            {
                'title': 'First',
                'speaker': 'Alex',
                'short': 'One',
                'handover_line': 'Over to Sam.',
                'slides': [
                    {'id': 'cover', 'type': 'cover', 'notes': 'Hello.'},
                    {
                        'id': 'why',
                        'type': 'points',
                        'title': 'Reasons',
                        'items': [
                            {'icon': 'check', 'head': 'One', 'text': 'First.'},
                            {'icon': 'user', 'head': 'Two', 'text': 'Second.'},
                        ],
                        'notes': 'Say it.',
                    },
                ],
            },
            {
                'title': 'Second',
                'slides': [
                    {'id': 'end', 'type': 'thanks', 'title': 'Thanks',
                     'notes': 'Bye.'},
                ],
            },
        ],
    }


def deck_with_slide(slide):
    deck = good_deck()
    deck['sections'][0]['slides'].append(slide)
    return deck


def deck_with_ref(key):
    deck = good_deck()
    deck['sections'][1]['slides'].insert(0, {
        'id': 'ref',
        'type': 'statement',
        'text': 'Value {{' + key + '}}',
        'notes': 'Say it.',
    })
    return deck


def musts(findings):
    return [f for f in findings if f['level'] == 'must']


def shoulds(findings):
    return [f for f in findings if f['level'] == 'should']


def find_path(findings, path_suffix):
    for finding in findings:
        if finding['path'].endswith(path_suffix):
            return finding
    return None


def chart_slide(data=None, series=None, **extra):
    slide = {'id': 'c', 'type': 'chart', 'title': 'Chart', 'notes': 'Say it.'}
    if data is not None:
        slide['data'] = data
    if series is not None:
        slide['series'] = series
    slide.update(extra)
    return slide


class SchemaTest(unittest.TestCase):
    def test_base_deck_is_clean(self):
        self.assertEqual(musts(schema.validate(good_deck(), {})), [])
        self.assertEqual(schema.validate(good_deck(), {}), [])

    def test_examples_have_no_must(self):
        for folder in sorted((ROOT / 'examples').iterdir()):
            if not folder.is_dir():
                continue
            deck = json.loads((folder / 'deck.json').read_text(encoding='utf-8'))
            facts = json.loads((folder / 'facts.json').read_text(encoding='utf-8'))
            findings = schema.validate(deck, facts)
            self.assertEqual(musts(findings), [], f'{folder.name}: {musts(findings)}')

    def test_unknown_fields_get_spelling_suggestion(self):
        deck = good_deck()
        deck['stlye'] = 'bureau'
        found = schema.validate(deck, {})
        hit = find_path(found, 'stlye')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        self.assertIn('style', hit['problem'] + ' ' + hit['fix'])

        deck = good_deck()
        deck['sections'][0]['speeker'] = 'Sam'
        hit = find_path(schema.validate(deck, {}), 'speeker')
        self.assertIsNotNone(hit)
        self.assertIn('speaker', hit['problem'] + ' ' + hit['fix'])

        deck = good_deck()
        deck['sections'][0]['slides'][1]['items'][0]['haed'] = 'x'
        hit = find_path(schema.validate(deck, {}), 'haed')
        self.assertIsNotNone(hit)
        self.assertIn('head', hit['problem'] + ' ' + hit['fix'])

        deck = good_deck()
        deck['words'] = {'nexxt': 'Next'}
        hit = find_path(schema.validate(deck, {}), 'nexxt')
        self.assertIsNotNone(hit)
        self.assertIn('next', hit['problem'] + ' ' + hit['fix'])

    def test_missing_fields(self):
        deck = good_deck()
        del deck['title']
        self.assertEqual(find_path(schema.validate(deck, {}), 'title')['level'],
                         'must')
        deck = good_deck()
        del deck['sections'][0]['title']
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].title'))
        deck = good_deck()
        del deck['sections'][0]['slides']
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides'))
        deck = deck_with_slide({'id': 's', 'type': 'statement', 'notes': 'x'})
        hit = find_path(schema.validate(deck, {}), 'sections[0].slides[2].text')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        deck = deck_with_slide({'id': 'c', 'type': 'chart', 'title': 'T'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].data'))
        deck = deck_with_slide({'id': 'q', 'type': 'quiz', 'question': 'Q?',
                                'options': ['A', 'B'], 'answer': 0})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].why'))
        deck = deck_with_slide({'id': 'p', 'type': 'picture', 'title': 'P'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].art'))
        deck = deck_with_slide({'id': 'x', 'type': 'custom', 'title': 'X'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].html'))

    def test_wrong_types(self):
        deck = good_deck()
        deck['minutes'] = '10'
        hit = find_path(schema.validate(deck, {}), 'minutes')
        self.assertEqual(hit['level'], 'must')
        self.assertIn('number', hit['problem'])

        deck = deck_with_slide({
            'id': 'q', 'type': 'quiz', 'question': 'Q?',
            'options': ['A', 'B'], 'answer': True, 'why': 'Because.',
        })
        hit = find_path(schema.validate(deck, {}),
                        'sections[0].slides[2].answer')
        self.assertEqual(hit['level'], 'must')
        self.assertIn('whole number', hit['problem'])

        deck = good_deck()
        deck['sections'][0]['slides'][0]['pace'] = 'fast'
        self.assertIsNotNone(find_path(schema.validate(deck, {}), 'pace'))

        deck = good_deck()
        deck['sections'][0]['slides'][0]['lint_ok'] = '40'
        self.assertIsNotNone(find_path(schema.validate(deck, {}), 'lint_ok'))

        deck = good_deck()
        deck['sections'][0]['slides'][0]['lint_ok'] = ['40', 48]
        self.assertIsNotNone(find_path(schema.validate(deck, {}), 'lint_ok[1]'))

        deck = good_deck()
        deck['accent'] = 'red}</style><script>'
        hit = find_path(schema.validate(deck, {}), 'accent')
        self.assertEqual(hit['level'], 'must')

        deck = good_deck()
        deck['locale'] = 'not a locale!'
        self.assertIsNotNone(find_path(schema.validate(deck, {}), 'locale'))

        deck = good_deck()
        deck['sections'][0]['slides'][0]['lint_ok'] = ['40', '48']
        self.assertEqual(musts(schema.validate(deck, {})), [])

    def test_vote_option_without_head(self):
        deck = deck_with_slide({
            'id': 'vote',
            'type': 'vote',
            'title': 'Which?',
            'options': [{'art': 'x'}, 'One shared line'],
            'verdict': 'Most pick the short line.',
            'notes': 'Ask.',
        })
        found = schema.validate(deck, {})
        hit = find_path(found, 'sections[0].slides[2].options[0].head')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        self.assertEqual(hit['slide'], 'vote')
        self.assertIn('head', hit['problem'] + ' ' + hit['fix'])

        deck2 = good_deck()
        deck2['sections'][1]['slides'].extend([
            {'id': 'x1', 'type': 'thanks', 'notes': 'x'},
            deck['sections'][0]['slides'][2],
        ])
        hit2 = find_path(schema.validate(deck2, {}),
                         'sections[1].slides[2].options[0].head')
        self.assertIsNotNone(hit2)

    def test_facts_value_show_and_refs(self):
        deck = deck_with_ref('ghost')
        found = schema.validate(deck, {})
        hit = find_path(found, 'sections[1].slides[0].text')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        self.assertIn('ghost', hit['problem'])
        self.assertEqual(hit['slide'], 'ref')

        found = schema.validate(good_deck(), {
            'f': {'source': 'A report', 'status': 'checked'},
        })
        hit = find_path(found, 'facts.f')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        self.assertIn('value', hit['problem'])
        self.assertIn('show', hit['problem'])

        found = schema.validate(good_deck(), {
            'f': {'value': 0, 'show': '0', 'source': 'x', 'status': 'checked'},
        })
        self.assertEqual(musts(found), [])

    def test_fact_statuses(self):
        deck = deck_with_ref('f')
        for status in ('checked', 'given', 'sample', 'background'):
            facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                           'status': status}}
            self.assertEqual(musts(schema.validate(deck, facts)), [])
        for status in ('conflict', 'unchecked'):
            facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                           'status': status}}
            found = schema.validate(deck, facts)
            hit = find_path(found, 'facts.f.status')
            self.assertIsNotNone(hit)
            self.assertEqual(hit['level'], 'must')
            self.assertIn('settle', (hit['problem'] + ' ' + hit['fix']).lower())

        facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                       'status': 'guess'}}
        hit = find_path(schema.validate(deck, facts), 'facts.f.status')
        self.assertEqual(hit['level'], 'must')
        self.assertIn('guess', hit['problem'])

        facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                       'status': 'confirmed'}}
        found = schema.validate(deck, facts)
        self.assertEqual(musts(found), [])
        hit = find_path(found, 'facts.f.status')
        self.assertEqual(hit['level'], 'should')
        self.assertIn('checked', hit['problem'] + ' ' + hit['fix'])

        facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                       'status': 'assumption'}}
        found = schema.validate(deck, facts)
        self.assertEqual(musts(found), [])
        hit = find_path(found, 'facts.f.status')
        self.assertEqual(hit['level'], 'should')
        self.assertTrue('given' in hit['fix'] or 'sample' in hit['fix'])

        # Unused conflict is not a must (only a used one is).
        facts = {'f': {'value': 1, 'show': '1', 'source': 'x',
                       'status': 'conflict'}}
        self.assertEqual(musts(schema.validate(good_deck(), facts)), [])

    def test_series_points(self):
        bad_cases = [
            {'series': [{'name': 'A', 'points': []}]},
            {'series': [{'name': 'A', 'points': [[1, 2], [2]]}]},
            {'series': [{'name': 'A', 'points': [[1, 2], [1, 3]]}]},
            {'series': [{'name': 'A', 'points': [[1, float('nan')]]}]},
            {'series': [{'name': 'A', 'points': [['1', 2]]}]},
            {'series': [{'name': 'A'}]},
            {'data': []},
            {'data': [{'label': 'A', 'value': '88'}]},
            {'data': [{'label': 'A', 'value': float('inf')}]},
            {'data': [{'label': 'A', 'value': 1}],
             'series': [{'name': 'B', 'points': [[1, 2]]}]},
        ]
        for kwargs in bad_cases:
            deck = deck_with_slide(chart_slide(**kwargs))
            found = schema.validate(deck, {})
            self.assertTrue(musts(found), f'expected must for {kwargs}: {found}')

        good = chart_slide(series=[
            {'name': 'A', 'hi': True, 'points': [[2020, 4.1], [2021, 4.6]]},
            {'name': 'B', 'points': [[2020, 3.0], [2022, 5.0]]},
        ])
        self.assertEqual(musts(schema.validate(deck_with_slide(good), {})), [])

        many = chart_slide(series=[
            {'name': str(i), 'points': [[0, i]]} for i in range(5)
        ])
        found = schema.validate(deck_with_slide(many), {})
        self.assertTrue(shoulds(found))
        self.assertEqual(musts(found), [])

    def test_explore_rules(self):
        base = {
            'id': 'ex', 'type': 'explore', 'title': 'E', 'caption': 'C',
            'x': {'min': 0, 'max': 10, 'start': 0, 'end': 10, 'step': 1},
            'series': [{'name': 'A', 'expr': '2*x'}],
            'say': 'At {x} it is {a}.', 'notes': 'Try it.',
        }
        self.assertEqual(musts(schema.validate(deck_with_slide(base), {})), [])

        bad_x = copy.deepcopy(base)
        bad_x['x']['max'] = 0
        hit = find_path(schema.validate(deck_with_slide(bad_x), {}),
                        'sections[0].slides[2].x.max')
        self.assertIsNotNone(hit)

        bad_series = copy.deepcopy(base)
        bad_series['series'] = [{'name': 'A'}]
        self.assertTrue(musts(schema.validate(deck_with_slide(bad_series), {})))

        bad_dup = copy.deepcopy(base)
        bad_dup['series'] = [{'name': 'A', 'points': [[1, 2], [1, 3]]}]
        self.assertTrue(musts(schema.validate(deck_with_slide(bad_dup), {})))

        bad_step = copy.deepcopy(base)
        bad_step['x']['step'] = 0
        self.assertTrue(musts(schema.validate(deck_with_slide(bad_step), {})))

    def test_wrong_item_counts(self):
        for count in (1, 7):
            items = [{'head': str(i), 'text': 't'} for i in range(count)]
            deck = deck_with_slide({
                'id': 'p', 'type': 'points', 'title': 'P', 'items': items,
            })
            hit = find_path(schema.validate(deck, {}),
                            'sections[0].slides[2].items')
            self.assertIsNotNone(hit)
            self.assertIn('2 to 6', hit['problem'])

            deck = deck_with_slide({
                'id': 's', 'type': 'steps', 'title': 'S', 'items': items,
            })
            self.assertIsNotNone(find_path(schema.validate(deck, {}), 'items'))

        for count in (1, 5):
            options = ['A'] * count
            deck = deck_with_slide({
                'id': 'q', 'type': 'quiz', 'question': 'Q?',
                'options': options, 'answer': 0, 'why': 'W.',
            })
            hit = find_path(schema.validate(deck, {}), 'options')
            self.assertIsNotNone(hit)
            self.assertIn('2 to 4', hit['problem'])

            deck = deck_with_slide({
                'id': 'v', 'type': 'vote', 'title': 'V',
                'options': options, 'verdict': 'Done.',
            })
            self.assertIsNotNone(find_path(schema.validate(deck, {}), 'options'))

    def test_duplicate_and_bad_ids(self):
        deck = good_deck()
        deck['sections'][0]['slides'][1]['id'] = 'cover'
        hit = find_path(schema.validate(deck, {}),
                        'sections[0].slides[1].id')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')
        self.assertIn('share', hit['problem'])

        deck = good_deck()
        deck['backup'] = [{'id': 'cover', 'type': 'thanks', 'notes': 'x'}]
        hit = find_path(schema.validate(deck, {}), 'backup[0].id')
        self.assertIsNotNone(hit)
        self.assertEqual(hit['level'], 'must')

        # The engine accepts any id; awkward ids are a should, never a must.
        for odd_id in ('my slide', 'a/b', 'note', 'tl', 'stage', 's1', 's2', ''):
            deck = good_deck()
            deck['sections'][0]['slides'][0]['id'] = odd_id
            hit = find_path(schema.validate(deck, {}),
                            'sections[0].slides[0].id')
            self.assertIsNotNone(hit, odd_id)
            self.assertEqual(hit['level'], 'should', odd_id)
            self.assertEqual(musts(schema.validate(deck, {})), [], odd_id)

        for good_id in ('my-slide', 'slide_2', 's10x', 'notice'):
            deck = good_deck()
            deck['sections'][0]['slides'][0]['id'] = good_id
            self.assertEqual(schema.validate(deck, {}), [], good_id)

        deck = good_deck()
        deck['sections'][0]['slides'][0]['id'] = 7
        hit = find_path(schema.validate(deck, {}),
                        'sections[0].slides[0].id')
        self.assertEqual(hit['level'], 'must')

    def test_icons_styles_languages_dir(self):
        deck = good_deck()
        deck['sections'][0]['slides'][1]['items'][0]['icon'] = 'unicorn'
        hit = find_path(schema.validate(deck, {}), 'items[0].icon')
        self.assertEqual(hit['level'], 'must')
        self.assertIn('unicorn', hit['problem'])

        deck = good_deck()
        deck['style'] = 'bureu'
        hit = find_path(schema.validate(deck, {}), 'style')
        self.assertEqual(hit['level'], 'must')
        self.assertIn('bureau', hit['problem'] + ' ' + hit['fix'])

        for bad_lang in ('xx', 'klingon', 'zz-ZZ'):
            deck = good_deck()
            deck['lang'] = bad_lang
            hit = find_path(schema.validate(deck, {}), 'lang')
            self.assertIsNotNone(hit, bad_lang)
            self.assertEqual(hit['level'], 'must')

        deck = good_deck()
        deck['dir'] = 'up'
        hit = find_path(schema.validate(deck, {}), 'dir')
        self.assertEqual(hit['level'], 'must')

        for rtl in ('ar', 'ar-EG'):
            deck = good_deck()
            deck['lang'] = rtl
            self.assertEqual(musts(schema.validate(deck, {})), [], rtl)
            deck['dir'] = 'rtl'
            self.assertEqual(musts(schema.validate(deck, {})), [], rtl)
        for rtl in ('he', 'fa', 'ur'):
            deck = good_deck()
            deck['lang'] = rtl
            hit = find_path(schema.validate(deck, {}), 'dir')
            self.assertIsNotNone(hit, rtl)
            self.assertEqual(hit['level'], 'must')
            self.assertIn('rtl', hit['fix'])
            deck['dir'] = 'rtl'
            self.assertEqual(musts(schema.validate(deck, {})), [], rtl)

        deck = good_deck()
        deck['lang'] = 'ar'
        deck['dir'] = 'ltr'
        self.assertTrue(musts(schema.validate(deck, {})))

        deck = good_deck()
        deck['lang'] = 'fr'
        self.assertEqual(musts(schema.validate(deck, {})), [])

    def test_non_finite_numbers_everywhere(self):
        cases = [
            lambda d: d.update(minutes=float('nan')),
            lambda d: d.update(accent='#fff'),
            lambda d: d['sections'][0]['slides'][0].update(lint_ok=['40']),
            lambda d: d['sections'][0]['slides'].append(
                {'id': 'q', 'type': 'quiz', 'question': 'Q?', 'options': ['A', 'B'],
                 'answer': 0, 'why': 'W.', 'seconds': float('inf')}),
            lambda d: d['sections'][0]['slides'].append(
                chart_slide(data=[{'label': 'A', 'value': float('nan')}])),
            lambda d: d['sections'][0]['slides'].append(
                {'id': 'p', 'type': 'picture', 'title': 'P', 'art': 5}),
        ]
        for make in cases:
            deck = good_deck()
            make(deck)
            found = schema.validate(deck, {})
            self.assertIsInstance(found, list)
        deck = good_deck()
        deck['minutes'] = float('nan')
        self.assertTrue(any(f['level'] == 'must' for f in schema.validate(deck, {})))
        facts = {'f': {'value': float('nan'), 'show': '1', 'status': 'checked'}}
        self.assertTrue(musts(schema.validate(good_deck(), facts)))

    def test_x_fields_always_allowed(self):
        deck = good_deck()
        deck['x_note'] = 'private'
        deck['sections'][0]['x_note'] = {'any': [1, 2]}
        slide = deck['sections'][0]['slides'][1]
        slide['x_note'] = 7
        slide['items'][0]['x_note'] = True
        deck['qa'] = [{'q': 'Q?', 'a': 'A.', 'x_note': 1}]
        deck['words'] = {'next': 'Go', 'x_note': 'private'}
        deck['backup'] = [{'id': 'b', 'type': 'vote', 'title': 'B',
                           'options': [{'head': 'A', 'x_note': 1}, 'B'],
                           'verdict': 'V.', 'x_note': 2}]
        facts = {
            'f': {'value': 1, 'show': '1', 'status': 'checked', 'x_note': [1]},
            'x_private': 'anything',
        }
        self.assertEqual(musts(schema.validate(deck, facts)), [])

    def test_schema_files_are_current(self):
        deck_file = ROOT / 'schema' / 'deck.schema.json'
        facts_file = ROOT / 'schema' / 'facts.schema.json'
        deck_text = deck_file.read_text(encoding='utf-8')
        facts_text = facts_file.read_text(encoding='utf-8')
        self.assertEqual(deck_text, schema.schema_text(schema.deck_schema()))
        self.assertEqual(facts_text, schema.schema_text(schema.facts_schema()))
        deck_schema = json.loads(deck_text)
        facts_schema = json.loads(facts_text)
        self.assertEqual(deck_schema['$schema'],
                         'https://json-schema.org/draft/2020-12/schema')
        self.assertEqual(facts_schema['$schema'],
                         'https://json-schema.org/draft/2020-12/schema')
        names = {v['title'] for v in deck_schema['$defs']['slide']['oneOf']}
        for slide_type in schema.SLIDE_TYPES:
            self.assertIn(f'{slide_type} slide', names)
        status = facts_schema['additionalProperties']['properties']['status']
        self.assertEqual(set(status['enum']), set(schema.STATUSES))

    def test_validate_output_shape(self):
        deck = good_deck()
        deck['stlye'] = 'bureau'
        deck['minutes'] = '10'
        found = schema.validate(deck, {'f': {'source': 'x', 'status': 'guess'}})
        self.assertTrue(found)
        for finding in found:
            self.assertEqual(set(finding),
                             {'level', 'slide', 'path', 'problem', 'fix'})
            self.assertIn(finding['level'], ('must', 'should'))
            for key in ('slide', 'path', 'problem', 'fix'):
                self.assertIsInstance(finding[key], str)
            self.assertTrue(finding['problem'])
            self.assertTrue(finding['fix'])


def _sec_id(index):
    return f'x{index}-'


def _random_json(rng, depth=0):
    choices = ['none', 'bool', 'int', 'float', 'str', 'list', 'dict']
    if depth >= 3:
        choices = choices[:5]
    kind = rng.choice(choices)
    if kind == 'none':
        return None
    if kind == 'bool':
        return rng.choice([True, False])
    if kind == 'int':
        return rng.choice([0, 1, -1, 42, 1000])
    if kind == 'float':
        return rng.choice([0.0, -1.5, 3.14, float('nan'), float('inf'),
                           float('-inf')])
    if kind == 'str':
        return rng.choice(['', 'x', '10', '{{fact}}', 'my slide', 'a/b',
                           'note', 's1', 'en', 'ar', '\u2014'])
    if kind == 'list':
        return [_random_json(rng, depth + 1) for _ in range(rng.randint(0, 3))]
    keys = ['title', 'type', 'id', 'style', 'lang', 'dir', 'minutes',
            'sections', 'slides', 'options', 'items', 'series', 'points',
            'value', 'show', 'status', 'head', 'x_note', 'stlye', 'vote',
            'points', 'chart', 'quiz', 'statement']
    return {
        rng.choice(keys): _random_json(rng, depth + 1)
        for _ in range(rng.randint(0, 4))
    }


class FuzzTest(unittest.TestCase):
    def check_findings(self, findings):
        self.assertIsInstance(findings, list)
        for finding in findings:
            self.assertIsInstance(finding, dict)
            self.assertEqual(set(finding),
                             {'level', 'slide', 'path', 'problem', 'fix'})
            self.assertIn(finding['level'], ('must', 'should'))
            for key in ('slide', 'path', 'problem', 'fix'):
                self.assertIsInstance(finding[key], str)
            self.assertTrue(finding['problem'])
            self.assertTrue(finding['fix'])

    def test_fuzz_never_crashes(self):
        rng = random.Random(20261228)
        roots = [None, True, 0, 1.5, float('nan'), 'text', [], {}, [1, 2],
                 {'a': 1}, {'sections': [None, 1, 'x', {'slides': [None]}]}]
        for deck in roots:
            for facts in roots:
                self.check_findings(schema.validate(deck, facts))
        for _ in range(350):
            deck = _random_json(rng)
            facts = _random_json(rng)
            self.check_findings(schema.validate(deck, facts))

    def test_fuzz_structured_slides(self):
        rng = random.Random(7)
        base = good_deck()
        for _ in range(120):
            deck = copy.deepcopy(base)
            sec = rng.choice(deck['sections'])
            sec['slides'].append(_random_json(rng))
            if rng.random() < 0.5:
                slides = [s for s in deck['sections'][0]['slides']
                          if isinstance(s, dict)]
                slide = rng.choice(slides)
                for key in list(slide):
                    if rng.random() < 0.3:
                        slide[key] = _random_json(rng)
            self.check_findings(schema.validate(deck, _random_json(rng)))


class NewFieldsTest(unittest.TestCase):
    def test_new_deck_and_section_fields(self):
        deck = good_deck()
        deck.update({
            'notes_style': 'cues',
            'short_minutes': 4,
            'words_per_minute': 140,
            'lint_ok': ['40', '48'],
            'brand': {
                'accent': '#0A6E5C',
                'accent_text': '#07493D',
                'logo': 'images/logo.png',
                'logo_dark': 'images/logo-dark.png',
                'logo_alt': 'The shop logo',
                'logo_everywhere': True,
                'footer': 'Corner Shop',
            },
        })
        deck['sections'][0]['minutes'] = 2
        self.assertEqual(schema.validate(deck, {}), [])
        deck['brand'] = 'brand.json'
        self.assertEqual(schema.validate(deck, {}), [])
        deck['notes_style'] = 'rambling'
        hit = find_path(schema.validate(deck, {}), 'notes_style')
        self.assertEqual(hit['level'], 'must')
        deck['notes_style'] = 'cues'
        deck['short_minutes'] = 0
        self.assertEqual(find_path(schema.validate(deck, {}), 'short_minutes')['level'],
                         'must')
        deck['short_minutes'] = 4
        deck['words_per_minute'] = 'fast'
        self.assertEqual(find_path(schema.validate(deck, {}),
                                   'words_per_minute')['level'], 'must')
        deck['words_per_minute'] = 140
        deck['brand'] = {'accent': 'green'}
        self.assertEqual(find_path(schema.validate(deck, {}), 'brand.accent')['level'],
                         'must')
        deck['brand'] = ['not', 'a', 'brand']
        self.assertEqual(find_path(schema.validate(deck, {}), 'brand')['level'], 'must')
        deck['brand'] = None
        deck['lint_ok'] = '40'
        self.assertEqual(find_path(schema.validate(deck, {}), 'lint_ok')['level'], 'must')

    def test_new_slide_types(self):
        table = {
            'id': 't', 'type': 'table', 'title': 'Scores',
            'columns': ['Team', 'Points'],
            'rows': [['A', 27], ['B', '{{pts}}']],
            'hi': {'column': 1},
            'source': 'Log',
            'notes': 'Say it.',
        }
        deck = deck_with_slide(table)
        deck['sections'][0]['slides'].append({
            'id': 'q', 'type': 'quote', 'text': 'Less is more.',
            'who': 'Mies van der Rohe', 'role': 'Architect', 'notes': 'Read it.',
        })
        deck['sections'][0]['slides'].append({
            'id': 'b', 'type': 'break', 'title': 'Break', 'minutes': 5,
            'text': 'Stretch.', 'notes': 'Pause.',
        })
        deck['sections'][0]['slides'].append({
            'id': 'code', 'type': 'code', 'title': 'Code', 'language': 'python',
            'code': 'print(1)\nprint(2)', 'lines': [2], 'notes': 'Point at line 2.',
        })
        deck['sections'][0]['slides'].append({
            'id': 'co', 'type': 'callouts', 'title': 'Room',
            'image': 'images/shot.png', 'image_alt': 'A room', 'items': [
                {'x': 10, 'y': 20, 'text': 'Window'},
                {'x': 70, 'y': 60, 'text': 'Board'},
            ], 'notes': 'Point at the window.',
        })
        facts = {'pts': {'value': 27, 'show': '27', 'source': 'x', 'status': 'checked'}}
        self.assertEqual([f for f in schema.validate(deck, facts) if f['slide'] == 't'], [])
        for sid in ('q', 'b', 'code', 'co'):
            self.assertEqual([f for f in schema.validate(deck, facts) if f['slide'] == sid],
                             [], sid)

    def test_table_rules(self):
        base = {
            'id': 't', 'type': 'table', 'title': 'T',
            'columns': ['A', 'B'], 'rows': [['1', '2']], 'notes': 'Say it.',
        }
        deck = deck_with_slide(dict(base, rows=[['1']], ))
        hit = find_path(schema.validate(deck, {}), 'rows[0]')
        self.assertEqual(hit['level'], 'must')
        deck = deck_with_slide(dict(base, hi={'row': 0, 'column': 1}))
        self.assertEqual(find_path(schema.validate(deck, {}), '.hi')['level'], 'must')
        deck = deck_with_slide(dict(base, hi={'row': 5}))
        self.assertEqual(find_path(schema.validate(deck, {}), '.hi.row')['level'], 'must')
        deck = deck_with_slide(dict(base, hi={'column': 4}))
        self.assertEqual(find_path(schema.validate(deck, {}),
                                   '.hi.column')['level'], 'must')
        deck = deck_with_slide(dict(base, columns=['a', 'b', 'c', 'd', 'e', 'f', 'g']))
        self.assertEqual(find_path(schema.validate(deck, {}), '.columns')['level'], 'must')
        nine = [[str(i), str(i)] for i in range(9)]
        deck = deck_with_slide(dict(base, rows=nine))
        self.assertEqual(find_path(schema.validate(deck, {}), '.rows')['level'], 'must')

    def test_quote_and_picture_rules(self):
        deck = deck_with_slide({'id': 'q', 'type': 'quote', 'who': 'Someone',
                                'notes': 'Say it.'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].text'))
        deck = deck_with_slide({'id': 'q', 'type': 'quote', 'text': 'Words',
                                'notes': 'Say it.'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}),
                                       'sections[0].slides[2].who'))
        deck = deck_with_slide({'id': 'q', 'type': 'quote',
                                'text': 'Words', 'who': 'Name', 'who_extra': 1})
        self.assertEqual(find_path(schema.validate(deck, {}), 'who_extra')['level'],
                         'must')

        deck = deck_with_slide({'id': 'p', 'type': 'picture', 'title': 'P',
                                'image': 'images/p.png', 'notes': 'Say it.'})
        self.assertIsNotNone(find_path(schema.validate(deck, {}), '.image_alt'))
        deck['sections'][0]['slides'][2]['image_alt'] = 'A picture'
        self.assertEqual(musts(schema.validate(deck, {})), [])

    def test_break_code_and_callouts_rules(self):
        deck = deck_with_slide({'id': 'b', 'type': 'break', 'title': 'B',
                                'minutes': 0, 'text': 'Wait', 'notes': 'Say it.'})
        self.assertEqual(find_path(schema.validate(deck, {}), '.minutes')['level'],
                         'must')
        deck = deck_with_slide({'id': 'b', 'type': 'break', 'minutes': 90,
                                'notes': 'Say it.'})
        found = schema.validate(deck, {})
        self.assertEqual(find_path(found, '.minutes')['level'], 'should')
        self.assertEqual(find_path(found, '.text')['level'], 'should')

        deck = deck_with_slide({'id': 'c', 'type': 'code', 'code': 'one\ntwo',
                                'lines': [3], 'notes': 'Say it.'})
        self.assertEqual(find_path(schema.validate(deck, {}), '.lines[0]')['level'],
                         'must')
        deck = deck_with_slide({'id': 'c', 'type': 'code',
                                'code': 'x' * 90 + '\n' + '\n'.join(['y'] * 15),
                                'lines': [1, 2, 3, 4], 'notes': 'Say it.'})
        found = schema.validate(deck, {})
        self.assertTrue(any(f['level'] == 'should' and f['path'].endswith('.code')
                            for f in found))
        self.assertTrue(any(f['level'] == 'should' and f['path'].endswith('.lines')
                            for f in found))

        deck = deck_with_slide({'id': 'o', 'type': 'callouts', 'image': 'images/x.png',
                                'image_alt': 'X', 'items': [], 'notes': 'Say it.'})
        self.assertEqual(find_path(schema.validate(deck, {}), '.items')['level'], 'must')
        deck = deck_with_slide({'id': 'o', 'type': 'callouts', 'image': 'images/x.png',
                                'image_alt': 'X', 'items': [
                                    {'x': 120, 'y': 50, 'text': 'A'}],
                                'notes': 'Say it.'})
        self.assertEqual(find_path(schema.validate(deck, {}),
                                   '.items[0].x')['level'], 'must')

    def test_chart_new_fields(self):
        single = chart_slide(data=[
            {'label': 'A', 'value': '{{v}}', 'show': '27'},
            {'label': 'B', 'value': 12.79, 'show': '13'},
        ], target={'value': '{{v}}', 'label': 'Goal'})
        deck = deck_with_slide(single)
        facts = {'v': {'value': 27, 'show': '27', 'source': 'x', 'status': 'checked'}}
        self.assertEqual([f for f in schema.validate(deck, facts) if f['slide'] == 'c'],
                         [])

        multi = chart_slide(data=[
            {'label': 'A', 'values': [1, 2]},
            {'label': 'B', 'values': {'One': 3, 'Two': 4}},
        ], group=True, keys=['One', 'Two'])
        self.assertEqual([f for f in schema.validate(deck_with_slide(multi), {})
                          if f['slide'] == 'c'], [])
        missing = chart_slide(data=[{'label': 'A', 'values': [1, 2]}], stack=True)
        found = schema.validate(deck_with_slide(missing), {})
        self.assertTrue(any('keys' in f['path'] and f['level'] == 'must'
                            for f in found))
        missing_vals = chart_slide(data=[{'label': 'A', 'value': 1}], stack=True,
                                   keys=['One'])
        found = schema.validate(deck_with_slide(missing_vals), {})
        self.assertTrue(any(f['path'].endswith('data[0].values')
                            and f['level'] == 'must' for f in found))
        too_many = chart_slide(data=[{'label': 'A', 'values': [1, 2, 3, 4, 5]}],
                               stack=True, keys=['a', 'b', 'c', 'd', 'e'])
        found = schema.validate(deck_with_slide(too_many), {})
        self.assertTrue(any(f['path'] == 'sections[0].slides[2].keys'
                            and f['level'] == 'must' for f in found))

    def test_explore_let_and_fact_calc(self):
        ex = {
            'id': 'ex', 'type': 'explore', 'title': 'E', 'x': {'min': 0, 'max': 10},
            'series': [{'name': 'A', 'let': {'r': 'x/100'}, 'expr': '3*r',
                        'unit': 'min'}],
            'say': 'At {x} it is {a}.', 'notes': 'Try it.',
        }
        self.assertEqual([f for f in schema.validate(deck_with_slide(ex), {})
                          if f['slide'] == 'ex'], [])
        ex['series'][0]['let'] = {'r': 5}
        self.assertTrue(musts(schema.validate(deck_with_slide(ex), {})))

        facts = {'v': {'value': 27, 'show': '27', 'source': 'x',
                       'status': 'checked', 'calc': '3 * {{v}}'}}
        self.assertEqual(musts(schema.validate(good_deck(), facts)), [])
        facts['v']['calc'] = 5
        self.assertEqual(find_path(schema.validate(good_deck(), facts),
                                   'facts.v.calc')['level'], 'must')

    def test_words_break_practice_and_localised_keys(self):
        deck = good_deck()
        deck['words'] = {
            'next': 'Go', 'keyBack': 'Back', 'breakStart': 'Begin',
            'breakPause': 'Hold', 'breakResume': 'Go on', 'breakAgain': 'Restart',
            'breakPlus': '+1', 'breakReady': 'Ready', 'breakRunning': 'Left',
            'breakPaused': 'Paused', 'breakDone': 'Done', 'breakTime': 'Time',
            'practice': 'Practice', 'practiceTotal': 'Total {time}',
            'presenterNotes': 'Notes', 'presenterNextPress': 'Next',
            'presenterSlideOf': '{n} / {total}',
        }
        self.assertEqual(schema.validate(deck, {}), [])


class SectionCount(unittest.TestCase):
    def levels(self, count):
        section = {'title': 'A', 'slides': [{'id': 'c', 'type': 'cover', 'notes': 'n'}]}
        sections = [dict(section, slides=[dict(section['slides'][0], id=f'c-{i}')]) for i in range(count)]
        found = schema.validate({'title': 'T', 'sections': sections}, {})
        return [f['level'] for f in found if f['path'] == 'sections']

    def test_a_short_talk_may_have_one_section(self):
        self.assertEqual([self.levels(n) for n in (0, 1, 6, 7)], [['must'], [], [], ['should']])


if __name__ == '__main__':
    unittest.main()
