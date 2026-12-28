from typing import Any
from unittest import TestCase

from ..history_page import (
    Answer,
    Entry,
    EventBlock,
    History,
    HistoryEvent,
    HistoryPage,
)
from .pinned_labels import pin_labels

# What a write changes that gives an id to a task without one.
NEW_ID = {'ID': (None, 'ab12cd')}


class HistoryPageTests(TestCase):
    """Unit tests for battodo.tui.history_page.HistoryPage."""

    def setUp(t) -> None:
        pin_labels(t)
        t.page = HistoryPage(a_read())
        t.subtask_page = HistoryPage(a_read(), is_subtask=True)

    def test_banner(t) -> None:
        for label, answer, expected in (
            ('no message', a_read(), ''),
            (
                'each warning',
                Answer(History('', ()), ('of the journal', 'of\na')),
                'of the journal\nof\ufffda',
            ),
            (
                'the refusal first',
                Answer[History](None, ('of the journal',), 'no\x1bsource'),
                'no\ufffdsource\nof the journal',
            ),
            (
                'a long refusal, without its middle',
                Answer[History](
                    None, (), f"the change of '{'P' * 2000}' is not valid"
                ),
                f"the change of '{'P' * 235}…{'P' * 236}' is not valid",
            ),
        ):
            with t.subTest(label):
                t.page._history = answer
                ret = t.page.banner
                t.assertEqual(ret, expected)

    def test_heading(t) -> None:
        for label, answer, of_task, of_subtask in (
            (
                'the title',
                Answer(History('A \x1b[2Jtask', ())),
                'History: A \ufffd[2Jtask',
                'History of the subtask: A \ufffd[2Jtask',
            ),
            (
                'no title',
                Answer(History('', ())),
                'History',
                'History of the subtask',
            ),
            (
                'a refusal',
                Answer[History](None, (), 'why'),
                'History',
                'History of the subtask',
            ),
        ):
            for page, expected in (
                (t.page, of_task),
                (t.subtask_page, of_subtask),
            ):
                with t.subTest(label, expected=expected):
                    page._history = answer
                    ret = page.heading
                    t.assertEqual(ret, expected)

    def test_note(t) -> None:
        nothing = 'The journal holds no history of this task.'
        for label, answer, expected in (
            ('an event', a_read(an_event('TaskAdded')), ''),
            ('an event with no block', a_read(updated(NEW_ID)), nothing),
            ('no event', a_read(), nothing),
            ('a refusal', Answer[History](None, (), 'why'), ''),
        ):
            with t.subTest(label):
                t.page._history = answer
                ret = t.page.note
                t.assertEqual(ret, expected)

        with t.subTest('no event of a subtask'):
            ret = t.subtask_page.note
            t.assertEqual(ret, 'The journal holds no history of this subtask.')

    def test_blocks(t) -> None:
        with t.subTest('a refusal'):
            t.page._history = Answer(None, (), 'why')
            ret = t.page.blocks
            t.assertEqual(ret, ())

        with t.subTest('each event in the order of the history'):
            t.page._history = a_read(
                an_event('TaskScratched'), an_event('TaskAdded')
            )

            ret = t.page.blocks

            blocks = (
                EventBlock('2026-10-02', 'Scratched', (), ''),
                EventBlock('2026-10-02', 'Added', (), ''),
            )
            t.assertEqual(ret, blocks)

        for label, event, count in (
            ('an update that only gives an id', updated(NEW_ID), 0),
            ('an id in place of an empty one', updated({'ID': ('', 'a')}), 0),
            ('an id in place of another', updated({'ID': ('b', 'a')}), 1),
            ('a reopen that gives an id', updated(NEW_ID, reopen=True), 1),
            ('an id and a note', updated(NEW_ID, attrs={'note': 'Why'}), 1),
            ('an id and a field', updated({**NEW_ID, 'P': ('1', '2')}), 1),
            ('an add', an_event('TaskAdded', changes=NEW_ID), 1),
            ('a close', an_event('TaskCompleted', changes=NEW_ID), 1),
        ):
            with t.subTest(label):
                t.page._history = a_read(event)
                ret = t.page.blocks
                t.assertEqual(len(ret), count)


