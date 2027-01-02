from pathlib import Path
from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, patch, sentinel

from .. import list_creation
from ..list_creation import ListCreation

SRC = 'battodo.mutate.list_creation'


class ListCreationTests(TestCase):
    """Unit tests for battodo.mutate.list_creation.ListCreation."""

    def setUp(t) -> None:
        t.source = Mock(spec=list_creation.TodoSource)
        t.source.path = Path('/a-source')
        t.source.states = {}
        t.source.journal = Mock(
            spec=['path', 'unreadable'], path='a-journal', unreadable=''
        )
        t.lc = ListCreation(
            t.source,
            'a-list',
            # Default: title=None,
        )

    @patch(f'{SRC}.Changeset', autospec=True)
    def test_write(t, changeset: MagicMock) -> None:
        t.assertEqual(t.lc.warnings, ())

        t.lc.write(sentinel.author)

        changeset.from_mutation.assert_called_once_with(t.lc)
        write = changeset.from_mutation.return_value.write
        write.assert_called_once_with(sentinel.author)
        t.assertIs(t.lc.warnings, write.return_value)

    @patch(f'{SRC}.ListText', autospec=True)
    @patch(f'{SRC}.ListState', autospec=True)
    @patch.object(ListCreation, '_snapshot', new_callable=PropertyMock)
    @patch.object(ListCreation, '_refuse', autospec=True)
    def test_lists(
        t,
        refuse: MagicMock,
        snapshot: PropertyMock,
        list_state: MagicMock,
        list_text: MagicMock,
    ) -> None:
        with t.subTest('the text that the replay of the record gives'):
            ret = t.lc.lists

            t.assertEqual(
                ret,
                {Path('/a-source/a-list.md'): list_text.return_value.text},
            )
            list_text.assert_called_once_with(
                list_state.from_snapshot.return_value
            )
            list_state.from_snapshot.assert_called_once_with(
                snapshot.return_value
            )

        with t.subTest('a refusal comes first'):
            refusal = ValueError('a refusal')
            refuse.side_effect = refusal

            with t.assertRaises(ValueError) as caught:
                _ = t.lc.lists

            t.assertIs(caught.exception, refusal)

    @patch(f'{SRC}.names_a_list', autospec=True)
    @patch.object(ListCreation, 'path', new_callable=PropertyMock)
    def test__refuse(t, path: PropertyMock, names_a_list: MagicMock) -> None:
        path.return_value = MagicMock(spec=Path)
        path.return_value.__str__.return_value = '/a-source/a-list.md'
        lstat = path.return_value.lstat
        lstat.side_effect = FileNotFoundError

        with t.subTest('a new name: no refusal'):
            t.lc._refuse()
            t.source.refuse_unimported.assert_called_once_with()

        with t.subTest('a file with the name, also one that is no list'):
            lstat.side_effect = None

            with t.assertRaises(list_creation.RefusalError) as caught:
                t.lc._refuse()

            t.assertEqual(
                str(caught.exception),
                "'/a-source/a-list.md' exists: btodo does not overwrite it",
            )
            t.assertEqual(caught.exception.field, 'list_name')

        with t.subTest('a list with the name'):
            t.source.states = {'a-list': sentinel.state}

            with t.assertRaises(list_creation.RefusalError) as caught:
                t.lc._refuse()

            t.assertEqual(
                str(caught.exception), "the list 'a-list' exists already"
            )
            t.assertEqual(caught.exception.field, 'list_name')

        with t.subTest('lists that the journal does not hold yet'):
            refusal = ValueError('no import')
            t.source.refuse_unimported.side_effect = refusal

            with t.assertRaises(ValueError) as unimported:
                t.lc._refuse()

            t.assertIs(unimported.exception, refusal)

        with t.subTest('a journal with unreadable lines'):
            t.source.journal.unreadable = '2, 5'

            with t.assertRaises(list_creation.RefusalError) as caught:
                t.lc._refuse()

            t.assertEqual(
                str(caught.exception),
                "the list 'a-list' is not created; a create reads the "
                'journal, and these lines of a-journal are unreadable: 2, 5',
            )
            t.assertIsNone(caught.exception.field)

        with t.subTest('a name that no list file can have'):
            names_a_list.return_value = False

            with t.assertRaises(list_creation.RefusalError) as caught:
                t.lc._refuse()

            t.assertEqual(
                str(caught.exception), "no list file can be named 'a-list'"
            )
            t.assertEqual(caught.exception.field, 'list_name')
            names_a_list.assert_called_with('a-list')

    def test_lists_read(t) -> None:
        ret = t.lc.lists_read
        t.assertEqual(ret, {Path('/a-source/a-list.md'): ''})

    def test_path(t) -> None:
        ret = t.lc.path
        t.assertEqual(ret, Path('/a-source/a-list.md'))

    def test_source(t) -> None:
        ret = t.lc.source
        t.assertEqual(ret, Path('/a-source'))

    @patch.object(ListCreation, '_snapshot', new_callable=PropertyMock)
    def test_events(t, snapshot: PropertyMock) -> None:
        t.source.draw_task_id.return_value = 'li01ab'

        ret = t.lc.events

        t.assertEqual(
            ret,
            [
                (
                    'ListImported',
                    'list/li01ab',
                    {'snapshot': snapshot.return_value},
                    None,
                )
            ],
        )

    @patch(f'{SRC}.ListHeader', autospec=True)
    @patch.object(ListCreation, '_title', new_callable=PropertyMock)
    def test__snapshot(t, title: PropertyMock, list_header: MagicMock) -> None:
        titled = list_header.return_value.titled

        ret = t.lc._snapshot

        t.assertEqual(
            ret,
            {
                'name': 'a-list',
                'header': titled.return_value,
                'footer': [''],
                'children': [],
            },
        )
        list_header.assert_called_once_with(['## Open'])
        titled.assert_called_once_with(title.return_value)

    @patch(f'{SRC}.SuppliedListTitle', autospec=True)
    def test__title(t, supplied_title: MagicMock) -> None:
        cases = {
            'the name, checked, without a title': (None, 'a-list'),
            'the title given, checked': ('A title', 'A title'),
            'an empty title given, checked': ('', ''),
        }
        for name, (title, supplied) in cases.items():
            with t.subTest(name):
                supplied_title.reset_mock()
                t.lc._raw_title = title

                ret = t.lc._title

                t.assertIs(ret, supplied_title.return_value.checked)
                supplied_title.assert_called_once_with(supplied)
