"""Contract tests for Update, against real files."""

from pathlib import Path
from secrets import choice
from unittest import TestCase

from battodo.lists import ListError
from battodo.mutate import Update
from battodo.mutate.changeset import Changeset
from battodo.selector import SelectionError
from tests.integration.lists_test import write as write_list

from .events import as_journaled, journaled
from .samples import (
    A_CHILD,
    A_LIST,
    A_TASK,
    A_TASK_CHILDREN,
    DESCRIPTION,
    DESCRIPTION_LINES,
    FIELDED_LIST,
    NO_ID_TASK,
    STEPPED_LIST,
    TODAY,
    a_fielded_source,
    a_source,
    a_stepped_source,
    a_task,
    an_id_choice,
    id_on,
    update_of,
    with_lines,
    without,
)

RENAMED_TASK = (
    '- [ ] A renamed task [P:5] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx] '
    '[DUE:2026-09-01]'
)


class UpdateTests(TestCase):
    """Contract tests for battodo.mutate.Update."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.id_choice = an_id_choice(t)
        t.up = update_of(
            a_task(t.source, '9o71lx', TODAY),
            {'P': '5', 'DUE': '2026-09-01'},
            title='A renamed task',
        )

    def test_write(t) -> None:
        t.up.write()

        written = (t.source / 'a-list.md').read_text(encoding='utf-8')

        # The list holds the text the update derives, the journal its
        # event.
        t.assertEqual(written, A_LIST.replace(A_TASK, RENAMED_TASK))
        t.assertEqual(journaled(t.source), as_journaled(t.up.events))

    def test_lists(t) -> None:
        with t.subTest('the fields and title written, every other line kept'):
            ret = t.up.lists
            text = A_LIST.replace(A_TASK, RENAMED_TASK)
            t.assertEqual(ret, {t.source / 'a-list.md': text})

        with t.subTest('a move takes the whole block to the other list'):
            moved = update_of(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='another-list',
            )

            ret = moved.lists

            block = [
                A_TASK.replace('[P:4]', '[P:5]'),
                '      A note that stays put.',
                A_CHILD,
                '  - [ ] A fieldless subtask',
            ]
            t.assertEqual(
                ret,
                {
                    t.source / 'a-list.md': without(A_LIST, 4, 5, 6, 7),
                    t.source / 'another-list.md': '\n'.join(
                        ['# Another list', '', '## Open', *block, '']
                    ),
                },
            )

        with t.subTest('a task with no id is given one'):
            unidentified = update_of(
                a_task(t.source, 'A task with no id', TODAY),
                {'P': '5'},
            )

            (written,) = unidentified.lists.values()

            (event,) = unidentified.events
            _, task_id = event.payload['delta']['ID']
            line = f'- [ ] A task with no id [P:5] [ID:{task_id}]'
            t.assertEqual(written, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a task with no id takes one after its new field'):
            t.id_choice.reset_mock()
            t.id_choice.side_effect = 'nw01ab'
            unidentified = update_of(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01'},
            )

            (written,) = unidentified.lists.values()

            line = f'{NO_ID_TASK} [DUE:2026-09-01] [ID:nw01ab]'
            t.assertEqual(written, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a description replaces the description lines'):
            described = described_update(t.source, '9o71lx', DESCRIPTION)

            (written,) = described.lists.values()

            replaced = with_lines(without(A_LIST, 5), 5, DESCRIPTION_LINES)
            t.assertEqual(written, replaced)

        with t.subTest('an empty description clears them'):
            cleared = described_update(t.source, '9o71lx', '')
            (written,) = cleared.lists.values()
            t.assertEqual(written, without(A_LIST, 5))

        with t.subTest('a task with none takes them before its children'):
            described = described_update(t.source, 'rr01ab', DESCRIPTION)
            (written,) = described.lists.values()
            t.assertEqual(written, with_lines(A_LIST, 10, DESCRIPTION_LINES))

        with t.subTest('a repeat of None clears it, the due date kept'):
            cleared = update_of(
                a_task(t.source, 'rr01ab', TODAY), {'REPEAT': 'None'}
            )
            (written,) = cleared.lists.values()
            t.assertEqual(written, A_LIST.replace(' [REPEAT:7d]', ''))

        with t.subTest('a repeat on a subtask, the due date kept'):
            changed = update_of(
                a_task(a_stepped_source(t), 'ps01ab', TODAY), {'REPEAT': '1w'}
            )
            (written,) = changed.lists.values()
            t.assertEqual(
                written,
                STEPPED_LIST.replace(
                    '[LOE:1] [ID:ps01ab]', '[LOE:1] [ID:ps01ab] [REPEAT:1w]'
                ),
            )

        with t.subTest('and None clears the repeat of a subtask'):
            cleared = update_of(
                a_task(a_stepped_source(t), 'rs01ab', TODAY),
                {'REPEAT': 'None'},
            )
            (written,) = cleared.lists.values()
            t.assertEqual(written, STEPPED_LIST.replace(' [REPEAT:7d]', ''))

        with t.subTest('a value the task holds is not written again'):
            kept = update_of(
                a_task(a_fielded_source(t), 'ef01ab', TODAY),
                {'P': '2', 'TAGS': 'another-tag'},
                description='A description line, indented by hand.',
            )

            (written,) = kept.lists.values()

            t.assertEqual(
                written,
                FIELDED_LIST.replace('[TAGS:a-tag]', '[TAGS:another-tag]'),
            )

    def test_refusals(t) -> None:
        """An update that changes nothing, or that does not read, raises."""
        fielded = a_fielded_source(t)
        refused = {
            'an update that names nothing': (
                update_of(a_task(t.source, '9o71lx', TODAY), {}),
                'nothing to update',
            ),
            'a value that does not read': (
                update_of(a_task(t.source, '9o71lx', TODAY), {'DUE': 'x'}),
                "DUE must be an ISO date, not 'x'",
            ),
            'a title with a field': (
                update_of(
                    a_task(t.source, 'A task with no id', TODAY),
                    {},
                    title='A new title [P:3] of the task',
                ),
                r"title must hold no field marker '\[P:'",
            ),
            'a title with an id': (
                update_of(
                    a_task(t.source, 'A task with no id', TODAY),
                    {},
                    title='A new title [ID:zz99zz]',
                ),
                r"title must hold no field marker '\[ID:'",
            ),
            'the repeat the task carries, and no other change': (
                update_of(a_task(t.source, 'rr01ab', TODAY), {'REPEAT': '7d'}),
                'nothing to update',
            ),
            'the title the task holds, and no other change': (
                update_of(
                    a_task(fielded, 'ef01ab', TODAY),
                    {},
                    title='A task with every field',
                ),
                'nothing to update',
            ),
            'the title the task holds, a trailing space aside': (
                update_of(
                    a_task(fielded, 'ef01ab', TODAY),
                    {},
                    title='A task with every field ',
                ),
                'nothing to update',
            ),
            'the description the task holds, and no other change': (
                described_update(
                    fielded, 'ef01ab', 'A description line, indented by hand.'
                ),
                'nothing to update',
            ),
            'the list the task is in, and no other change': (
                update_of(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    list_name='a-list',
                ),
                'nothing to update',
            ),
            'an open task with its subtasks': (
                update_of(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    with_subtasks=True,
                ),
                "'9o71lx' names an open task: --with-subtasks reopens",
            ),
        }
        for name, (refusal, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(ValueError, message):
                _ = refusal.lists

    def test_node(t) -> None:
        with t.subTest('the task the selector names'):
            ret = t.up.node
            t.assertEqual(ret.raw, A_TASK)

        with t.subTest('a subtask with no field'):
            dated = update_of(
                a_task(t.source, 'A fieldless subtask', TODAY),
                {'DUE': '2026-09-01'},
                title='A renamed task',
            )

            ret = dated.node

            t.assertEqual(ret.raw, '  - [ ] A fieldless subtask')

        refused = {
            'a field only the top-level task carries': (
                update_of(a_task(t.source, 'A subtask of', TODAY), {'P': '5'}),
                ValueError,
                'P belongs to the top-level task',
            ),
            'a subtask, which moves with its top-level task': (
                update_of(
                    a_task(t.source, 'A subtask of it', TODAY),
                    {},
                    list_name='another-list',
                ),
                ValueError,
                "'A subtask of it' is a subtask",
            ),
            'a selector that names no task': (
                update_of(a_task(t.source, 'nothing', TODAY), {'P': '5'}),
                SelectionError,
                "no open task matches 'nothing'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.node

    def test_path(t) -> None:
        with t.subTest('the list of the task, where no list is named'):
            ret = t.up.path
            t.assertEqual(ret, t.source / 'a-list.md')

        with t.subTest('the list a move names'):
            t.up = update_of(
                a_task(t.source, '9o71lx', TODAY),
                {},
                list_name='another-list',
            )
            ret = t.up.path
            t.assertEqual(ret, t.source / 'another-list.md')

        with t.subTest('a list that is not there is refused'):
            t.up = update_of(
                a_task(t.source, '9o71lx', TODAY), {}, list_name='wrk'
            )

            with t.assertRaisesRegex(ListError, "no list named 'wrk'"):
                _ = t.up.path

    def test_entry(t) -> None:
        ret = t.up.entry
        t.assertEqual(ret, RENAMED_TASK)

    def test_title_as_given(t) -> None:
        """A new title goes on the line whole, before the fields."""
        with t.subTest('the outer spaces of the title stay'):
            t.id_choice.side_effect = 'nw01ab'
            task = a_task(t.source, 'A task with no id', TODAY)
            titled = update_of(task, {}, title='  A new title ')

            ret = titled.entry

            t.assertEqual(ret, '- [ ]   A new title  [P:2] [ID:nw01ab]')

        with t.subTest('the text after a cleared field goes too'):
            line = '- [ ] A [DUE:2026-09-01] task [P:1] [ID:ta01ab]'
            write_list(t.source, 'a-list', line)
            task = a_task(t.source, 'ta01ab', TODAY)
            titled = update_of(task, {'DUE': 'None'}, title='New')

            ret = titled.entry

            t.assertEqual(ret, '- [ ] New [P:1] [ID:ta01ab]')

    def test_move(t) -> None:
        """A move writes the list the task joins, then the list it leaves.

        The task moves with its subtasks and with its new description, which
        is longer than the one it replaces.
        """
        moved = update_of(
            a_task(t.source, '9o71lx', TODAY),
            {},
            description='A first line.\nA second line.\nA third line.',
            list_name='another-list',
        )

        ret = Changeset.from_mutation(moved)._ordered

        joined = (
            '# Another list\n\n## Open\n'
            '- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:9o71lx]\n'
            '      A first line.\n'
            '      A second line.\n'
            '      A third line.\n'
            '  - [ ] A subtask of it [LOE:2]\n'
            '  - [ ] A fieldless subtask\n'
        )
        in_order = [
            (t.source / 'another-list.md', joined),
            (t.source / 'a-list.md', without(A_LIST, 4, 5, 6, 7)),
        ]
        t.assertEqual(ret, in_order)

    def test_nothing_named(t) -> None:
        """An update that names nothing is refused before its selector."""
        unnamed = update_of(a_task(t.source, 'no such task', TODAY), {})

        # A read of the selector raises SelectionError, which the comparison
        # below then reports.
        with t.assertRaises((ValueError, SelectionError)) as caught:
            _ = unnamed.lists

        message = (
            'nothing to update: name a field, a title, a description or a list'
        )
        refusal = (type(caught.exception), str(caught.exception))
        t.assertEqual(refusal, (ValueError, message))

    def test_events(t) -> None:
        with t.subTest('one TaskUpdated: what changed, and from what'):
            ret = t.up.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskUpdated',
                        'task/9o71lx',
                        {
                            'delta': {
                                'P': ['4', '5'],
                                'DUE': [None, '2026-09-01'],
                                'title': ['A task', 'A renamed task'],
                            },
                            'snapshot': {
                                'list': 'a-list',
                                'title': 'A task',
                                'done': False,
                                'fields': {
                                    'P': '4',
                                    'LOE': '8',
                                    'ADDED': '2026-07-06',
                                    'ID': '9o71lx',
                                },
                                'description': 'A note that stays put.',
                                'children': A_TASK_CHILDREN,
                            },
                        },
                    )
                ],
            )

        with t.subTest('a task with no id: the stream of its new id'):
            child = update_of(
                a_task(t.source, 'A subtask of it', TODAY),
                {'DUE': '2026-09-01'},
            )

            (event,) = child.events

            t.assertEqual(event.stream, f'task/{id_on(child.entry)}')

        with t.subTest('a subtask records where it sits'):
            t.up = update_of(
                a_task(t.source, 'A subtask of it', TODAY),
                {'DUE': '2026-09-01'},
            )
            (event,) = t.up.events
            t.assertEqual(
                event.payload['ancestry'], 'A task > A subtask of it'
            )

        with t.subTest('the attributes, where any are given'):
            t.up = update_of(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                attrs={'cost': '45.00'},
            )
            (event,) = t.up.events
            t.assertEqual(event.payload['attrs'], {'cost': '45.00'})

        with t.subTest('a move: the task as it was, in the list it left'):
            moved = update_of(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='another-list',
            )
            (event,) = moved.events
            t.assertEqual(event.payload['snapshot']['list'], 'a-list')

    def test_delta(t) -> None:
        """The event of an update records each value against the old one."""
        with t.subTest('a new id goes after the named fields'):
            t.id_choice.side_effect = 'nw01ab'
            stamped = update_of(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01'},
            )

            (event,) = stamped.events

            # The journal line keeps the order of the delta.
            items = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('ID', [None, 'nw01ab']),
            ]
            t.assertEqual(items, in_order)

        t.id_choice.side_effect = choice
        unidentified = update_of(
            a_task(t.source, 'A task with no id', TODAY),
            {'P': '5'},
        )
        cases = {
            'a cleared repeat, against null': (
                update_of(
                    a_task(t.source, 'rr01ab', TODAY), {'REPEAT': 'None'}
                ),
                {'REPEAT': ['7d', None]},
            ),
            'a value the task holds stays out': (
                update_of(
                    a_task(a_fielded_source(t), 'ef01ab', TODAY),
                    {'P': '2', 'DUE': '20260901', 'TAGS': 'another-tag'},
                    title='A task with every field',
                    description='A description line, indented by hand.',
                ),
                {'TAGS': ['a-tag', 'another-tag']},
            ),
            'a new id, against null': (
                unidentified,
                {'P': ['2', '5'], 'ID': [None, id_on(unidentified.entry)]},
            ),
            'a move: the list it leaves and the list it joins': (
                update_of(
                    a_task(t.source, '9o71lx', TODAY),
                    {},
                    list_name='another-list',
                ),
                {'list': ['a-list', 'another-list']},
            ),
        }
        for name, (update, expected) in cases.items():
            with t.subTest(name):
                (event,) = update.events
                t.assertEqual(event.payload['delta'], expected)

    def test_recorded_changes(t) -> None:
        """The event of an update records each change, in a fixed order."""
        with t.subTest('the fields as named, the id, the texts, the list'):
            # A second id follows, so a new draw fails on the assertion.
            t.id_choice.side_effect = 'nw01abnw02ab'
            changed = update_of(
                a_task(t.source, 'A task with no id', TODAY),
                {'DUE': '2026-09-01', 'P': '5'},
                title='A renamed task',
                description='A new note.',
                list_name='another-list',
            )

            (event,) = changed.events

            delta = list(event.payload['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('P', ['2', '5']),
                ('ID', [None, 'nw01ab']),
                ('title', ['A task with no id', 'A renamed task']),
                ('description', [None, 'A new note.']),
                ('list', ['a-list', 'another-list']),
            ]
            t.assertEqual(delta, in_order)

        with t.subTest('the list of the task itself is no change'):
            kept = update_of(
                a_task(t.source, '9o71lx', TODAY),
                {'P': '5'},
                list_name='a-list',
            )

            (event,) = kept.events

            delta = list(event.payload['delta'].items())
            t.assertEqual(delta, [('P', ['4', '5'])])


def described_update(source: Path, selector: str, description: str) -> Update:
    """An update that names only a description."""
    return update_of(
        a_task(source, selector, TODAY), {}, description=description
    )
