from unittest import TestCase
from unittest.mock import MagicMock, Mock, PropertyMock, call, patch

from ..item import (
    Item,
    ItemJsonView,
    ItemView,
    TaskNode,
    _SubtaskJsonView,
    _SubtaskView,
)

SRC = 'battodo.present.item'


class ItemViewTests(TestCase):
    """Unit tests for battodo.present.item.ItemView."""

    def setUp(t) -> None:
        t.item = Mock(spec=Item)
        t.item.node = parent_node()
        t.item.category = 'a-list'
        t.item.rank = 10.0
        t.item.priority = 4.0
        t.item.subtasks = []
        t.iv = ItemView(t.item)

    @patch.object(ItemView, '_outline', new_callable=PropertyMock)
    @patch.object(ItemView, '_rows', new_callable=PropertyMock)
    def test_text(t, rows: PropertyMock, outline: PropertyMock) -> None:
        rows.return_value = [('list', 'a-list'), ('REPEAT', '30d')]
        outline.return_value = ['    [ ] A fieldless subtask']

        with t.subTest('the title, then one row per value, aligned'):
            ret = t.iv.text
            t.assertEqual(
                ret, 'A parent task\n  list    a-list\n  REPEAT  30d'
            )

        with t.subTest('the subtasks follow under their own label'):
            t.item.subtasks = [subtask_node()]

            ret = t.iv.text

            t.assertEqual(
                ret,
                'A parent task\n'
                '  list    a-list\n'
                '  REPEAT  30d\n'
                '  subtasks\n'
                '    [ ] A fieldless subtask',
            )

        with (
            t.subTest('each line reads as a terminal shows it'),
            patch(f'{SRC}.shown_lines', autospec=True) as shown_lines,
        ):
            rows.reset_mock()
            rows.return_value = [('list', 'a-list')]
            t.item.subtasks = []

            ret = t.iv.text

            shown_lines.assert_called_once_with(
                ['A parent task', '  list  a-list']
            )
            t.assertEqual(ret, shown_lines.return_value)

    def test_rows(t) -> None:
        with t.subTest('the list, the id, the rank, P, then each field'):
            ret = t.iv._rows
            t.assertEqual(
                ret,
                [
                    ('list', 'a-list'),
                    ('id', '1t01ab'),
                    ('rank', '10.0'),
                    ('P', '4.0'),
                    ('LOE', '8'),
                    ('DUE', '2026-08-12'),
                    ('REPEAT', '30d'),
                    ('TAGS', 'yard, summer'),
                    ('ADDED', '2026-07-06'),
                ],
            )

        with t.subTest('an absent field has no row, an absent id a dash'):
            t.item.node = bare_node()

            ret = t.iv._rows

            t.assertEqual(
                ret,
                [
                    ('list', 'a-list'),
                    ('id', '-'),
                    ('rank', '10.0'),
                    ('P', '4.0'),
                ],
            )

        with t.subTest('the rank and P show to one decimal place'):
            t.item.rank = 10.006
            t.item.priority = 2.04

            ret = t.iv._rows

            t.assertEqual(ret[2:4], [('rank', '10.0'), ('P', '2.0')])

        with t.subTest('the rank rounds once, as a view row shows it'):
            t.item.rank = 1.952
            ret = t.iv._rows
            # Rounded to the published 1.95 first, it would show 1.9.
            t.assertEqual(ret[2], ('rank', '2.0'))

        with t.subTest('a description closes them, a row per line'):
            t.item.node.description_lines = ['A line.', 'Another line.']

            ret = t.iv._rows

            # Only its first row carries the label.
            t.assertEqual(
                ret[4:],
                [('description', 'A line.'), ('', 'Another line.')],
            )

    @patch.object(ItemView, '_rows', new_callable=PropertyMock)
    def test_width(t, rows: PropertyMock) -> None:
        rows.return_value = [('list', 'a-list'), ('REPEAT', '30d')]
        ret = t.iv._width
        t.assertEqual(ret, len('REPEAT'))

    @patch.object(ItemView, '_subtasks', new_callable=PropertyMock)
    def test_outline(t, subtasks: PropertyMock) -> None:
        subtask = Mock(spec=_SubtaskView)
        subtask.lines = ['[ ] A fielded subtask', '  [x] A closed subtask']
        subtasks.return_value = [subtask]

        ret = t.iv._outline

        # Two indents in: one below the label, which sits one in.
        t.assertEqual(
            ret,
            ['    [ ] A fielded subtask', '      [x] A closed subtask'],
        )

    @patch(f'{SRC}._SubtaskView', autospec=True)
    def test_subtasks(t, subtask_view: MagicMock) -> None:
        first = Mock(spec=TaskNode)
        second = Mock(spec=TaskNode)
        t.item.subtasks = [first, second]

        ret = t.iv._subtasks

        # One per child, in the item's order.
        t.assertEqual(
            ret,
            [subtask_view.return_value, subtask_view.return_value],
        )
        t.assertEqual(
            subtask_view.call_args_list,
            [call(first), call(second)],
        )


