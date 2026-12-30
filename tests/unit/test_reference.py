#!/usr/bin/env python3
"""Tests for reference/deck.md: its examples validate and its field lists match the schema."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / 'reference' / 'deck.md'
DECK_SCHEMA = ROOT / 'schema' / 'deck.schema.json'
FACTS_SCHEMA = ROOT / 'schema' / 'facts.schema.json'

_SPEC = importlib.util.spec_from_file_location(
    'kit_schema', ROOT / 'scripts' / 'kit' / 'schema.py')
schema = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(schema)

BASE_DECK = {
    'title': 'Reference example',
    'sections': [{'title': 'Example', 'slides': [
        {'id': 'example', 'type': 'cover', 'title': 'Example'},
    ]}],
}


def doc_text():
    return DOC.read_text(encoding='utf-8')


def json_blocks(text=None):
    text = doc_text() if text is None else text
    return re.findall(r'```json\n(.*?)\n```', text, re.S)


def as_deck_and_facts(block):
    """Complete a block from the reference to a deck plus facts, by its shape."""
    if 'sections' in block:
        return block, {}
    if 'type' in block:
        deck = {
            'title': 'Example',
            'sections': [{'title': 'One', 'slides': [block]}],
        }
        return deck, {}
    if 'brand' in block:
        deck = dict(BASE_DECK)
        deck.update(block)
        return deck, {}
    return dict(BASE_DECK), block


def schema_field_names(doc):
    names = set()

    def walk(node, skip=False):
        if isinstance(node, dict):
            props = node.get('properties')
            if isinstance(props, dict):
                for key, value in props.items():
                    if not skip:
                        names.add(key)
                    walk(value, skip or key == 'words')
            for key, value in node.items():
                if key != 'properties':
                    walk(value, skip)
        elif isinstance(node, list):
            for item in node:
                walk(item, skip)

    walk(doc)
    return names


class ReferenceDeckTest(unittest.TestCase):
    def test_every_json_block_validates(self):
        blocks = json_blocks()
        self.assertGreaterEqual(len(blocks), 20)
        for i, text in enumerate(blocks):
            with self.subTest(block=i):
                block = json.loads(text)
                self.assertIsInstance(block, dict)
                deck, facts = as_deck_and_facts(block)
                findings = schema.validate(deck, facts)
                self.assertEqual(findings, [], f'block {i}:\n{text}')

    def test_every_slide_type_has_an_example(self):
        types = set()
        for text in json_blocks():
            block = json.loads(text)
            if isinstance(block.get('type'), str):
                types.add(block['type'])
        self.assertEqual(types, set(schema.SLIDE_TYPES))

    def test_schema_fields_are_documented(self):
        names = schema_field_names(json.loads(DECK_SCHEMA.read_text(encoding='utf-8')))
        names |= schema_field_names(json.loads(FACTS_SCHEMA.read_text(encoding='utf-8')))
        self.assertGreater(len(names), 100)
        text = doc_text()
        prose = re.sub(r'```.*?```', ' ', text, flags=re.S)
        missing = [
            name for name in sorted(names)
            if not re.search(r'(?<![A-Za-z0-9_])' + re.escape(name) + r'(?![A-Za-z0-9_])',
                             prose)
        ]
        self.assertEqual(missing, [], 'fields missing from reference/deck.md')

    def test_table_fields_exist_in_schema(self):
        names = schema_field_names(json.loads(DECK_SCHEMA.read_text(encoding='utf-8')))
        names |= schema_field_names(json.loads(FACTS_SCHEMA.read_text(encoding='utf-8')))
        tables = 0
        for block in re.findall(r'(?:^\|.*\n)+', doc_text(), re.M):
            rows = [line for line in block.splitlines() if line.startswith('|')]
            if len(rows) < 3:
                continue
            tables += 1
            for row in rows[2:]:
                first = row.split('|')[1]
                for token in re.findall(r'`([^`]+)`', first):
                    self.assertIn(token, names, f'table field {token!r} is not in the schema')
        self.assertGreaterEqual(tables, 5)


class SkillHeaderTests(unittest.TestCase):
    def test_header_is_valid_yaml_for_strict_readers(self):
        block = (ROOT / 'SKILL.md').read_text(encoding='utf-8').split('---')[1]
        for line in block.strip().splitlines():
            key, _, value = line.partition(': ')
            self.assertRegex(key, r'^[a-z-]+$')
            quoted = value.startswith('"') and value.endswith('"') and '"' not in value[1:-1]
            self.assertTrue(quoted or not (': ' in value or ' #' in value), key)


if __name__ == '__main__':
    unittest.main()
