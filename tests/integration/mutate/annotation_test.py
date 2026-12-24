"""Contract tests for Annotation, against real files."""

from os import utime
from unittest import TestCase

from battodo.mutate import Annotation
from battodo.selector import SelectionError

from .events import as_journaled, journaled
from .samples import (
    A_LIST,
    A_TASK,
    A_TASK_CHILDREN,
    NO_ID_TASK,
    TODAY,
    a_source,
    a_task,
    annotation_of,
    id_on,
)


class AnnotationTests(TestCase):
    """Contract tests for battodo.mutate.Annotation."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = a_source(t)
        t.an = annotation_of(t.source, '9o71lx')

    def test_write(t) -> None:
        with t.subTest('the list and the journal hold its values'):
            unidentified = annotation_of(t.source, 'A task with no id')

            unidentified.write()

            written = (t.source / 'a-list.md').read_text(encoding='utf-8')
            t.assertEqual(
                {t.source / 'a-list.md': written},
                unidentified.lists,
            )
            t.assertEqual(
                journaled(t.source),
                as_journaled(unidentified.events),
            )

        with t.subTest('a task with an id: the list is not written again'):
            source = a_source(t)
            path = source / 'a-list.md'
            # A known mtime, so a rewrite shows without a wait.
            utime(path, ns=(0, 0))
            noted = annotation_of(source, '9o71lx')

            noted.write()

            t.assertEqual(path.stat().st_mtime_ns, 0)
            t.assertEqual(journaled(source), as_journaled(noted.events))

    def test_lists(t) -> None:
        with t.subTest('a task with an id: the list as read'):
            ret = t.an.lists
            t.assertEqual(ret, {t.source / 'a-list.md': A_LIST})

        with t.subTest('a task with no id is given one'):
            unidentified = annotation_of(t.source, 'A task with no id')

            (text,) = unidentified.lists.values()

            stamp, _ = unidentified.events
            _, task_id = stamp.payload['delta']['ID']
            line = f'{NO_ID_TASK} [ID:{task_id}]'
            t.assertEqual(text, A_LIST.replace(NO_ID_TASK, line))

        with t.subTest('a subtask with no field is given one too'):
            fieldless = annotation_of(t.source, 'A fieldless subtask')

            (text,) = fieldless.lists.values()

            stamp, _ = fieldless.events
            _, task_id = stamp.payload['delta']['ID']
            line = '  - [ ] A fieldless subtask'
            t.assertEqual(
                text,
                A_LIST.replace(line, f'{line} [ID:{task_id}]'),
            )

        refused = {
            'a note that carries nothing, before the selector': (
                Annotation(a_task(t.source, 'nothing', TODAY), {}),
                ValueError,
                'nothing to note: give a note or an attribute',
            ),
            'a selector that names no open task': (
                annotation_of(t.source, 'nothing'),
                SelectionError,
                "no open task matches 'nothing'",
            ),
        }
        for name, (refusal, error, message) in refused.items():
            with t.subTest(name), t.assertRaisesRegex(error, message):
                _ = refusal.lists

    def test_entry(t) -> None:
        ret = t.an.entry
        t.assertEqual(ret, A_TASK)

    def test_events(t) -> None:
        with t.subTest('one TaskAnnotated, on the stream of the task'):
            ret = t.an.events
            t.assertEqual(
                ret,
                [
                    (
                        'TaskAnnotated',
                        'task/9o71lx',
                        {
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
                            'attrs': {'note': 'Waiting on the vendor'},
                        },
                    )
                ],
            )

        with t.subTest('a task with no id is stamped first, on its own'):
            unidentified = annotation_of(t.source, 'A task with no id')

            stamp, annotated = unidentified.events

            task_id = id_on(unidentified.entry)
            t.assertEqual(
                stamp,
                (
                    'TaskUpdated',
                    f'task/{task_id}',
                    {
                        'delta': {'ID': [None, task_id]},
                        'snapshot': {
                            'list': 'a-list',
                            'title': 'A task with no id',
                            'done': False,
                            'fields': {'P': '2'},
                        },
                    },
                ),
            )
            t.assertEqual(annotated.stream, f'task/{task_id}')

        with t.subTest('a subtask records where it sits'):
            child = annotation_of(t.source, 'A subtask of it')

            _, annotated = child.events

            t.assertEqual(
                annotated.payload['ancestry'],
                'A task > A subtask of it',
            )
