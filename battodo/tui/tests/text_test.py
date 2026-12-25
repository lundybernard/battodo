from unittest import TestCase

from ..text import one_line


class OneLineTests(TestCase):
    """Unit tests for battodo.tui.text.one_line."""

    def test_replaced(t) -> None:
        for first, last in (
            ('\x00', '\x1f'),
            ('\t', '\n'),
            ('\x7f', '\x9f'),
            ('\u061c', '\u061c'),
            ('\u200e', '\u200f'),
            ('\u2028', '\u202e'),
            ('\u2066', '\u2069'),
            ('\ud800', '\udfff'),
        ):
            with t.subTest(ascii(first + last)):
                ret = one_line(f'a{first}b{last}c')
                t.assertEqual(ret, 'a\ufffdb\ufffdc')

    def test_kept(t) -> None:
        text = (
            ' ~\xa0\u061b\u061d\u200d\u2010\u2027\u202f'
            '\u2065\u206a\ud7ff\ue000'
        )
        ret = one_line(text)
        t.assertEqual(ret, text)
