"""Behavioral tests for an update, on real files."""

from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import update_item
from battodo.lists import ListError
from battodo.repeat import RepeatError
from tests.environment import configured
from tests.import_script import files
from tests.samples import (
    A_CHILD,
    A_LIST,
    A_TASK,
    DESCRIPTION,
    DESCRIPTION_LINES,
    FIELDED_LIST,
    NO_ID_TASK,
    STEPPED_LIST,
    TODAY_MORNING,
    a_fielded_source,
    a_source,
    a_stepped_source,
    an_id_choice,
    id_on,
    with_lines,
    without,
)
from tests.sources import held
from tests.sources import write as write_list


class UpdateItemTests(TestCase):
    """Behavioral tests for battodo.lib.update_item, on an open task."""

    maxDiff = None

    def test_refusals(t) -> None:
        """An update that does not read or fit, or is no change, raises."""
        nothing = (
            'nothing to update: name a field, a title, a description, '
            'a list or an attribute'
        )
        unchanged = (
            'nothing to update: the task already holds each given value'
        )
        # Each case: the inputs, the error and its message.
        refused: dict[str, tuple[dict[str, Any], type[ValueError], str]] = {
            'an update that names nothing': (
                {'selector': 'ta01ab'},
                ValueError,
                nothing,
            ),
            'a day alone, which names nothing to record': (
                {'selector': 'ta01ab', 'date': '2026-07-22'},
                ValueError,
                nothing,
            ),
            'a day that does not read': (
                {'selector': 'ta01ab', 'note': 'A note', 'date': 'x'},
                ValueError,
                "change date must be an ISO date, not 'x'",
            ),
            'a value that does not read': (
                {'selector': 'ta01ab', 'due': 'x'},
                ValueError,
                "DUE must be an ISO date, not 'x'",
            ),
            'an empty due date, which is no clear': (
                {'selector': 'ta01ab', 'due': ''},
                ValueError,
                "DUE must be an ISO date, not ''",
            ),
            'an empty repeat, which is no clear': (
                {'selector': 'ta01ab', 'repeat': ''},
                RepeatError,
                "unrecognised REPEAT value: ''",
            ),
            'a priority of None, which is no clear': (
                {'selector': 'ta01ab', 'priority': 'None'},
                ValueError,
                "P must be a whole number, not 'None'",
            ),
            'a title with a line break is refused': (
                {'selector': 'ta01ab', 'title': 'A new\ntitle'},
                ValueError,
                "title must hold no line break, not 'A new\\ntitle'",
            ),
            'a line that reads as a task is refused': (
                {'selector': 'ta01ab', 'description': '- [ ] A task'},
                ValueError,
                "description line '- [ ] A task' reads as a task line",
            ),
            'a title with a field': (
                {
                    'selector': 'A task with no id',
                    'title': 'A new title [P:3] of the task',
                },
                ValueError,
                (
                    "title must hold no field marker '[P:', "
                    "not 'A new title [P:3] of the task'"
                ),
            ),
            'a title with an id': (
                {
                    'selector': 'A task with no id',
                    'title': 'A new title [ID:zz99zz]',
                },
                ValueError,
                (
                    "title must hold no field marker '[ID:', "
                    "not 'A new title [ID:zz99zz]'"
                ),
            ),
            'the repeat the task carries, and no other change': (
                {'selector': 'rr01ab', 'repeat': '7d'},
                ValueError,
                unchanged,
            ),
            'the effort the task holds, and no other change': (
                {'selector': 'ta01ab', 'loe': '8'},
                ValueError,
                unchanged,
            ),
            'the title the task holds, and no other change': (
                {'selector': 'ef01ab', 'title': 'A task with every field'},
                ValueError,
                unchanged,
            ),
            'the title the task holds, a trailing space aside': (
                {'selector': 'ef01ab', 'title': 'A task with every field '},
                ValueError,
                unchanged,
            ),
            'the description the task holds, and no other change': (
                {
                    'selector': 'ef01ab',
                    'description': 'A description line, indented by hand.',
                },
                ValueError,
                unchanged,
            ),
            'the list the task is in, and no other change': (
                {'selector': 'ta01ab', 'list_name': 'a-list'},
                ValueError,
                unchanged,
            ),
            'a clear of fields the task does not carry': (
                {'selector': 'ta01ab', 'due': 'None', 'tags': 'None'},
                ValueError,
                unchanged,
            ),
            'an empty description on a task with none': (
                {'selector': 'bb01cd', 'description': ''},
                ValueError,
                unchanged,
            ),
            'an open task with its subtasks': (
                {'selector': 'ta01ab', 'with_subtasks': True},
                ValueError,
                (
                    "'ta01ab' names an open task: only a closed task reopens "
                    'with its subtasks'
                ),
            ),
            'a field only the top-level task carries': (
                {'selector': 'A subtask of', 'priority': '5'},
                ValueError,
                'P belongs to the top-level task, not to a subtask',
            ),
            'a subtask, which moves with its top-level task': (
                {'selector': 'A subtask of it', 'list_name': 'another-list'},
                ValueError,
                (
                    "'A subtask of it' is a subtask: only a top-level task "
                    'moves to another list'
                ),
            ),
        }
        for name, (inputs, error, message) in refused.items():
            with t.subTest(name):
                # One source per case: a call that does not refuse writes.
                source = a_fielded_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = held(source)

                with t.assertRaises(error) as caught:
                    update_item(conf, TODAY_MORNING, front_end='cli', **inputs)

                t.assertEqual(str(caught.exception), message)
                t.assertEqual(held(source), before)

        with t.subTest('a list that is not there is refused'):
            source = a_fielded_source(t)
            conf = configured({'source_dir': str(source)})
            before = held(source)

            with t.assertRaises(ListError) as unlisted:
                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='ta01ab',
                    list_name='no-list',
                )

            t.assertEqual(
                str(unlisted.exception),
                f"no list named 'no-list' in {source}; "
                'available: a-fielded-list, a-list, another-list',
            )
            t.assertEqual(held(source), before)

    def test_attributes_alone(t) -> None:
        """Attributes are recorded, and the list stays as it is."""
        # Each case: the inputs beside the attributes.
        cases: dict[str, dict[str, Any]] = {
            'no other input': {},
            'a value that the task holds': {'priority': '4'},
        }
        for name, named in cases.items():
            with t.subTest(name):
                source = a_source(t)
                conf: Any = configured({'source_dir': str(source)})

                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='ta01ab',
                    attrs='status=processing',
                    **named,
                )

                (event,) = Journal(source).events
                written = (source / 'a-list.md').read_text(encoding='utf-8')
                t.assertEqual(written, A_LIST)
                t.assertEqual(event['type'], 'TaskUpdated')
                t.assertEqual(event['payload']['delta'], {})
                t.assertEqual(
                    event['payload']['attrs'], {'status': 'processing'}
                )

    def test_day(t) -> None:
        """The event records the given day, and no day where none is given."""
        cases = {
            'a day before the add of the task': ('2026-06-22', '2026-06-22'),
            'a day in the future': ('2027-01-04', '2027-01-04'),
            'a day in another ISO form': ('20260722', '2026-07-22'),
            'no day': (None, None),
        }
        for name, (given, recorded) in cases.items():
            with t.subTest(name):
                source = a_source(t)
                conf: Any = configured({'source_dir': str(source)})

                update_item(
                    conf,
                    TODAY_MORNING,
                    front_end='cli',
                    selector='ta01ab',
                    attrs='status=processing',
                    date=given,
                )

                (event,) = Journal(source).events
                t.assertEqual(event['payload'].get('date'), recorded)

    def test_new_title(t) -> None:
        """A new title goes on the line before the fields."""
        with t.subTest('the outer spaces of the title go'):
            an_id_choice(t).side_effect = 'nw01ab'
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            ret = update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A task with no id',
                title='  A new title ',
            )

            line = '- [ ] A new title [P:2] [ID:nw01ab]'
            t.assertEqual(
                (ret.entries, ret.path), ((line,), source / 'a-list.md')
            )

        with t.subTest('the text after a cleared field goes too'):
            source = a_source(t)
            dated = '- [ ] A [DUE:2026-09-01] task [P:1] [ID:ta01ab]'
            write_list(source, 'a-list', dated)
            conf = configured({'source_dir': str(source)})

            ret = update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                due='None',
                title='New',
            )

            line = '- [ ] New [P:1] [ID:ta01ab]'
            t.assertEqual(
                (ret.entries, ret.path), ((line,), source / 'a-list.md')
            )

    def test_written_lists(t) -> None:
        """An update writes what it names, and keeps every other line."""
        moved_block = [
            A_TASK.replace('[P:4]', '[P:5]'),
            '      A note that stays put.',
            A_CHILD,
            '  - [ ] A fieldless subtask',
        ]
        # Each case: the source, the inputs, the text of each list written.
        cases: dict[
            str,
            tuple[Callable[[TestCase], Path], dict[str, Any], dict[str, str]],
        ] = {
            'a move takes the whole block to the other list': (
                a_source,
                {
                    'selector': 'ta01ab',
                    'priority': '5',
                    'list_name': 'another-list',
                },
                {
                    'a-list': without(A_LIST, 4, 5, 6, 7),
                    'another-list': '\n'.join(
                        ['# Another list', '', '## Open', *moved_block, '']
                    ),
                },
            ),
            'a description replaces the description lines': (
                a_source,
                {'selector': 'ta01ab', 'description': DESCRIPTION},
                {
                    'a-list': with_lines(
                        without(A_LIST, 5), 5, DESCRIPTION_LINES
                    ),
                },
            ),
            'an empty description clears them': (
                a_source,
                {'selector': 'ta01ab', 'description': ''},
                {'a-list': without(A_LIST, 5)},
            ),
            'a task with none takes them before its children': (
                a_source,
                {'selector': 'rr01ab', 'description': DESCRIPTION},
                {'a-list': with_lines(A_LIST, 10, DESCRIPTION_LINES)},
            ),
            'an effort of an open task': (
                a_source,
                {'selector': 'ta01ab', 'loe': '3'},
                {'a-list': A_LIST.replace('[LOE:8]', '[LOE:3]')},
            ),
            'an effort of None clears it': (
                a_source,
                {'selector': 'ta01ab', 'loe': 'None'},
                {'a-list': A_LIST.replace(' [LOE:8]', '')},
            ),
            'an effort of a subtask': (
                a_stepped_source,
                {'selector': 'ps01ab', 'loe': '3'},
                {
                    'a-stepped-list': STEPPED_LIST.replace(
                        '[LOE:1] [ID:ps01ab]', '[LOE:3] [ID:ps01ab]'
                    ),
                },
            ),
            'a repeat of None clears it, the due date kept': (
                a_source,
                {'selector': 'rr01ab', 'repeat': 'None'},
                {'a-list': A_LIST.replace(' [REPEAT:7d]', '')},
            ),
            'a repeat on a subtask, the due date kept': (
                a_stepped_source,
                {'selector': 'ps01ab', 'repeat': '1w'},
                {
                    'a-stepped-list': STEPPED_LIST.replace(
                        '[LOE:1] [ID:ps01ab]',
                        '[LOE:1] [ID:ps01ab] [REPEAT:1w]',
                    ),
                },
            ),
            'and None clears the repeat of a subtask': (
                a_stepped_source,
                {'selector': 'rs01ab', 'repeat': 'None'},
                {'a-stepped-list': STEPPED_LIST.replace(' [REPEAT:7d]', '')},
            ),
            'a value the task holds is not written again': (
                a_fielded_source,
                {
                    'selector': 'ef01ab',
                    'priority': '2',
                    'tags': 'another-tag',
                    'description': 'A description line, indented by hand.',
                },
                {
                    'a-fielded-list': FIELDED_LIST.replace(
                        '[TAGS:a-tag]', '[TAGS:another-tag]'
                    ),
                },
            ),
            'a backslash in the tags is written as given': (
                a_fielded_source,
                {'selector': 'ef01ab', 'tags': r'a\nb'},
                {
                    'a-fielded-list': FIELDED_LIST.replace(
                        '[TAGS:a-tag]', r'[TAGS:a\nb]'
                    ),
                },
            ),
        }
        for name, (make_source, inputs, written) in cases.items():
            with t.subTest(name):
                source = make_source(t)
                conf: Any = configured({'source_dir': str(source)})
                before = files(source)

                update_item(conf, TODAY_MORNING, front_end='cli', **inputs)

                t.assertEqual(files(source), {**before, **written})

    def test_new_id(t) -> None:
        """A task with no id takes a new one, last on its line."""
        with t.subTest('a task with no id is given one'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})
            before = files(source)

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A task with no id',
                priority='5',
            )

            (event,) = Journal(source).events
            _, task_id = event['payload']['delta']['ID']
            line = f'- [ ] A task with no id [P:5] [ID:{task_id}]'
            text = A_LIST.replace(NO_ID_TASK, line)
            t.assertEqual(files(source), {**before, 'a-list': text})

        with t.subTest('a task with no id: the stream of its new id'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            ret = update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A subtask of it',
                due='2026-09-01',
            )

            (event,) = Journal(source).events
            (line,) = ret.entries
            t.assertEqual(event['stream_id'], f'task/{id_on(line)}')

        with t.subTest('a new id, against null'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            ret = update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A task with no id',
                priority='5',
            )

            (event,) = Journal(source).events
            (line,) = ret.entries
            t.assertEqual(
                event['payload']['delta'],
                {'P': ['2', '5'], 'ID': [None, id_on(line)]},
            )

        id_choice = an_id_choice(t)

        with t.subTest('a new id goes after the named fields'):
            id_choice.side_effect = 'nw01ab'
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A task with no id',
                due='2026-09-01',
            )

            (event,) = Journal(source).events
            # The journal line keeps the order of the delta.
            delta = list(event['payload']['delta'].items())
            in_order = [
                ('DUE', [None, '2026-09-01']),
                ('ID', [None, 'nw01ab']),
            ]
            t.assertEqual(delta, in_order)

        with t.subTest('a task with no id takes one after its new field'):
            id_choice.reset_mock()
            id_choice.side_effect = 'nw01ab'
            source = a_source(t)
            conf = configured({'source_dir': str(source)})
            before = files(source)

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='A task with no id',
                due='2026-09-01',
            )

            line = f'{NO_ID_TASK} [DUE:2026-09-01] [ID:nw01ab]'
            text = A_LIST.replace(NO_ID_TASK, line)
            t.assertEqual(files(source), {**before, 'a-list': text})

    def test_moved_task(t) -> None:
        """A move takes the task from its list to the list that it names."""
        with t.subTest('the list a move names'):
            source = a_source(t)
            conf: Any = configured({'source_dir': str(source)})

            ret = update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                list_name='another-list',
            )

            t.assertEqual(
                (ret.entries, ret.path),
                ((A_TASK,), source / 'another-list.md'),
            )

        with t.subTest('a move: the task as it was, in the list it left'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                priority='5',
                list_name='another-list',
            )

            (event,) = Journal(source).events
            t.assertEqual(event['payload']['snapshot']['list'], 'a-list')

        with t.subTest('a move: the list it leaves and the list it joins'):
            source = a_source(t)
            conf = configured({'source_dir': str(source)})

            update_item(
                conf,
                TODAY_MORNING,
                front_end='cli',
                selector='ta01ab',
                list_name='another-list',
            )

            (event,) = Journal(source).events
            t.assertEqual(
                event['payload']['delta'],
                {'list': ['a-list', 'another-list']},
            )
