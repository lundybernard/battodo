from unittest import TestCase
from unittest.mock import MagicMock, patch

from ..text import (
    LineText,
    PlainText,
    RefusalError,
    SuppliedListTitle,
    SuppliedTitle,
)

SRC = 'battodo.supplied.text'


class SuppliedTitleTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedTitle."""

    def setUp(t) -> None:
        t.st = SuppliedTitle(' A title as given\n')

    @patch(f'{SRC}.PlainText', autospec=True)
    def test_checked(t, plain_text: MagicMock) -> None:
        with t.subTest('the plain text, without its outer spaces'):
            plain_text.return_value.checked = '  A plain title  '

            ret = t.st.checked

            plain_text.assert_called_with(
                'title', ' A title as given\n', 'title'
            )
            t.assertEqual(ret, 'A plain title')

        for title in ('', ' ', '\t\u3000'):
            with t.subTest('a blank title', title=title):
                plain_text.reset_mock()
                plain_text.return_value.checked = title
                t.st._raw_text = title

                with t.assertRaises(RefusalError) as caught:
                    _ = t.st.checked

                t.assertEqual(
                    str(caught.exception),
                    f'title must hold text, not {title!r}',
                )
                t.assertEqual(caught.exception.field, 'title')


class SuppliedListTitleTests(TestCase):
    """Unit tests for battodo.supplied.SuppliedListTitle."""

    def setUp(t) -> None:
        t.slt = SuppliedListTitle(' A title as given\n')

    @patch(f'{SRC}.SuppliedTitle', autospec=True)
    def test_checked(t, supplied_title: MagicMock) -> None:
        with t.subTest('the checked title'):
            supplied_title.return_value.checked = 'A checked title'

            ret = t.slt.checked

            supplied_title.assert_called_with(' A title as given\n')
            t.assertEqual(ret, 'A checked title')

        with t.subTest('a title with the parked marker'):
            supplied_title.reset_mock()
            supplied_title.return_value.checked = 'A battodo:parked title'

            with t.assertRaises(RefusalError) as caught:
                _ = t.slt.checked

            t.assertEqual(
                str(caught.exception),
                "title must hold no parked marker 'battodo:parked', not "
                "'A battodo:parked title'",
            )
            t.assertEqual(caught.exception.field, 'title')


class PlainTextTests(TestCase):
    """Unit tests for battodo.supplied.text.PlainText."""

    def setUp(t) -> None:
        t.pt = PlainText('a name', 'A text', 'a_field')

    @patch(f'{SRC}.LineText', autospec=True)
    def test_checked(t, line_text: MagicMock) -> None:
        accepted = {
            'no bracket': 'A text',
            'a lower-case field name': 'A [p:5] text',
            'a space before the name': 'A [ P:5] text',
            'a name with no colon': 'A [P] text',
            'a longer name': 'A [XP:5] text',
            'a closing bracket': 'A] text',
        }
        for name, text in accepted.items():
            with t.subTest(name):
                line_text.reset_mock()
                line_text.return_value.checked = text

                ret = t.pt.checked

                line_text.assert_called_with('a name', 'A text', 'a_field')
                t.assertEqual(ret, text)

        refused = {
            'an empty field': ('A [P:] text', '[P:'),
            'a field with no end': ('A [P:5 text', '[P:'),
            'two fields: the first is named': ('A [ID:x] [P:5]', '[ID:'),
            **{
                f'the field {field}': (f'A [{field}:5] text', f'[{field}:')
                for field in (
                    'P',
                    'LOE',
                    'DUE',
                    'BUMPED',
                    'ADDED',
                    'REPEAT',
                    'TAGS',
                    'ID',
                )
            },
        }
        for name, (text, marker) in refused.items():
            with t.subTest(name):
                line_text.reset_mock()
                line_text.return_value.checked = text
                t.pt._raw_text = text

                with t.assertRaises(RefusalError) as caught:
                    _ = t.pt.checked

                t.assertEqual(
                    str(caught.exception),
                    f"a name must hold no field marker '{marker}', "
                    f"not '{text}'",
                )
                t.assertEqual(caught.exception.field, 'a_field')


class LineTextTests(TestCase):
    """Unit tests for battodo.supplied.text.LineText."""

    def setUp(t) -> None:
        t.lt = LineText('a name', 'A text', 'a_field')

    def test_checked(t) -> None:
        accepted = {
            'a text on one line, as given': ' A text ',
            # U+2028 LINE SEPARATOR.
            'a line end that ends no task line': 'A\u2028text',
        }
        for name, text in accepted.items():
            with t.subTest(name):
                t.lt._raw_text = text
                ret = t.lt.checked
                t.assertEqual(ret, text)

        broken = {
            'a line feed': (
                'A\ntext',
                "a name must hold no line break, not 'A\\ntext'",
            ),
            'a carriage return': (
                'A\rtext',
                "a name must hold no line break, not 'A\\rtext'",
            ),
        }
        for name, (text, message) in broken.items():
            with t.subTest(name):
                t.lt._raw_text = text

                with t.assertRaises(RefusalError) as caught:
                    _ = t.lt.checked

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(caught.exception.field, 'a_field')
