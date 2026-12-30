"""The kit promises Python 3.9. A newer Python hides f-strings that 3.9 to 3.11 refuse, so look for them."""
import io
import sys
import tokenize
import unittest
from pathlib import Path

KIT = Path(__file__).resolve().parents[2]


def refused(text):
    """Return the lines whose f-string expressions need Python 3.12 (run on 3.12 or later)."""
    lines, open_strings = [], []
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        kind = tokenize.tok_name[token.type]
        if kind == 'FSTRING_END':
            open_strings.pop()
            continue
        quote = token.string.lstrip('rRbBuUfF')[:3]
        quote = quote if quote in ('"""', "'''") else quote[:1]
        if open_strings and kind != 'FSTRING_MIDDLE':
            outer = open_strings[-1]
            if ('\\' in token.string or kind == 'COMMENT'
                    or (kind in ('NL', 'NEWLINE') and len(outer) == 1)
                    or (kind in ('STRING', 'FSTRING_START') and outer in token.string)):
                lines.append(token.start[0])
        if kind == 'FSTRING_START':
            open_strings.append(quote)
    return lines


class OldPythonTests(unittest.TestCase):
    def test_every_script_starts_on_python_3_9(self):
        for path in sorted((KIT / 'scripts').rglob('*.py')):
            text = path.read_text(encoding='utf-8')
            compile(text, str(path), 'exec')
            if sys.version_info >= (3, 12):
                self.assertEqual(refused(text), [], f'{path.relative_to(KIT)}: Python 3.9 to 3.11 '
                                                    'refuse the f-string in these lines')

    @unittest.skipIf(sys.version_info < (3, 12), 'older Python finds these by itself')
    def test_the_search_finds_what_old_python_refuses(self):
        for bad in ("""f'{x.replace("<", "\\\\u003c")}'""", """f'{x['a']}'""", """f'{f'{x}'}'"""):
            self.assertEqual(refused(bad + '\n'), [1], bad)
        for good in ("""f'{x["a"]}\\n'""", """f'{x:{y}}'""", '''f"""{x['a']}"""''', """f'{{}}'"""):
            self.assertEqual(refused(good + '\n'), [], good)


if __name__ == '__main__':
    unittest.main()
