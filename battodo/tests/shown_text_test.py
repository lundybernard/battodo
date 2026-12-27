from sys import maxunicode
from unicodedata import category
from unittest import TestCase
from unittest.mock import MagicMock, patch

from ..shown_text import (
    in_place,
    in_place_lines,
    many_lines,
    one_line,
    shown_lines,
)

SRC = 'battodo.shown_text'

BESIDE = (
    '~\xa0\xac\xae\u061b\u061d\u115e\u1161\u17b3\u1810\u200a\u2010\u2027'
    '\u205f\u2070\u3163\u3165\ud7ff\ue000\ufdff\ufe10\ufefe\uff00\uff9f'
    '\uffef\ufffc\U0001342f\U00013440\U0001bc9f\U0001bca4\U000dffff\U000e1000'
)
# What each function shows for a text with characters of each class.
CASES = (
    ('controls', 'a\x00b\x1fc\x7fd\x9fe', 'a\ufffdb\ufffdc\ufffdd\ufffde'),
    ('the direction mark of Arabic', 'a\u061cb', 'a\ufffdb'),
    ('direction marks', 'a\u200eb\u200fc', 'a\ufffdb\ufffdc'),
    ('separators and overrides', 'a\u2028b\u202ec', 'a\ufffdb\ufffdc'),
    ('surrogates', 'a\ud800b\udfffc', 'a\ufffdb\ufffdc'),
    ('a soft hyphen', 'a\xadb', 'a\ufffdb'),
    ('a grapheme joiner', 'a\u034fb', 'a\ufffdb'),
    ('fillers of Hangul', 'a\u115fb\u1160c', 'a\ufffdb\ufffdc'),
    ('more fillers of Hangul', 'a\u3164b\uffa0c', 'a\ufffdb\ufffdc'),
    ('hidden vowels of Khmer', 'a\u17b4b\u17b5c', 'a\ufffdb\ufffdc'),
    ('selectors of Mongolian', 'a\u180bb\u180fc', 'a\ufffdb\ufffdc'),
    ('a space without a width', 'a\u200bb', 'a\ufffdb'),
    ('hidden operators', 'a\u2060b\u206fc', 'a\ufffdb\ufffdc'),
    ('a byte order mark', 'a\ufeffb', 'a\ufffdb'),
    ('annotations', 'a\ufff0b\ufffbc', 'a\ufffdb\ufffdc'),
    ('controls of glyphs', 'a\U00013430b\U0001343fc', 'a\ufffdb\ufffdc'),
    ('controls of shorthand', 'a\U0001bca0b\U0001bca3c', 'a\ufffdb\ufffdc'),
    ('controls of music', 'a\U0001d173b\U0001d17ac', 'a\ufffdb\ufffdc'),
    ('tags', 'a\U000e0000b\U000e0fffc', 'a\ufffdb\ufffdc'),
    ('other selectors', '☎\ufe00☎\ufe0d', '☎\ufffd☎\ufffd'),
    ('a non-joiner in Persian', 'می\u200cخواهم', 'می\u200cخواهم'),
    ('a non-joiner before Latin', 'ی\u200ca', 'ی\ufffda'),
    ('a non-joiner after Latin', 'a\u200cی', 'a\ufffdی'),
    ('two non-joiners', 'ی\u200c\u200cخ', 'ی\ufffd\ufffdخ'),
    ('a non-joiner alone', '\u200c', '\ufffd'),
    (
        'non-joiners between what shows nothing',
        '\u061c\u200c\u180b\u200c\u180f \u115f\u200c\u1160 \u17b4\u200c\u17b5',
        '\ufffd\ufffd\ufffd\ufffd\ufffd \ufffd\ufffd\ufffd \ufffd\ufffd\ufffd',
    ),
    (
        'non-joiners between the letters beside those',
        '\u061b\u200c\u061d\u200c\u115e\u200c\u1161\u200c\u17b3\u200c\u17b6',
        '\u061b\u200c\u061d\u200c\u115e\u200c\u1161\u200c\u17b3\u200c\u17b6',
    ),
    ('a non-joiner in Mongolian', '\u180a\u200c\u1810', '\u180a\u200c\u1810'),
    ('a joiner in Hindi', 'क\u094d\u200dष', 'क\u094dष'),
    ('a joiner in an emoji', '👩\u200d🚒', '👩🚒'),
    ('a joiner after a selector', '❤\ufe0f\u200d🔥', '❤\ufe0f🔥'),
    ('a joiner before Latin', '👩\u200da', '👩\ufffda'),
    ('a joiner after Latin', 'a\u200d👩', 'a\ufffd👩'),
    ('a joiner in Chinese', '漢\u200d字', '漢\ufffd字'),
    ('two joiners', '👩\u200d\u200d🚒', '👩\ufffd\ufffd🚒'),
    (
        'a joiner between what shows nothing',
        '\u061c\u200d\u180b',
        '\ufffd\ufffd\ufffd',
    ),
    ('a joiner alone', '\u200d', '\ufffd'),
    (
        'a skin tone on an emoji',
        '👩🏽 ☝🏻 🎅🏿 ⛹🏽 ✊🏿',
        '👩🏽 ☝🏻 🎅🏿 ⛹🏽 ✊🏿',
    ),
    ('a skin tone before a joiner', '👩🏽\u200d🚒', '👩🏽🚒'),
    ('a skin tone on a letter', 'a🏻b🏿', 'a\ufffdb\ufffd'),
    ('two skin tones', '👩🏽🏽', '👩🏽\ufffd'),
    ('skin tones alone', '🏽🏽', '\ufffd\ufffd'),
    ('a selector on a symbol', '❤\ufe0f ☎\ufe0e', '❤\ufe0f ☎\ufe0e'),
    ('a selector on a skin tone', '👩🏽\ufe0f', '👩🏽\ufffd'),
    (
        'selectors in a keycap',
        '1\ufe0f\u20e3#\ufe0e\u20e3*\ufe0f\u20e3',
        '1\ufe0f\u20e3#\ufe0e\u20e3*\ufe0f\u20e3',
    ),
    ('selectors on a digit alone', '1\ufe0f*\ufe0e', '1\ufffd*\ufffd'),
    ('a selector on a letter', 'a\ufe0fb\ufe0e', 'a\ufffdb\ufffd'),
    (
        'a selector between a letter and a key',
        'a\ufe0f\u20e3',
        'a\ufffd\u20e3',
    ),
    ('a selector on what shows nothing', 'a\u2060\ufe0f', 'a\ufffd\ufffd'),
    ('a selector alone', '\ufe0f', '\ufffd'),
    ('four marks', 'e\u0301\u0302\u0303\u0304', 'e\u0301\u0302\u0303\u0304'),
    ('five marks', 'e' + '\u0301' * 5, 'e' + '\u0301' * 4 + '\ufffd'),
    ('marks of Thai', 'ก' + '\u0e34' * 6, 'ก' + '\u0e34' * 4 + '\ufffd' * 2),
    (
        'marks above U+FFFF',
        '\U0001e900' + '\U0001e944' * 5,
        '\U0001e900' + '\U0001e944' * 4 + '\ufffd',
    ),
    (
        'marks and selectors in one row',
        'e\u0301\U000e0100\u0301\U000e0100\u0301',
        'e\u0301\ufffd\u0301\ufffd\ufffd',
    ),
    (
        'a Hangul syllable in three parts',
        '\u1112\u1161\u11ab',
        '\u1112\u1161\u11ab',
    ),
    (
        'vowels and finals of Hangul',
        '\u1112\u1161\u1161\u11ff\u11ff\u11ff',
        '\u1112\u1161\u1161\u11ff\u11ff\ufffd',
    ),
    (
        'more vowels and finals of Hangul',
        '\u1112\ud7b0\ud7b0\ud7fb\ud7fb\ud7fb',
        '\u1112\ud7b0\ud7b0\ud7fb\ud7fb\ufffd',
    ),
    (
        'marks on both sides of a joiner',
        'ا' + '\u064e' * 4 + '\u200d\u064e',
        'ا' + '\u064e' * 4 + '\ufffd',
    ),
    (
        'marks on both sides of a non-joiner',
        'ا' + '\u064e' * 4 + '\u200c\u064e',
        'ا' + '\u064e' * 4 + '\u200c\ufffd',
    ),
    (
        'five marks of Burmese, three with a width',
        'လ\u103b\u103e\u1031\u102c\u1037',
        'လ\u103b\u103e\u1031\u102c\u1037',
    ),
    (
        'spaces',
        ' \xa0\u2003\u202f\u3000\u2800',
        ' \xa0\u2003\u202f\u3000\u2800',
    ),
    ('letters that look alike', 'a\u0430\uff41', 'a\u0430\uff41'),
    ('the characters beside each class', BESIDE, BESIDE),
)


