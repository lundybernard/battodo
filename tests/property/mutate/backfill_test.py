"""Property tests for `backfill_items`."""

from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import backfill_items
from battodo.parser import TaskNode, TodoDocument, parse_date

from ..strategies import TODAY
from .model import (
    Appended,
    Outcome,
    Source,
    configuration,
    foreseen,
    journal,
    new_ids,
    observed,
    snapshot,
    source_lists,
    written,
)


class BackfillItemsTests(TestCase):
    """Property tests for battodo.lib.backfill_items."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        before = Source(lists, None, [])
        expected = foreseen(backfilled, before)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(backfill_items, conf, directory)

        t.assertEqual(ret, expected)


def backfilled(before: Source) -> 'Outcome':
    """Every open top-level task with no add date, stamped with TODAY.

    A task whose due date does not read is left alone. A list with
    nothing to stamp is not written.
    """
    new = new_ids()
    lists = dict(before.lists)
    stamped: dict[str, list[str]] = {}
    events = []
    for name in sorted(before.lists):
        doc = TodoDocument(before.lists[name])
        titles = []
        for task in doc.tasks:
            if not undated(task):
                continue
            task_id = task.task_id or next(new)
            doc.set_field(task.raw_index, 'ADDED', TODAY.isoformat())
            if not task.task_id:
                doc.set_field(task.raw_index, 'ID', task_id)
            titles.append(task.title)
            payload = {
                'delta': {'ADDED': [None, TODAY.isoformat()]},
                'snapshot': snapshot(task, name),
                'backfilled': True,
            }
            events.append(
                Appended('TaskAdded', f'task/{task_id}', payload, name)
            )
        if titles:
            lists[name] = doc.text
            stamped[name] = titles
    answer = '\n'.join(
        f'{name}: stamped {len(titles)}' for name, titles in stamped.items()
    )
    after = Source(lists, before.log, journal(before, events))
    return Outcome(answer or 'nothing to backfill', after)


def undated(task: TaskNode) -> bool:
    """An open top-level task with no add date, whose due date reads."""
    if task.done or task.indent or task.added:
        return False
    due = task.fields.get('DUE')
    return due is None or parse_date(due) is not None