class SubtaskViewTests(TestCase):
    """Unit tests for battodo.present.item._SubtaskView."""

    def setUp(t) -> None:
        t.node = subtask_node()
        t.sv = _SubtaskView(t.node)

    @patch.object(_SubtaskView, '_subtasks', new_callable=PropertyMock)
    @patch.object(_SubtaskView, '_line', new_callable=PropertyMock)
    def test_lines(t, line: PropertyMock, subtasks: PropertyMock) -> None:
        line.return_value = '[ ] A fielded subtask'
        child = Mock(spec=_SubtaskView)
        child.lines = ['[x] A closed subtask', '  [ ] A deep subtask']
        subtasks.return_value = [child]

        ret = t.sv.lines

        # Each level below indents one more time.
        t.assertEqual(
            ret,
            [
                '[ ] A fielded subtask',
                '  [x] A closed subtask',
                '    [ ] A deep subtask',
            ],
        )

    @patch.object(_SubtaskView, '_fields', new_callable=PropertyMock)
    @patch.object(_SubtaskView, '_mark', new_callable=PropertyMock)
    def test_line(t, mark: PropertyMock, fields: PropertyMock) -> None:
        mark.return_value = 'x'
        fields.return_value = ' [LOE:2]'

        ret = t.sv._line

        t.assertEqual(ret, '[x] A fielded subtask [LOE:2]')

    def test_subtasks(t) -> None:
        deeper = Mock(spec=TaskNode)
        t.node.children = [deeper]

        ret = t.sv._subtasks

        t.assertEqual([view._node for view in ret], [deeper])

    def test_mark(t) -> None:
        with t.subTest('an open child leaves the box empty'):
            ret = t.sv._mark
            t.assertEqual(ret, ' ')

        with t.subTest('a done child is checked'):
            t.node.done = True
            ret = t.sv._mark
            t.assertEqual(ret, 'x')

    def test_fields(t) -> None:
        with t.subTest('every field, in SCHEMA.md order'):
            t.node.fields['REPEAT'] = '7d'

            ret = t.sv._fields

            t.assertEqual(
                ret,
                ' [LOE:2] [DUE:2026-09-01] [REPEAT:7d] [TAGS:yard,summer]'
                ' [ID:abc123]',
            )

        with t.subTest('an absent field is left out'):
            t.node.fields = {'DUE': '2026-09-01'}
            ret = t.sv._fields
            t.assertEqual(ret, ' [DUE:2026-09-01]')

        with t.subTest('a TAGS field holding no tag is left out'):
            t.node.fields = {'TAGS': ','}
            ret = t.sv._fields
            t.assertEqual(ret, '')


class ItemJsonViewTests(TestCase):
    """Unit tests for battodo.present.item.ItemJsonView."""

    def setUp(t) -> None:
        t.item = Mock(spec=Item)
        t.item.node = parent_node()
        t.item.category = 'a-list'
        t.item.rank = 10.006
        t.item.priority = 4.0
        t.ijv = ItemJsonView(t.item)

    @patch(f'{SRC}.dumps', autospec=True)
    @patch.object(ItemJsonView, '_data', new_callable=PropertyMock)
    def test_json(t, data: PropertyMock, dumps: MagicMock) -> None:
        ret = t.ijv.json
        # Serialized, indented for a person to read too.
        dumps.assert_called_once_with(data.return_value, indent=2)
        t.assertIs(ret, dumps.return_value)

    @patch.object(TaskNode, 'earliest_due', new_callable=PropertyMock)
    @patch.object(ItemJsonView, '_subtasks', new_callable=PropertyMock)
    def test_data(
        t, subtasks: PropertyMock, earliest_due: PropertyMock
    ) -> None:
        child = Mock(spec=_SubtaskJsonView)
        child.data = {'title': 'A fieldless subtask'}
        subtasks.return_value = [child]
        earliest_due.return_value = '2026-08-03'

        with t.subTest('the list, the stored fields, the rank, the children'):
            ret = t.ijv._data
            t.assertEqual(
                ret,
                {
                    'list': 'a-list',
                    'id': '1t01ab',
                    'title': 'A parent task',
                    'done': False,
                    # Rounded to the places the document publishes.
                    'rank': 10.01,
                    'priority': 4.0,
                    'loe': 8,
                    'due': '2026-08-12',
                    'earliest_due': '2026-08-03',
                    'added': '2026-07-06',
                    'repeat': '30d',
                    'tags': ['yard', 'summer'],
                    'description': None,
                    'subtasks': [{'title': 'A fieldless subtask'}],
                },
            )

        with t.subTest('an unfielded task reads as absent, not as zero'):
            t.item.node = bare_node()
            subtasks.return_value = []
            earliest_due.return_value = None

            ret = t.ijv._data

            t.assertEqual(
                ret,
                {
                    'list': 'a-list',
                    'id': None,
                    'title': 'Bare',
                    'done': False,
                    'rank': 10.01,
                    'priority': 4.0,
                    'loe': None,
                    'due': None,
                    'earliest_due': None,
                    'added': None,
                    'repeat': None,
                    'tags': [],
                    'description': None,
                    'subtasks': [],
                },
            )

        with t.subTest('a description joins its lines'):
            t.item.node.description_lines = ['A line.', 'Another line.']
            ret = t.ijv._data
            t.assertEqual(ret['description'], 'A line.\nAnother line.')

    @patch(f'{SRC}._SubtaskJsonView', autospec=True)
    def test_subtasks(t, subtask_json_view: MagicMock) -> None:
        first = Mock(spec=TaskNode)
        second = Mock(spec=TaskNode)
        t.item.subtasks = [first, second]

        ret = t.ijv._subtasks

        # One per child, in the item's order.
        t.assertEqual(
            ret,
            [subtask_json_view.return_value, subtask_json_view.return_value],
        )
        t.assertEqual(
            subtask_json_view.call_args_list,
            [call(first), call(second)],
        )


