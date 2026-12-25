"""BDD tests for the replay of a record that changes the header of a list."""

from typing import Any
from unittest import TestCase

from battodo.projection import Projection
from tests.journals import a_record, an_import, replayed

A_TASK = '- [ ] A task [P:3] [ID:ta01ab]\n'
OPEN = f'\n## Open\n\n{A_TASK}'
A_LIST = f'# A list\n{OPEN}'
A_PARKED_LIST = A_LIST.replace('## Open', '<!-- battodo:parked -->\n\n## Open')


class ListUpdateReplayTests(TestCase):
    """BDD tests for battodo.projection.Projection.lists."""

    def test_header(t) -> None:
        cases: dict[str, tuple[str, dict[str, Any], str]] = {
            'a new title': (
                A_LIST,
                {'title': ['A list', 'A new title']},
                A_LIST.replace('A list', 'A new title'),
            ),
            'a list is parked': (
                A_LIST,
                {'parked': [False, True]},
                A_PARKED_LIST,
            ),
            'a list is not parked any more': (
                A_PARKED_LIST,
                {'parked': [True, False]},
                A_LIST,
            ),
            'a mark after the tasks goes too': (
                f'{A_LIST}\n<!-- battodo:parked -->\n',
                {'parked': [True, False]},
                A_LIST,
            ),
            'both': (
                A_LIST,
                {'title': ['A list', 'A new title'], 'parked': [False, True]},
                A_PARKED_LIST.replace('A list', 'A new title'),
            ),
            'a new title keeps a mark in another form': (
                f'# A list <!--battodo:parked-->\n{OPEN}',
                {'title': ['A list <!--battodo:parked-->', 'A new title']},
                f'# A new title <!-- battodo:parked -->\n{OPEN}',
            ),
            'a new title in place of one with the marker adds no mark': (
                f'# A battodo:parked list\n{OPEN}',
                {'title': ['A battodo:parked list', 'A new title']},
                f'# A new title\n{OPEN}',
            ),
            'a new title keeps a heading in the open section': (
                f'## Open\n# A heading\n{A_TASK}',
                {'title': [None, 'A new title']},
                f'# A new title\n\n## Open\n# A heading\n{A_TASK}',
            ),
            'a new title keeps a comment in fenced code': (
                f'```sh\n# A comment\n```\n{OPEN}',
                {'title': [None, 'A new title']},
                f'# A new title\n\n```sh\n# A comment\n```\n{OPEN}',
            ),
        }
        for name, (text, delta, expected) in cases.items():
            with t.subTest(name):
                events = [an_import('a-list', text), an_update(delta)]
                ret = replayed(events)
                t.assertEqual(ret, {'a-list': expected})

    def test_parked(t) -> None:
        """The import seeds the parked state, and a later record sets it."""
        a_marked_task = A_TASK.replace('A task', 'A <!-- battodo:parked -->')
        cases: dict[str, tuple[str, list[dict[str, Any]], bool]] = {
            'a comment in the header': (A_PARKED_LIST, [], True),
            'a comment in the title line': (
                f'# A list <!-- battodo:parked -->\n{OPEN}',
                [],
                True,
            ),
            'a comment after the tasks': (
                f'{A_LIST}\n## Done\n\n<!-- battodo:parked -->\n',
                [],
                True,
            ),
            'a comment with more text': (
                f'# A list\n\n<!-- battodo:parked: later -->\n{OPEN}',
                [],
                True,
            ),
            'no comment': (A_LIST, [], False),
            'a title that holds the marker': (
                f'# A battodo:parked list\n{OPEN}',
                [],
                False,
            ),
            'a task that holds the comment': (
                A_LIST.replace(A_TASK, a_marked_task),
                [],
                False,
            ),
            'a record that parks the list': (
                A_LIST,
                [{'parked': [False, True]}],
                True,
            ),
            'a record that ends the park': (
                A_PARKED_LIST,
                [{'parked': [True, False]}],
                False,
            ),
            'a new title of a parked list': (
                f'# A list <!-- battodo:parked -->\n{OPEN}',
                [{'title': ['A list', 'A new title']}],
                True,
            ),
        }
        for name, (text, deltas, expected) in cases.items():
            with t.subTest(name):
                updates = [an_update(delta) for delta in deltas]
                events = [an_import('a-list', text), *updates]

                ret = Projection(events).lists['a-list'].parked

                t.assertIs(ret, expected)

    def test_parked_twice(t) -> None:
        """Two records that park one list leave one mark."""
        parked = an_update({'parked': [False, True]})
        ret = replayed([an_import('a-list', A_LIST), parked, parked])
        t.assertEqual(ret, {'a-list': A_PARKED_LIST})

    def test_other_list(t) -> None:
        """A record of a list with no import changes no list."""
        events = [
            an_import('another-list', A_LIST),
            an_update({'title': ['A list', 'A new title']}),
        ]
        ret = replayed(events)
        t.assertEqual(ret, {'another-list': A_LIST})


def an_update(delta: dict[str, Any]) -> dict[str, Any]:
    """The record of an update of `a-list`, one day after the import."""
    record = a_record(
        'ListUpdated', 'a-list', snapshot={'name': 'a-list'}, delta=delta
    )
    return record | {'stream_id': 'list/a-list'}
