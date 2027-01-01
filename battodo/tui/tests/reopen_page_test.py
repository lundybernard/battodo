from unittest import TestCase
from unittest.mock import patch

from ..reopen_page import HEADINGS, Entry, Reopening, ReopenPage
from .pinned_labels import pin_labels

# A word for each row that the question reads.
ROWS = {
    'reopen': 'a-reopen',
    'reopen_one': 'one-above',
    'reopen_many': '{count}-above',
}


class ReopenPageTests(TestCase):
    """Unit tests for battodo.tui.reopen_page.ReopenPage."""

    def setUp(t) -> None:
        pin_labels(t)
        reopening = Reopening('a\tlist', 'st\x1b', 'A \nstep')
        t.page = ReopenPage(reopening, 'an\x1bagent')

    @patch.dict(HEADINGS, ROWS)
    def test_heading(t) -> None:
        for groups, expected in (
            ((), 'a-reopen'),
            (('A group',), 'one-above'),
            (('A group', 'Another'), '2-above'),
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