class SubtaskJsonViewTests(TestCase):
    """Unit tests for battodo.present.item._SubtaskJsonView."""

    def setUp(t) -> None:
        t.node = subtask_node()
        t.sjv = _SubtaskJsonView(t.node)

    @patch.object(TaskNode, 'earliest_due', new_callable=PropertyMock)
    @patch.object(_SubtaskJsonView, '_subtasks', new_callable=PropertyMock)
    def test_data(
        t, subtasks: PropertyMock, earliest_due: PropertyMock
    ) -> None:
        child = Mock(spec=_SubtaskJsonView)
        child.data = {'title': 'A closed subtask'}
        subtasks.return_value = [child]
        earliest_due.return_value = '2026-08-03'

        with t.subTest('the stored fields, and the children below it'):
            ret = t.sjv.data
            t.assertEqual(
                ret,
                {
                    'id': 'abc123',
                    'title': 'A fielded subtask',
                    'done': False,
                    'loe': 2,
                    'due': '2026-09-01',
                    'earliest_due': '2026-08-03',
                    'repeat': None,
                    'tags': ['yard', 'summer'],
                    'description': None,
                    'subtasks': [{'title': 'A closed subtask'}],
                },
            )

        with t.subTest('a repeating subtask carries its repeat'):
            t.node.fields['REPEAT'] = '7d'
            ret = t.sjv.data
            t.assertEqual(ret['repeat'], '7d')

        with t.subTest('a subtask with no field at all'):
            t.sjv._node = TaskNode(
                raw_index=1,
                indent=2,
                done=True,
                title='A fieldless subtask',
                fields={},
            )
            subtasks.return_value = []
            earliest_due.return_value = None

            ret = t.sjv.data

            t.assertEqual(
                ret,
                {
                    'id': None,
                    'title': 'A fieldless subtask',
                    'done': True,
                    'loe': None,
                    'due': None,
                    'earliest_due': None,
                    'repeat': None,
                    'tags': [],
                    'description': None,
                    'subtasks': [],
                },
            )

        with t.subTest('a description joins its lines'):
            t.sjv._node.description_lines = ['A line.', 'Another line.']
            ret = t.sjv.data
            t.assertEqual(ret['description'], 'A line.\nAnother line.')

    def test_subtasks(t) -> None:
        deeper = Mock(spec=TaskNode)
        t.node.children = [deeper]

        ret = t.sjv._subtasks

        t.assertEqual([view._node for view in ret], [deeper])


def parent_node() -> TaskNode:
    """A top-level task carrying every field an item shows."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='A parent task',
        fields={
            'P': '4',
            'LOE': '8',
            'DUE': '2026-08-12',
            'REPEAT': '30d',
            'TAGS': 'yard,summer',
            'ADDED': '2026-07-06',
            'ID': '1t01ab',
        },
    )


def bare_node() -> TaskNode:
    """A top-level task carrying no field at all."""
    return TaskNode(
        raw_index=0,
        indent=0,
        done=False,
        title='Bare',
        fields={},
    )


def subtask_node() -> TaskNode:
    """A child carrying every field a child line shows."""
    return TaskNode(
        raw_index=2,
        indent=2,
        done=False,
        title='A fielded subtask',
        fields={
            'LOE': '2',
            'DUE': '2026-09-01',
            'TAGS': 'yard,summer',
            'ID': 'abc123',
        },
    )