class OneLineTests(TestCase):
    """Unit tests for battodo.shown_text.one_line."""

    def test_classes(t) -> None:
        for label, text, expected in CASES:
            with t.subTest(label):
                ret = one_line(text)
                t.assertEqual(ret, expected)

    def test_lines(t) -> None:
        ret = one_line('\ta\nb')
        t.assertEqual(ret, '\ufffda\ufffdb')


class ShownLinesTests(TestCase):
    """Unit tests for battodo.shown_text.shown_lines."""

    @patch(f'{SRC}.one_line', autospec=True)
    def test_lines(t, one_line: MagicMock) -> None:
        one_line.side_effect = 'shown {}'.format
        ret = shown_lines(['a line', 'another line'])
        t.assertEqual(ret, 'shown a line\nshown another line')


class InPlaceTests(TestCase):
    """Unit tests for battodo.shown_text.in_place."""

    def test_characters(t) -> None:
        for label, text, expected in (
            ('a plain text', 'a b', 'a b'),
            ('a control character', 'a\x1bb', 'a\ufffdb'),
            ('a line end and a tab', '\ta\nb', '\ufffda\ufffdb'),
            ('a joiner in an emoji', '👩\u200d👧', '👩\ufffd👧'),
        ):
            with t.subTest(label):
                ret = in_place(text)
                t.assertEqual(ret, expected)

    def test_marks(t) -> None:
        """The marks of Unicode count in a row, and two other classes do.

        Those are the vowels and finals of Hangul, and the non-joiner.
        """
        every = [chr(code) for code in range(maxunicode + 1)]
        marks = {
            each
            for each in every
                if category(each) in ('Mn', 'Me')
        }  # fmt: skip
        jamo = map(chr, range(0x1161, 0x1200))
        more_jamo = map(chr, range(0xD7B0, 0xD7FC))
        # The mark after four characters that count gets a replacement.
        rows = ''.join(f'{each * 4}\u0301 ' for each in every)

        ret = in_place(rows)

        lasts = zip(every, ret[4::6], strict=True)
        counted = {
            each
            for each, last in lasts
                if last == '\ufffd'
        }  # fmt: skip
        t.assertEqual(counted, {*marks, *jamo, *more_jamo, '\u200c'})


class InPlaceLinesTests(TestCase):
    """Unit tests for battodo.shown_text.in_place_lines."""

    def test_characters(t) -> None:
        ret = in_place_lines('\ta\n\x1bb👩\u200d👧\u2028')
        t.assertEqual(ret, '\ta\n\ufffdb👩\ufffd👧\ufffd')


class ManyLinesTests(TestCase):
    """Unit tests for battodo.shown_text.many_lines."""

    def test_classes(t) -> None:
        for label, text, expected in CASES:
            with t.subTest(label):
                ret = many_lines(text)
                t.assertEqual(ret, expected)

    def test_lines(t) -> None:
        text = '\ta\n\n\tb\n'
        ret = many_lines(text)
        t.assertEqual(ret, text)

    def test_other_line_ends(t) -> None:
        ret = many_lines('\x08a\x0b\r\n\u2028b')
        t.assertEqual(ret, '\ufffda\ufffd\ufffd\n\ufffdb')
