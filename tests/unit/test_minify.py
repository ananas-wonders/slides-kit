"""Tests for the careful comment and whitespace remover in kit/minify.py."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))

from kit import minify  # noqa: E402


class MinifyJsTests(unittest.TestCase):
    def test_removes_comments_and_indentation(self):
        src = '  // one\n  const a = 1; /* two */\n    a++;\n'
        out = minify.minify_js(src)
        self.assertNotIn('one', out)
        self.assertNotIn('two', out)
        self.assertNotIn('  ', out)
        self.assertIn('const a=1;', out)
        self.assertIn('a++;', out)
        self.assertFalse(out.startswith('\n'))

    def test_keeps_strings_templates_and_regex_whole(self):
        src = (
            "const a = 'http://x // not a comment /* no */';\n"
            "const b = \"a /* b */ // c\";\n"
            "const c = `line 1\n  ${'/* keep */' + /a\\/b/.source}  line 2`;\n"
            "const r = /[a-z]{3}\\/x/gi.test('abc/x');\n"
        )
        out = minify.minify_js(src)
        self.assertIn("'http://x // not a comment /* no */'", out)
        self.assertIn('"a /* b */ // c"', out)
        self.assertIn("`line 1\n  ${'/* keep */' + /a\\/b/.source}  line 2`", out)
        self.assertIn('/[a-z]{3}\\/x/gi.test', out)

    def test_does_not_join_two_operators(self):
        out = minify.minify_js('const x = a + +b;\nconst y = c - -d;\n')
        self.assertIn('a+ +b', out)
        self.assertIn('c- -d', out)

    def test_keeps_newline_when_return_needs_it(self):
        out = minify.minify_js('function f() {\n  return\n  value;\n}\n')
        self.assertIn('return\nvalue', out)


class MinifyCssTests(unittest.TestCase):
    def test_filter_css_drops_other_styles_and_keeps_nested_rules(self):
        css = ('#stage.style-bureau .a { color: red; }\n'
               '#stage.style-stage .b { color: blue; }\n'
               '@media (max-width: 640px) {\n'
               '  #stage.style-bureau .c { gap: 4px; }\n'
               '  #stage.style-stage .d { gap: 8px; }\n'
               '}\n'
               '.plain { margin: 0; }\n')
        out = minify.filter_css(css, 'bureau')
        self.assertIn('.style-bureau .a', out)
        self.assertNotIn('.style-stage', out)
        self.assertIn('.style-bureau .c', out)
        self.assertIn('.plain', out)
        self.assertIn('@media (max-width: 640px)', out)

    def test_filter_css_keeps_rules_shared_by_several_styles(self):
        shared = (':is(#stage.style-bureau, #stage.style-stage) :is(.q, .r) { line-height: 1.5; }\n'
                  '#stage:not(.style-stage) .word { gap: 1px; }\n'
                  '.x:is(.a, :not(.b)), #stage.style-stage .y { gap: 2px; }\n')
        bureau, stage = minify.filter_css(shared, 'bureau'), minify.filter_css(shared, 'stage')
        editorial = minify.filter_css(shared, 'editorial')
        self.assertIn('line-height: 1.5', bureau)
        self.assertIn('line-height: 1.5', stage)
        self.assertNotIn('line-height: 1.5', editorial)
        self.assertIn('.word', bureau)
        self.assertNotIn('.word', stage)
        self.assertIn('.x:is(.a, :not(.b))', bureau)
        self.assertNotIn('.y', bureau)
        self.assertIn('.y', stage)

    def test_minify_css_keeps_calc_spaces_and_strings(self):
        css = ('/* note */\n.a {\n  width: calc(100% - 10px);\n'
               '  content: "a ; } b";\n  margin: 0 0 0 0;\n}\n')
        out = minify.minify_css(css)
        self.assertNotIn('note', out)
        self.assertIn('calc(100% - 10px)', out)
        self.assertIn('"a ; } b"', out)
        self.assertTrue(out.endswith('margin:0 0 0 0}'))


if __name__ == '__main__':
    unittest.main()
