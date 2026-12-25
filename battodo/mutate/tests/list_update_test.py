from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, patch, sentinel

from .. import list_update
from ..list_update import ListUpdate

SRC = 'battodo.mutate.list_update'


class ListUpdateTests(TestCase):
    """Unit tests for battodo.mutate.list_update.ListUpdate."""

    def setUp(t) -> None:
        t.todo = Mock(spec=['name', 'path', 'text', 'parked'])
        t.todo.name = 'a-list'
        t.todo.path = Path('/a-source/a-list.md')
        t.todo.text = 'the list as read'
        t.todo.parked = False
        t.source = Mock(spec=list_update.TodoSource)
        t.source.path = Path('/a-source')
        t.source.named.return_value = t.todo
        t.lu = ListUpdate(
            t.source,
            'a-list',
            # Default: title=None,
            # Default: parked=None,
        )

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.assertEqual(t.lu.warnings, ())

        t.lu.write(sentinel.author)

        changeset.from_mutation.assert_called_once_with(t.lu)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)
        t.assertIs(t.lu.warnings, write.return_value)

    @patch.object(ListUpdate, '_refuse_mark', autospec=True)
    @patch.object(ListUpdate, '_text', new_callable=PropertyMock)
    def test_lists(t, text: PropertyMock, refuse_mark: MagicMock) -> None:
        text.return_value = 'the list as written'
        written = {Path('/a-source/a-list.md'): 'the list as written'}
        refusal = ValueError('stays parked')
        refuse_mark.side_effect = refusal

        for parked in (None, True):
            with t.subTest('the new text, by the path', parked=parked):
                t.lu._parked = parked
                ret = t.lu.lists
                t.assertEqual(ret, written)

        with t.subTest('a mark that btodo does not take out'):
            refuse_mark.reset_mock()
            t.lu._parked = False

            with t.assertRaises(ValueError) as stays:
                _ = t.lu.lists

            t.assertIs(stays.exception, refusal)

        with t.subTest('no mark that stays'):
            refuse_mark.reset_mock()
            refuse_mark.side_effect = None

            ret = t.lu.lists

            t.assertEqual(ret, written)
            refuse_mark.assert_called_once_with(t.lu, 'the list as written')

        with t.subTest('lists that the journal does not hold yet'):
            refusal = ValueError('no import')
            t.source.refuse_unimported.side_effect = refusal

            with t.assertRaises(ValueError) as caught:
                _ = t.lu.lists

            t.assertIs(caught.exception, refusal)

    @patch(f'{SRC}.TodoDocument', autospec=True)
    def test__refuse_mark(t, todo_document: MagicMock) -> None:
        document = Mock(spec=['loose_lines'], loose_lines=['# A list', ''])
        todo_document.return_value = document

        with t.subTest('no line that belongs to no task holds the marker'):
            t.lu._refuse_mark('the list as written')
            todo_document.assert_called_once_with('the list as written')

        with t.subTest('one does'):
            todo_document.reset_mock()
            document.loose_lines = ['# A list', 'A battodo:parked line']

            with t.assertRaises(list_update.RefusalError) as caught:
                t.lu._refuse_mark('the list as written')

            t.assertEqual(
                str(caught.exception),
                "'a-list' stays parked: btodo takes out only "
                "'<!-- battodo:parked -->', and the line "
                "'A battodo:parked line' holds the mark too",
            )
            t.assertEqual(caught.exception.field, 'parked')

    def test_lists_read(t) -> None:
        ret = t.lu.lists_read
        t.assertEqual(ret, {Path('/a-source/a-list.md'): 'the list as read'})

    def test_path(t) -> None:
        ret = t.lu.path
        t.assertEqual(ret, Path('/a-source/a-list.md'))
        t.source.named.assert_called_once_with('a-list')

    def test_source(t) -> None:
        ret = t.lu.source
        t.assertEqual(ret, Path('/a-source'))

    @patch.object(ListUpdate, '_delta', new_callable=PropertyMock)
    @patch.object(ListUpdate, '_stream', new_callable=PropertyMock)
    def test_events(t, stream: PropertyMock, delta: PropertyMock) -> None:
        stream.return_value = 'list/li01ab'

        ret = t.lu.events

        payload = {
            'snapshot': {'name': 'a-list'},
            'delta': delta.return_value,
        }
        t.assertEqual(ret, [('ListUpdated', 'list/li01ab', payload, None)])

    @patch(f'{SRC}.ListText', autospec=True)
    @patch(f'{SRC}.replace', autospec=True)
    @patch.object(ListUpdate, '_delta', new_callable=PropertyMock)
    @patch.object(ListUpdate, '_state', new_callable=PropertyMock)
    def test__text(
        t,
        state: PropertyMock,
        delta: PropertyMock,
        replace: MagicMock,
        list_text: MagicMock,
    ) -> None:
        ret = t.lu._text

        t.assertIs(ret, list_text.return_value.text)
        list_text.assert_called_once_with(replace.return_value)
        # The state of the source stays as the journal gives it.
        replace.assert_called_once_with(state.return_value)
        replace.return_value.edit.assert_called_once_with(delta.return_value)

    @patch.object(ListUpdate, '_title', new_callable=PropertyMock)
    @patch.object(ListUpdate, '_state', new_callable=PropertyMock)
    def test__delta(t, state: PropertyMock, title: PropertyMock) -> None:
        state.return_value = Mock(spec=['title'], title='A list')
        cases = {
            'a new title': (
                ('A new title', None),
                {'title': ['A list', 'A new title']},
            ),
            'a new mark': ((None, True), {'parked': [False, True]}),
            'both': (
                ('A new title', True),
                {'title': ['A list', 'A new title'], 'parked': [False, True]},
            ),
            'only the value that changes': (
                ('A list', True),
                {'parked': [False, True]},
            ),
        }
        for name, ((new_title, parked), expected) in cases.items():
            with t.subTest(name):
                title.return_value, t.lu._parked = new_title, parked
                ret = t.lu._delta
                t.assertEqual(ret, expected)

        refusals = {
            (None, None): 'name a title or a parked mark',
            ('A list', None): 'the list already holds each given value',
            (None, False): 'the list already holds each given value',
            ('A list', False): 'the list already holds each given value',
        }
        for (new_title, parked), reason in refusals.items():
            with t.subTest(reason, title=new_title, parked=parked):
                title.return_value, t.lu._parked = new_title, parked

                with t.assertRaises(list_update.RefusalError) as caught:
                    _ = t.lu._delta

                t.assertEqual(
                    str(caught.exception), f'nothing to update: {reason}'
                )
                t.assertIsNone(caught.exception.field)

    @patch(f'{SRC}.SuppliedListTitle', autospec=True)
    def test__title(t, supplied_title: MagicMock) -> None:
        with t.subTest('None where none is given'):
            ret = t.lu._title
            t.assertIsNone(ret)

        with t.subTest('the title given, checked'):
            t.lu._raw_title = 'A title'

            ret = t.lu._title

            t.assertIs(ret, supplied_title.return_value.checked)
            supplied_title.assert_called_once_with('A title')

    def test__state(t) -> None:
        t.source.states = {'a-list': sentinel.state, 'other': sentinel.other}
        ret = t.lu._state
        t.assertIs(ret, sentinel.state)

    def test__stream(t) -> None:
        def an_import(stream: str, name: str) -> dict[str, object]:
            return {
                'type': 'ListImported',
                'stream_id': stream,
                'payload': {'snapshot': {'name': name}},
            }

        t.source.journal = Mock(
            spec=['events'],
            events=[
                an_import('list/a-first-import', 'a-list'),
                an_import('list/li01ab', 'a-list'),
                an_import('list/li02ab', 'another-list'),
                {'type': 'TaskAdded', 'stream_id': 'task/ta01ab'},
            ],
        )

        ret = t.lu._stream

        t.assertEqual(ret, 'list/li01ab')
