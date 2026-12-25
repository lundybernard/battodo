from unittest import TestCase
from unittest.mock import PropertyMock, patch

from ..list_header import ListHeader

MARK = '<!-- battodo:parked -->'


class ListHeaderTests(TestCase):
    """Unit tests for battodo.list_header.ListHeader."""

    def setUp(t) -> None:
        t.lh = ListHeader(['# A list', '', '## Open', ''])

    @patch.object(ListHeader, '_title_line', new_callable=PropertyMock)
    def test_title(t, title_line: PropertyMock) -> None:
        cases = {
            'the text of the title line': ('# A list', 'A list'),
            'without a mark in its line': (f'# A list {MARK}', 'A list'),
            'an empty one, with only a mark': (f'# {MARK}', ''),
            'none without a title line': ('', None),
        }
        for name, (line, expected) in cases.items():
            with t.subTest(name):
                title_line.return_value = line
                ret = t.lh.title
                t.assertEqual(ret, expected)

    @patch.object(ListHeader, '_title_index', new_callable=PropertyMock)
    def test__title_line(t, title_index: PropertyMock) -> None:
        for index, expected in {0: '# A list', None: ''}.items():
            with t.subTest(index=index):
                title_index.return_value = index
                ret = t.lh._title_line
                t.assertEqual(ret, expected)

    @patch.object(ListHeader, '_title_area', new_callable=PropertyMock)
    def test__title_index(t, title_area: PropertyMock) -> None:
        cases = {
            'a title below another line': (['A line', '# A list'], 1),
            'the first of two': (['# A list', '# Another line'], 0),
            'none without a title line': (['#A line', '### A line'], None),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                title_area.return_value = lines
                ret = t.lh._title_index
                t.assertEqual(ret, expected)

    def test__title_area(t) -> None:
        above = ['A line', '## Opening', '# A list']
        cases = {
            'each line': [],
            'above the open heading': ['## Open ', '# A line'],
            'above fenced code': ['```sh', '# A comment', '```'],
            'above an indented fence': ['  ~~~', '# A comment', '  ~~~'],
        }
        for name, below in cases.items():
            with t.subTest(name):
                t.lh._lines = [*above, *below]
                ret = t.lh._title_area
                t.assertEqual(ret, above)

    @patch.object(ListHeader, '_title_mark', new_callable=PropertyMock)
    @patch.object(ListHeader, '_title_index', new_callable=PropertyMock)
    def test_titled(
        t, title_index: PropertyMock, title_mark: PropertyMock
    ) -> None:
        with t.subTest('in the title line, before its mark'):
            title_index.return_value = 1
            title_mark.return_value = ' a mark'
            t.lh._lines = ['A line', '# A list', '## Open']

            ret = t.lh.titled('A new title')

            t.assertEqual(ret, ['A line', '# A new title a mark', '## Open'])
            t.assertEqual(t.lh._lines, ['A line', '# A list', '## Open'])

        with t.subTest('in a new first line'):
            title_index.return_value = None
            t.lh._lines = ['## Open', '']

            ret = t.lh.titled('A new title')

            t.assertEqual(ret, ['# A new title', '', '## Open', ''])

    @patch.object(ListHeader, '_title_line', new_callable=PropertyMock)
    def test__title_mark(t, title_line: PropertyMock) -> None:
        cases = {
            'the mark': (f'# A list {MARK}', f' {MARK}'),
            'a mark in another form': (
                '# A list <!--battodo:parked-->',
                f' {MARK}',
            ),
            'no mark': ('# A list', ''),
            'the marker outside a comment': ('# A battodo:parked list', ''),
        }
        for name, (line, expected) in cases.items():
            with t.subTest(name):
                title_line.return_value = line
                ret = t.lh._title_mark
                t.assertEqual(ret, expected)

    @patch.object(ListHeader, '_title_index', new_callable=PropertyMock)
    def test_parked(t, title_index: PropertyMock) -> None:
        with t.subTest('below the title'):
            title_index.return_value = 0
            ret = t.lh.parked
            t.assertEqual(ret, ['# A list', '', MARK, '', '## Open', ''])

        with t.subTest('first, without a title line'):
            title_index.return_value = None
            t.lh._lines = ['## Open', '']

            ret = t.lh.parked

            t.assertEqual(ret, [MARK, '', '## Open', ''])

        cases = {
            'one mark, where a line is the mark': ['# A list', '', MARK],
            'one mark, where the title line holds it': [f'# A list {MARK}'],
        }
        for name, lines in cases.items():
            with t.subTest(name):
                t.lh._lines = lines

                ret = t.lh.parked

                t.assertEqual(ret, lines)
                t.assertIsNot(ret, lines)

    def test_unparked(t) -> None:
        cases = {
            'a mark between two blank lines, with one of them': (
                ['# A list', '', MARK, '', '## Open'],
                ['# A list', '', '## Open'],
            ),
            'a mark with no blank line below it': (
                ['# A list', MARK, '## Open'],
                ['# A list', '## Open'],
            ),
            'a mark in the title line': (
                [f'# A list {MARK}', '## Open'],
                ['# A list', '## Open'],
            ),
            'each mark': (
                [MARK, '# A list', MARK, '## Open'],
                ['# A list', '## Open'],
            ),
            'a mark with a blank line only above it': (
                ['# A list', '', MARK, '## Open'],
                ['# A list', '## Open'],
            ),
            'a mark in the last line, with the blank line above it': (
                ['# A list', '', MARK],
                ['# A list'],
            ),
            'a mark in the last line, below text': (
                ['# A list', MARK],
                ['# A list'],
            ),
            'a mark in the first line, with the blank line below it': (
                [MARK, '', '## Open'],
                ['## Open'],
            ),
            'a last mark with a line end, which stays': ([MARK, ''], ['']),
            'the blank line above it goes, and the line end stays': (
                ['', MARK, ''],
                [''],
            ),
            'lines without a mark': (['## Open', ''], ['## Open', '']),
            'no line': ([], []),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                t.lh._lines = lines
                ret = t.lh.unparked
                t.assertEqual(ret, expected)

    def test__text(t) -> None:
        cases = {
            'a line break before each line': (['A line', ''], '\nA line\n'),
            'empty without a line': ([], ''),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                t.lh._lines = lines
                ret = t.lh._text
                t.assertEqual(ret, expected)

    def test_marked_lines(t) -> None:
        marked = [
            MARK,
            f'# A list {MARK}',
            '<!--battodo:parked-->',
            '<!-- battodo:parked: later -->',
        ]
        plain = [
            '# A battodo:parked list',
            '<!-- See battodo:parked -->',
            '',
        ]
        t.lh._lines = [*marked, *plain]

        ret = t.lh.marked_lines

        t.assertEqual(ret, marked)
