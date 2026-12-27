from unittest import TestCase

from ..reopen_page import Entry, Reopening, ReopenPage
from .pinned_labels import pin_labels


class ReopenPageTests(TestCase):
    """Unit tests for battodo.tui.reopen_page.ReopenPage."""

    def setUp(t) -> None:
        pin_labels(t)
        reopening = Reopening('a\tlist', 'st\x1b', 'A \nstep')
        t.page = ReopenPage(reopening, 'an\x1bagent')

    def test_heading(t) -> None:
        for groups, expected in (
            ((), 'Open this subtask again?'),
            (
                ('A group',),
                'Open this subtask again, and the ticked task above it?',
            ),
            (
                ('A group', 'Another'),
                'Open this subtask again, and the 2 ticked tasks above it?',
            ),
        ):
            with t.subTest(groups=groups):
                t.page._reopening = Reopening('a-list', '', 'A step', groups)
                ret = t.page.heading
                t.assertEqual(ret, expected)

    def test_entries(t) -> None:
        subtask = (
            Entry('List         ', 'a\ufffdlist'),
            Entry('ID           ', 'st\ufffd'),
            Entry('Title        ', 'A \ufffdstep'),
        )
        writer = (
            Entry('Recorded as  ', 'an\ufffdagent'),
            Entry(
                '             ',
                'The name is a label that the writing program supplied.',
            ),
            Entry('             ', 'It does not prove who wrote the record.'),
        )
        with t.subTest('no ticked task above'):
            ret = t.page.entries
            t.assertEqual(ret, (*subtask, *writer))

        with t.subTest('each ticked task above, the nearest first'):
            t.page._reopening = Reopening(
                'a\tlist', 'st\x1b', 'A \nstep', ('A \x1bgroup', 'Another')
            )

            ret = t.page.entries

            above = (
                Entry('Also opens   ', 'A \ufffdgroup'),
                Entry('Also opens   ', 'Another'),
            )
            t.assertEqual(ret, (*subtask, *above, *writer))
