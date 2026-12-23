from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch, sentinel

from ...tests.samples import parent_node
from ..task_edit import TaskEdit


class TaskEditTests(TestCase):
    """Unit tests for battodo.mutate.task_edit.TaskEdit."""

    def setUp(t) -> None:
        # Neither mock has an attribute yet, so a read in the constructor
        # raises.
        t.supplied = Mock(spec=[])
        t.task = Mock(spec=[])
        t.te = TaskEdit(t.supplied, t.task)
        t.node = parent_node()
        t.task.node = t.node

    @patch.object(TaskEdit, '_changes', autospec=True)
    def test_fields(t, changes: MagicMock) -> None:
        with t.subTest('the named fields that change the task, in order'):
            t.supplied.changed = {
                'REPEAT': None,
                'DUE': '2026-08-01',
                'P': '5',
            }
            changes.side_effect = [True, False, True]

            ret = t.te.fields

            t.assertEqual([*ret.items()], [('REPEAT', None), ('P', '5')])
            t.assertEqual(
                changes.call_args_list,
                [
                    call(t.te, 'REPEAT', None),
                    call(t.te, 'DUE', '2026-08-01'),
                    call(t.te, 'P', '5'),
                ],
            )

        with t.subTest('none, where no field is named: the task is not read'):
            t.supplied.changed = {}
            del t.task.node

            ret = t.te.fields

            t.assertEqual(ret, {})

    def test__changes(t) -> None:
        # Each case: the field as the task carries it, the value, the answer.
        cases: dict[str, tuple[dict[str, str], str | None, bool]] = {
            'a new value is a change': ({'TAGS': 'a-tag'}, 'b-tag', True),
            'a value for a field the task does not carry is one': (
                {},
                'b-tag',
                True,
            ),
            'an empty value for such a field is one': ({}, '', True),
            'an empty value for a field with a value is one': (
                {'TAGS': 'a-tag'},
                '',
                True,
            ),
            'the value the task holds is none': (
                {'TAGS': 'a-tag'},
                'a-tag',
                False,
            ),
            'the empty value the task holds is none': (
                {'TAGS': ''},
                '',
                False,
            ),
            'a clear of a field with a value is one': (
                {'TAGS': 'a-tag'},
                None,
                True,
            ),
            'a clear of a field the task does not carry is none': (
                {},
                None,
                False,
            ),
            'a clear of a field it carries empty is none': (
                {'TAGS': ''},
                None,
                False,
            ),
        }
        for name, (carried, value, expected) in cases.items():
            with t.subTest(name):
                t.node.fields = {'P': '4', **carried}
                ret = t.te._changes('TAGS', value)
                t.assertIs(ret, expected)

    def test__held(t) -> None:
        t.node.fields = {'P': '4', 'ID': ''}
        cases = {
            'the value on the line': ('P', '4'),
            'an empty value stays empty': ('ID', ''),
            'none, where the line does not carry the field': ('DUE', None),
        }
        for name, (field, expected) in cases.items():
            with t.subTest(name):
                ret = t.te._held(field)
                t.assertEqual(ret, expected)

    @patch.object(TaskEdit, '_description', new_callable=PropertyMock)
    @patch.object(TaskEdit, '_title', new_callable=PropertyMock)
    @patch.object(TaskEdit, 'fields', new_callable=PropertyMock)
    def test_empty(
        t,
        fields: PropertyMock,
        title: PropertyMock,
        description: PropertyMock,
    ) -> None:
        # Each case: the fields, title and description that change the task.
        cases = {
            'nothing changes the task: empty': ({}, None, None, True),
            'a field alone: not empty': ({'P': '5'}, None, None, False),
            'a cleared field alone: not empty': (
                {'DUE': None},
                None,
                None,
                False,
            ),
            'a title alone: not empty': ({}, 'A new title', None, False),
            'an empty title alone: not empty': ({}, '', None, False),
            'a description alone: not empty': ({}, None, ['A line.'], False),
            'a cleared description alone: not empty': ({}, None, [], False),
        }
        for name, (changed, new_title, lines, expected) in cases.items():
            with t.subTest(name):
                fields.return_value = changed
                title.return_value = new_title
                description.return_value = lines

                ret = t.te.empty

                t.assertIs(ret, expected)

        # Each value before the refused one changes the task, and each
        # value after it is refused too.
        fields.return_value = {'P': '5'}
        title.return_value = 'A new title'
        refusals = [
            ('a field', fields),
            ('a title', title),
            ('a description', description),
        ]
        for name, value in refusals:
            value.side_effect = ValueError(f'{name} is refused')
        for name, value in refusals:
            with t.subTest(f'{name} that is refused raises, in order'):
                with t.assertRaises(ValueError) as caught:
                    _ = t.te.empty

                t.assertEqual(str(caught.exception), f'{name} is refused')
            value.side_effect = None

    def test__title(t) -> None:
        cases = {
            'a title that changes the task, its outer spaces kept': (
                ' A new title ',
                ' A new title ',
            ),
            'an empty title is a change': ('', ''),
            'none, where the task holds that title': ('A task', None),
            'none, where it holds it, the outer spaces aside': (
                ' A task ',
                None,
            ),
        }
        for name, (title, expected) in cases.items():
            with t.subTest(name):
                t.supplied.checked_title = title
                ret = t.te._title
                t.assertEqual(ret, expected)

        with t.subTest('none, where none is named: the task is not read'):
            t.supplied.checked_title = None
            del t.task.node

            ret = t.te._title

            t.assertIsNone(ret)

    def test__description(t) -> None:
        # Each case: the lines the task holds, the lines named, the answer.
        cases: dict[str, tuple[list[str], list[str], list[str] | None]] = {
            'lines that change the task': (
                ['A line.'],
                ['A new line.'],
                ['A new line.'],
            ),
            'a clear of the lines the task holds': (['A line.'], [], []),
            'none, where the task holds those lines': (
                ['A line.'],
                ['A line.'],
                None,
            ),
            'none, where it clears a task with no description': ([], [], None),
        }
        for name, (held, lines, expected) in cases.items():
            with t.subTest(name):
                t.node.description_lines = held
                t.supplied.checked_description = lines

                ret = t.te._description

                t.assertEqual(ret, expected)

        with t.subTest('none, where none is named: the task is not read'):
            t.supplied.checked_description = None
            del t.task.node

            ret = t.te._description

            t.assertIsNone(ret)

    @patch.object(TaskEdit, '_description', new_callable=PropertyMock)
    @patch.object(TaskEdit, '_title', new_callable=PropertyMock)
    def test_apply(
        t,
        title: PropertyMock,
        description: PropertyMock,
    ) -> None:
        doc = Mock(spec=['set_fields', 'set_title', 'set_description'])
        # Each case: the title and the description that change the task,
        # and the edits of the document after the one of the fields.
        cases = {
            'the fields, then the title, then the description': (
                'A new title',
                ['A new line.'],
                [
                    call.set_title(1, 'A new title'),
                    call.set_description(t.node, ['A new line.']),
                ],
            ),
            'an empty title and a cleared description are written': (
                '',
                [],
                [call.set_title(1, ''), call.set_description(t.node, [])],
            ),
            'the fields alone, where nothing else changes the task': (
                None,
                None,
                [],
            ),
        }
        for name, (new_title, lines, edits) in cases.items():
            with t.subTest(name):
                doc.reset_mock()
                title.return_value = new_title
                description.return_value = lines

                t.te.apply(doc, sentinel.fields)

                t.assertEqual(
                    doc.method_calls,
                    [call.set_fields(1, sentinel.fields), *edits],
                )

    @patch.object(TaskEdit, '_description_delta', new_callable=PropertyMock)
    @patch.object(TaskEdit, '_title_delta', new_callable=PropertyMock)
    def test_delta(
        t,
        title_delta: PropertyMock,
        description_delta: PropertyMock,
    ) -> None:
        t.task.node = Mock(spec=['field_delta'])
        field_delta = t.task.node.field_delta
        field_delta.return_value = {'P': sentinel.values}
        title_delta.return_value = {'title': sentinel.titles}
        description_delta.return_value = {'description': sentinel.texts}

        with t.subTest('the fields, the title, the description, the list'):
            ret = t.te.delta(sentinel.fields, ('a-list', 'another-list'))

            field_delta.assert_called_once_with(sentinel.fields)
            # The journal line keeps this order.
            in_order = [
                ('P', sentinel.values),
                ('title', sentinel.titles),
                ('description', sentinel.texts),
                ('list', ['a-list', 'another-list']),
            ]
            t.assertEqual([*ret.items()], in_order)

        with t.subTest('no list, where the task stays in its own'):
            for mock in (field_delta, title_delta, description_delta):
                mock.reset_mock()

            ret = t.te.delta(sentinel.fields, None)

            t.assertEqual([*ret], ['P', 'title', 'description'])

        with t.subTest('nothing, where nothing changes the task'):
            for mock in (field_delta, title_delta, description_delta):
                mock.reset_mock()
            field_delta.return_value = {}
            title_delta.return_value = {}
            description_delta.return_value = {}

            ret = t.te.delta({}, None)

            t.assertEqual(ret, {})

        # Two files can share one name, so the names do not tell a move.
        for joined in ('another-list', 'a-list'):
            with t.subTest('the list alone, where a move is all', to=joined):
                for mock in (field_delta, title_delta, description_delta):
                    mock.reset_mock()
                    mock.return_value = {}

                ret = t.te.delta({}, ('a-list', joined))

                t.assertEqual(ret, {'list': ['a-list', joined]})

    @patch.object(TaskEdit, '_title', new_callable=PropertyMock)
    def test__title_delta(t, title: PropertyMock) -> None:
        cases = {
            'the old title and the new one': (
                'A new title',
                {'title': ['A task', 'A new title']},
            ),
            'an empty title is a change': ('', {'title': ['A task', '']}),
            'nothing, where no title changes the task': (None, {}),
        }
        for name, (new_title, expected) in cases.items():
            with t.subTest(name):
                title.return_value = new_title
                ret = t.te._title_delta
                t.assertEqual(ret, expected)

    @patch.object(TaskEdit, '_description', new_callable=PropertyMock)
    def test__description_delta(t, description: PropertyMock) -> None:
        t.node.description_lines = ['A line.', 'A last line.']
        cases = {
            'the old text and the new one, their lines joined': (
                ['A new line.', 'A second one.'],
                {
                    'description': [
                        'A line.\nA last line.',
                        'A new line.\nA second one.',
                    ]
                },
            ),
            'a cleared description, as None': (
                [],
                {'description': ['A line.\nA last line.', None]},
            ),
            'nothing, where no description changes the task': (None, {}),
        }
        for name, (lines, expected) in cases.items():
            with t.subTest(name):
                description.return_value = lines
                ret = t.te._description_delta
                t.assertEqual(ret, expected)
