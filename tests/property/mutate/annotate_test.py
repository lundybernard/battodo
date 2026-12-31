"""Property tests for `annotate_item`."""

from typing import Any
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.lib import annotate_item
from battodo.parser import TodoDocument
from battodo.refusal import RefusalError

from ..task_test import Answer
from .completion import on_day, supplied_day
from .inputs import (
    Attributes,
    attribute_values,
    change_days,
    either,
    logs,
    supplied_attributes,
)
from .model import (
    SOURCE,
    Appended,
    Outcome,
    Source,
    attributes,
    configuration,
    foreseen,
    journal,
    list_selectors,
    new_ids,
    observed,
    path_of,
    reached,
    snapshot,
    source_lists,
    written,
)
from .reopening import named_open


class AnnotateItemTests(TestCase):
    """Property tests for battodo.lib.annotate_item."""

    maxDiff = None

    @given(st.data())
    def test_outcome(t, data: st.DataObject) -> None:
        lists = data.draw(source_lists())
        selector = data.draw(list_selectors(lists))
        log = data.draw(logs())
        given = data.draw(note_inputs())
        day = data.draw(change_days())
        before = Source(lists, log, [])
        found = named_open(before, selector)
        expected = foreseen(annotated, before, found, given, day)

        with written(before) as directory:
            conf = configuration(directory)
            ret = observed(
                annotate_item,
                conf,
                directory,
                selector=selector,
                text=given.note,
                attrs=given.text,
                date=day,
            )

        t.assertEqual(ret, expected)


def note_inputs() -> st.SearchStrategy['Attributes']:
    """The TEXT and `--attrs` of a note.

    Half the draws give a readable TEXT alone, so most notes reach the
    task; the rest are any attribute inputs, none at all among them.
    """
    alone = st.builds(Attributes, st.none(), attribute_values())
    return either(supplied_attributes(), alone)


def annotated(
    before: Source,
    found: Answer,
    given: 'Attributes',
    day: str | None,
) -> 'Outcome':
    """The note on the stream of the task, which changes nothing in it.

    A note that carries nothing is refused before the task is read. A
    task with no id is stamped first, on an event of its own. The event
    of the note carries the day given.
    """
    attrs = attributes(given)
    on = supplied_day('note date', day)
    if not attrs:
        raise RefusalError('nothing to note: give a note or an attribute')
    file, text, ancestry = reached(found)
    node = ancestry[-1]
    task_id = node.task_id or next(new_ids())
    doc = TodoDocument(text)
    events = []
    if not node.task_id:
        doc.set_field(node.raw_index, 'ID', task_id)
        stamp = {
            'delta': {'ID': [None, task_id]},
            'snapshot': snapshot(node, file),
        }
        events.append(Appended('TaskUpdated', f'task/{task_id}', stamp, file))
    payload: dict[str, Any] = {'snapshot': snapshot(node, file)}
    if len(ancestry) > 1:
        payload['ancestry'] = path_of(ancestry)
    payload['attrs'] = attrs
    if on:
        payload['date'] = on.isoformat()
    events.append(Appended('TaskAnnotated', f'task/{task_id}', payload, file))
    line = on_day(on, doc.lines[node.raw_index])
    lists = {**before.lists, file: doc.text}
    after = Source(lists, before.log, journal(before, events))
    return Outcome(f'{line}\n{SOURCE}/{file}', after)
