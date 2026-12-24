"""Contract tests for Addition, against real files."""

from pathlib import Path
from unittest import TestCase

from battodo.lists import TodoSource
from battodo.mutate import Addition
from tests.events import as_journaled, journaled
from tests.samples import (
    A_LIST,
    ANOTHER_LIST,
    DESCRIPTION,
    DESCRIPTION_LINES,
    TODAY,
    a_source,
    a_task,
    an_id_choice,
    id_on,
    with_line,
    with_lines,
)


class AdditionTests(TestCase):
    """Contract tests for battodo.mutate.Addition."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.ad = Addition(
            TodoSource(t.source),
            'a-list',
            'A new task',
            {'TAGS': 'a-tag', 'P': '3'},
            TODAY,
        )

    def test_write(t) -> None:
        with t.subTest('the list and the journal hold its values'):
            t.ad.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual({t.source / 'a-list.md': written}, t.ad.lists)
            t.assertEqual(journaled(t.source), as_journaled(t.ad.events))

        with t.subTest('an id in use is drawn again, and names one task'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'ta01abnw01ab'
            source = a_source(t)
            title = 'A task that draws an id in use'
            added = Addition(TodoSource(source), 'a-list', title, {}, TODAY)

            added.write()

            t.assertEqual(journaled(source), [('TaskAdded', 'task/nw01ab')])

            # A second cycle reads the id back from the written list.
            node = a_task(source, 'ta01ab', TODAY).node

            t.assertEqual(node.title, 'A task')

    def test_path(t) -> None:
        with t.subTest('the list whose file the name stems'):
            ret = t.ad.path
            t.assertEqual(ret, t.source / 'a-list.md')

    def test_lists(t) -> None:
        with t.subTest('the task last in Open, every other line kept'):
            ret = t.ad.lists
            expected = with_line(A_LIST, 13, t.ad.entry)
            t.assertEqual(ret, {t.source / 'a-list.md': expected})

        with t.subTest('an empty open section takes it under its heading'):
            empty = Addition(
                TodoSource(t.source), 'another-list', 'X', {}, TODAY
            )

            (text,) = empty.lists.values()

            t.assertEqual(text, f'{ANOTHER_LIST}{empty.entry}\n')

        with t.subTest('a description goes under the task line'):
            described = described_addition(t.source, DESCRIPTION)

            (text,) = described.lists.values()

            lines = [described.entry, *DESCRIPTION_LINES]
            t.assertEqual(text, with_lines(A_LIST, 13, lines))

        with t.subTest('an empty description writes no line'):
            undescribed = described_addition(t.source, '')

            (text,) = undescribed.lists.values()

            t.assertEqual(text, with_line(A_LIST, 13, undescribed.entry))

    def test_entry(t) -> None:
        with t.subTest('the supplied fields, then the stamps'):
            ret = t.ad.entry
            # The supplied fields in SCHEMA.md order, then the stamps.
            t.assertRegex(
                ret,
                r'^- \[ \] A new task \[P:3\] \[TAGS:a-tag\] '
                r'\[ADDED:2026-08-08\] \[ID:[0-9a-z]{6}\]$',
            )

        titles = {
            'the outer spaces of a title go': (
                ' A spaced title  ',
                '- [ ] A spaced title [ADDED:2026-08-08] [ID:nw01ab]',
            ),
            'an empty title leaves one space before the stamps': (
                '',
                '- [ ] [ADDED:2026-08-08] [ID:nw01ab]',
            ),
        }
        for name, (title, expected) in titles.items():
            with t.subTest(name):
                t.id_choice.reset_mock()
                t.id_choice.side_effect = 'nw01ab'
                added = Addition(
                    TodoSource(t.source), 'a-list', title, {}, TODAY
                )

                ret = added.entry

                t.assertEqual(ret, expected)

    def test_events(t) -> None:
        with t.subTest('one TaskAdded, on the stream of the new task'):
            task_id = id_on(t.ad.entry)

            (ret,) = t.ad.events

            t.assertEqual(
                ret,
                (
                    'TaskAdded',
                    f'task/{task_id}',
                    {
                        'delta': {
                            'P': [None, '3'],
                            'TAGS': [None, 'a-tag'],
                            'ADDED': [None, '2026-08-08'],
                            'ID': [None, task_id],
                        },
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A new task',
                            'done': False,
                            'fields': {
                                'P': '3',
                                'TAGS': 'a-tag',
                                'ADDED': '2026-08-08',
                                'ID': task_id,
                            },
                        },
                    },
                    None,
                ),
            )

        with t.subTest('the snapshot holds the description, not the delta'):
            described = described_addition(t.source, DESCRIPTION)

            (ret,) = described.events

            t.assertEqual(
                ret.payload['snapshot']['description'],
                'A first line.\nA second line.',
            )
            t.assertNotIn('description', ret.payload['delta'])

        with t.subTest('the attributes go on its event'):
            added = Addition(
                TodoSource(t.source),
                'a-list',
                'A new task',
                {},
                TODAY,
                attrs={'a_number': '4.50'},
            )

            (event,) = added.events

            t.assertEqual(event.payload['attrs'], {'a_number': '4.50'})

        with t.subTest('no field given: the delta holds the stamps in order'):
            added = Addition(
                TodoSource(t.source), 'a-list', 'A new task', {}, TODAY
            )

            (event,) = added.events

            # The journal line keeps the order of the delta.
            t.assertEqual([*event.payload['delta']], ['ADDED', 'ID'])


def described_addition(source: Path, description: str) -> Addition:
    """A new task in `a-list` that carries `description`."""
    return Addition(
        TodoSource(source),
        'a-list',
        'A new task',
        {},
        TODAY,
        description=description,
    )