class EventBlockTests(TestCase):
    """Unit tests for battodo.tui.history_page.EventBlock, on a page."""

    def setUp(t) -> None:
        pin_labels(t)
        t.page = HistoryPage(a_read())

    def test_headline(t) -> None:
        for expected, event in (
            ('Added', an_event('TaskAdded')),
            ('Note', an_event('TaskAnnotated')),
            ('Changed', updated({})),
            ('Opened again', updated({}, reopen=True)),
            ('Completed', an_event('TaskCompleted', closes=True)),
            ('Completed, and open again', an_event('TaskCompleted')),
            ('Scratched', an_event('TaskScratched', closes=True)),
            ("Unknown event 'Task\\nBumped'", an_event('Task\nBumped')),
            (
                "Unknown event 'Task\ufffdBumped'",
                an_event('Task\ufe0fBumped'),
            ),
            ("Unknown event 'Completed'", an_event('Completed')),
            ('Unknown event "Added\' · me"', an_event("Added' · me")),
            ("Unknown event 'A\\'\"'", an_event('A\'"')),
            (
                f"Unknown event '{'T' * 30}…{'T' * 30}'",
                an_event('T' * 2000),
            ),
        ):
            with t.subTest(expected):
                t.page._history = a_read(event)
                (ret,) = t.page.blocks
                t.assertEqual(ret.headline, expected)

    def test_writer(t) -> None:
        for label, actor, front_end, expected in (
            ('both', 'a-writer', 'tui', ' · a-writer, tui'),
            ('the actor only', 'a-writer', None, ' · a-writer'),
            ('the front end only', None, 'cli', ' · via cli'),
            ('an unknown front end', None, 'unknown', ' · via unknown'),
            ('neither', None, None, ''),
            ('a control character', 'a\x1bb', 'c\nd', ' · a\ufffdb, c\ufffdd'),
        ):
            with t.subTest(label):
                event = an_event('TaskAdded', actor=actor, front_end=front_end)
                t.page._history = a_read(event)

                (ret,) = t.page.blocks

                t.assertEqual(ret.writer, expected)

    def test_details(t) -> None:
        for label, event, expected in (
            (
                'the old and the new value',
                updated({'DUE': ('2026-10-04', '2026-10-11')}),
                [('Due  ', '2026-10-04 → 2026-10-11')],
            ),
            (
                'a value that the task had not',
                updated({'TAGS': (None, 'home')}),
                [('Tags  ', 'home')],
            ),
            (
                'a value that the task has no more',
                updated({'REPEAT': ('7d', None)}),
                [('Repeat  ', '7d → none')],
            ),
            (
                'the label of each other field',
                updated(
                    {
                        name: (None, '5')
                        for name in ('P', 'LOE', 'title', 'list')
                    }
                ),
                [
                    ('Priority  ', '5'),
                    ('Effort  ', '5'),
                    ('Title  ', '5'),
                    ('List  ', '5'),
                ],
            ),
            (
                'the first id and entry day',
                an_event('TaskAdded', changes={**NEW_ID, 'ADDED': ('', '5')}),
                [],
            ),
            (
                'another id and another entry day',
                updated({'ID': ('a', 'b'), 'ADDED': ('4', '5')}),
                [('ID  ', 'a → b'), ('Added  ', '4 → 5')],
            ),
            (
                'the new entry day of a repeat',
                an_event(
                    'TaskCompleted',
                    changes={
                        'DUE': ('2026-10-01', '2026-10-09'),
                        'ADDED': ('2026-09-24', '2026-10-02'),
                    },
                ),
                [('Due  ', '2026-10-01 → 2026-10-09')],
            ),
            (
                'a completion with another entry day than its own',
                an_event(
                    'TaskCompleted',
                    changes={'ADDED': ('2026-09-24', '2026-10-01')},
                ),
                [('Added  ', '2026-09-24 → 2026-10-01')],
            ),
            (
                'an update to its own day',
                updated({'ADDED': ('2026-09-24', '2026-10-02')}),
                [('Added  ', '2026-09-24 → 2026-10-02')],
            ),
            (
                'a description on several lines',
                updated({'description': (None, 'One\nDue  \x1b[2J')}),
                [('Description  ', 'One'), ('  ', 'Due  \ufffd[2J')],
            ),
            (
                'a first description of white space alone',
                an_event('TaskAdded', changes={'description': (None, ' \n')}),
                [],
            ),
            (
                'an old text on several lines',
                updated({'description': ('One\ntwo', 'Three')}),
                [
                    ('Description  ', 'One'),
                    ('  ', 'two'),
                    ('  ', '→'),
                    ('  ', 'Three'),
                ],
            ),
            (
                'a new text on several lines',
                updated({'description': ('One', 'Two\nthree')}),
                [
                    ('Description  ', 'One'),
                    ('  ', '→'),
                    ('  ', 'Two'),
                    ('  ', 'three'),
                ],
            ),
            (
                'a field of an old journal, with no label',
                updated({'BUMP\nED': ('1', '2')}),
                [('', 'BUMP\ufffdED  1 → 2')],
            ),
            (
                'the note, then the other attributes',
                an_event(
                    'TaskCompleted',
                    changes={'DUE': ('a', 'b')},
                    attrs={'co\nst': '4\x1b5', 'note': 'One\nTwo \x9bJ'},
                ),
                [
                    ('Due  ', 'a → b'),
                    ('', 'One'),
                    ('  ', 'Two \ufffdJ'),
                    ('', 'co\ufffdst=4\ufffd5'),
                ],
            ),
        ):
            with t.subTest(label):
                t.page._history = a_read(event)

                (ret,) = t.page.blocks

                details = tuple(Entry(*each) for each in expected)
                t.assertEqual(ret.details, details)


def a_read(*events: HistoryEvent) -> Answer[History]:
    """The history of a task that holds `events`."""
    return Answer(History('A task', events))


def updated(changes: dict[str, Any], **values: Any) -> HistoryEvent:
    """An update that changes `changes`."""
    return an_event('TaskUpdated', changes=changes, **values)


def an_event(kind: str, **values: Any) -> HistoryEvent:
    """One event, with `values` in place of the empty ones."""
    empty = {
        'changes': {},
        'attrs': {},
        'reopen': False,
        'closes': False,
        'actor': None,
        'front_end': None,
    }
    return HistoryEvent('2026-10-02', kind, **{**empty, **values})
