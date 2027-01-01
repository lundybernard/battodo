from unittest import TestCase
from unittest.mock import Mock, patch, sentinel

from ..key_table import Act
from ..managing import Managing
from ..managing_page import Block, Entry, Lack, ManagingPage
from ..task_page import Closing, OutlineLine
from .pinned_labels import pin_labels

STEP = Closing(
    'a-list',
    'st01ab',
    'A {step}',
    scratch=False,
    subtasks=2,
    added='2026-07-01',
    above=('A group', 'A task'),
)


class OutlineLineManagingTests(TestCase):
    """Unit tests for battodo.tui.task_page.OutlineLine, its managing form."""

    def setUp(t) -> None:
        t.edit = Mock(spec=['refusal'], refusal='why')
        t.line = OutlineLine(None, 'A step', 0, True, STEP, t.edit, None)

    def test_managing(t) -> None:
        ret = t.line.managing('scratched', '2026-08-05')

        t.assertEqual(
            ret,
            Managing(
                t.edit,
                subtasks=2,
                added='2026-07-01',
                start='scratched',
                today='2026-08-05',
                outcome='scratched',
                date='2026-08-05',
            ),
        )
        t.assertEqual(ret.above, ('A group', 'A task'))

    def test_manage_refusal(t) -> None:
        rows = {'tick': Act(('a',), 'Tick', '')}
        t.enterContext(patch.dict('battodo.tui.key_table.TABLE', rows))
        ticked = "'A {step}' is ticked already: press a to open it again"
        for label, is_open, expected in (
            ('an open line', True, 'why'),
            ('a ticked line', False, ticked),
        ):
            with t.subTest(label):
                line = OutlineLine(
                    None, 'A step', 0, is_open, STEP, t.edit, None
                )

                ret = line.manage_refusal

                t.assertEqual(ret, expected)


class ManagingSubtaskPageTests(TestCase):
    """Unit tests for battodo.tui.managing_page.ManagingPage of a subtask."""

    def setUp(t) -> None:
        pin_labels(t)
        t.change = Mock(
            spec=[
                'kind',
                'title',
                'task_id',
                'above',
                'list_name',
                'subtasks',
                'end',
                'date',
                'today',
                'text',
                'stored_text',
            ],
            kind='subtask',
            title='A step',
            task_id='st01ab',
            above=('A\x1bgroup', 'A task'),
            list_name='a-list',
            subtasks=2,
            end=Mock(spec=['closes'], closes=True),
            date='2026-08-04',
            today='2026-08-05',
            text=lambda name: 'done' if name == 'outcome' else 'new',
            stored_text=lambda name: 'old',
        )
        t.page = ManagingPage(t.change, 'agent', sentinel.write)

    def test_target(t) -> None:
        for count, expected in (
            (0, '0 open'),
            (1, '1 open. A scratch removes it too'),
            (2, '2 open. A scratch removes them too'),
        ):
            with t.subTest(count=count):
                t.change.subtasks = count
                entries = (
                    Entry('Subtask      ', 'A step', is_cut=True),
                    Entry('Parent       ', 'A\ufffdgroup', is_cut=True),
                    Entry('List         ', 'a-list'),
                    Entry('ID           ', 'st01ab'),
                    Entry('Subtasks     ', expected),
                )

                ret = t.page.target

                heading = (
                    'Manage subtask. Nothing opens a scratched one again.'
                )
                t.assertEqual(ret, Block(heading, entries))

    def test_lack(t) -> None:
        only_open = 'Due changes only a subtask that stays open'
        no_day = 'Date is the day of a close, and the subtask stays open'
        for closes, expected in (
            (True, Lack('due', only_open)),
            (False, Lack('date', no_day)),
        ):
            with t.subTest(closes=closes):
                t.change.end.closes = closes
                ret = t.page.lack
                t.assertEqual(ret, expected)
