"""End-to-end tests of a change of the texts of `battodo/tui/labels.py`.

A test changes rows of a table, as a user of the repository does.
"""

from re import findall
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from battodo.tui.app import TodoApp
from battodo.tui.labels import HEADINGS, HEADLINES, LABELS
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import no_burst_time, no_quiet_time, press_with_pause, settled
from .history_test import ADD, CLOSE, NOTE, write_events
from .look_test import page

# One word for each label. No other text on a page holds one of them.
CHANGED = {
    'list_name': 'Area',
    'task_id': 'Code',
    'task': 'Job',
    'subtask': 'Piece',
    'parent': 'Above',
    'parent_id': 'AboveCode',
    'title': 'Name',
    'rank': 'Order',
    'priority': 'Weight',
    'loe': 'Hours',
    'due': 'Until',
    'subtask_due': 'PieceUntil',
    'repeat': 'Every',
    'tags': 'Topics',
    'added': 'Since',
    'description': 'Details',
    'text': 'Remark',
    'subtasks': 'Pieces',
    'also_opens': 'OpensToo',
    'writer': 'Author',
}
CHANGES = {
    'list': ['b-list', 'a-list'],
    'ID': ['aa11aa', 'ab12cd'],
    'title': ['Old', 'New'],
    'P': ['2', '3'],
    'LOE': ['5', '8'],
    'DUE': ['2026-08-21', '2026-08-20'],
    'REPEAT': ['1d', '7d'],
    'TAGS': ['work', 'home'],
    'ADDED': ['2026-07-02', '2026-07-01'],
    'description': ['One', 'Two'],
}
OPEN = ('j', 'l')


class RelabelTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the tables of battodo.tui.labels, changed."""

    maxDiff = None

    def setUp(t) -> None:
        quick_tick(t)
        no_quiet_time(t)
        no_burst_time(t)
        t.source = source_dir(t)
        write(
            t.source,
            'a-list',
            '- [ ] A task [P:3] [LOE:8] [DUE:2026-08-20] [REPEAT:7d]'
            ' [TAGS:home] [ADDED:2026-07-01] [ID:ab12cd]',
            '      A line of the description',
            '  - [ ] An open step [DUE:2026-08-10] [ID:st01ab]',
            '  - [x] A closed step [ID:st02ab]',
            '    - [x] A step below [ID:st03ab]',
        )
        note = ('TaskAnnotated', {'attrs': {'note': 'A note'}})
        write_events(t.source, ('TaskUpdated', {'delta': CHANGES}), note)

    async def test_change(t) -> None:
        for label, keys, expected in (
            (
                'the page of a task',
                OPEN,
                (
                    'Area Code Order Weight Hours Until PieceUntil Every'
                    ' Topics Since Details Pieces'
                ),
            ),
            (
                'the form of a new subtask',
                (*OPEN, 'o'),
                'Above Area Name Until Topics Hours Every Details Author',
            ),
            (
                'the form of a task',
                (*OPEN, 'e'),
                'Job Area Name Until Weight Topics Hours Every Details Author',
            ),
            (
                'the form of a subtask',
                (*OPEN, 'E'),
                'Piece Area Name Until Topics Hours Every Details Author',
            ),
            (
                'the form of a note',
                (*OPEN, 'n'),
                'Job Area Remark Author',
            ),
            (
                'the question before the last tick',
                (*OPEN, 'g', 'space'),
                'Above AboveCode Area Code Name Until Pieces Author',
            ),
            (
                'the question before a reopen',
                (*OPEN, 'j', 'j', 'space'),
                'Area Code Name OpensToo Author',
            ),
            (
                'the history of a task',
                (*OPEN, 'i'),
                'Area Code Name Weight Hours Until Every Topics Since Details',
            ),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                t.enterContext(patch.dict(LABELS, CHANGED))

                async with app.run_test(size=(80, 60)) as pilot:
                    await press_with_pause(pilot, *keys)
                    await settled(pilot)
                    ret = labels_of(app)

                t.assertEqual(ret, expected)

    async def test_heading(t) -> None:
        changed = {name: f'heading-{name}' for name in HEADINGS}
        for label, keys, expected in (
            ('the page of a task', OPEN, ['fields', 'notes']),
            ('the form of a new task', ('o',), ['new_task', 'writer']),
            (
                'the form of a new subtask',
                (*OPEN, 'o'),
                ['new_subtask', 'writer'],
            ),
            ('the form of a task', (*OPEN, 'e'), ['edit_task', 'writer']),
            (
                'the form of a subtask',
                (*OPEN, 'E'),
                ['edit_subtask', 'writer'],
            ),
            ('the form of a note', (*OPEN, 'n'), ['new_note', 'writer']),
            (
                'the form that closes a task',
                (*OPEN, 'd'),
                ['manage_task', 'writer'],
            ),
            (
                'the question before the last tick',
                (*OPEN, 'g', 'space'),
                ['last', 'repeats_many'],
            ),
            (
                'the question before a reopen',
                (*OPEN, 'j', 'space'),
                ['reopen'],
            ),
            ('the history of a task', (*OPEN, 'i'), ['history']),
            ('the history of a subtask', (*OPEN, 'I'), ['subtask_history']),
        ):
            with t.subTest(label):
                app = todo_app(t, t.source)
                # The path of the source can hold the word `heading-` too.
                app.sub_title = '/a/source'
                t.enterContext(patch.dict(HEADINGS, changed))

                async with app.run_test(size=(80, 60)) as pilot:
                    await press_with_pause(pilot, *keys)
                    await settled(pilot)
                    ret = findall(r'heading-(\w+)', page(app))

                t.assertEqual(ret, expected)

    async def test_headline(t) -> None:
        closed = {'done': [False, True]}
        write_events(
            t.source,
            ADD,
            NOTE,
            ('TaskUpdated', {'delta': CHANGES}),
            CLOSE,
            ('TaskCompleted', {'delta': closed}),
            ('TaskUpdated', {'delta': {'done': [True, False]}}),
            ('TaskScratched', {'delta': closed}),
            ('TaskBumped', {}),
        )
        app = todo_app(t, t.source)
        app.sub_title = '/a/source'
        changed = {name: f'headline-{name}' for name in HEADLINES}
        t.enterContext(patch.dict(HEADLINES, changed))

        async with app.run_test(size=(80, 60)) as pilot:
            await pilot.press(*OPEN, 'i')
            await pilot.pause()
            ret = findall(r'headline-(\w+)', page(app))

        # `CLOSE` has a later day than the other events.
        expected = [
            'completed_open',
            'unknown',
            'scratched',
            'reopened',
            'completed',
            'changed',
            'note',
            'added',
        ]
        t.assertEqual(ret, expected)


def labels_of(app: TodoApp) -> str:
    """Each changed label on the screen, from the top down."""
    words = page(app).split()
    return ' '.join(word for word in words if word in CHANGED.values())
