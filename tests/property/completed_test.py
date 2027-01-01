"""Property tests for the completed log, driven by Hypothesis.

Each case writes one record through the writer `battodo.mutate` uses,
appends it to a real log, and reads the log back through the digest.
The expected record derives from the drawn task, never from the code
under test. One more case writes any text into the log, and reads the text
form of the digest.
"""

from datetime import date, datetime
from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.completed import Digest, Record
from battodo.completed_log import COMPLETED_LOG, CompletedLog
from battodo.journal import COMPLETED_EVENT, Event
from battodo.mutate.changeset import LogEntry
from battodo.mutate.task_event import TaskEvent
from battodo.parser import Ancestry, TaskNode
from battodo.present import DigestView
from tests.digests import UTC_MORNING
from tests.sources import temporary_source

from .mutate.fields import SCHEMA_FIELDS
from .mutate.inputs import ATTRIBUTE_KEY
from .shown_text_test import controls
from .strategies import grammar

# Title text an attribute syntax could claim: the separator, `=`, a
# comma before a key, and an attribute block or a JSON object that
# does not end the line.
CLAIMED = [' | ', '=', ', a_key=', '[attrs:{"a": "b"}', '{"a_key": "1"}']
# Value text a block could end at or be read from.
ENDINGS = [']', '"', '\\', '"}]', '[attrs:{}]', ', a_key=5']


def stored_texts(but: str) -> st.SearchStrategy[str]:
    """Any text that one field of the log can hold, without `but`.

    Random text seldom holds a control character, so half the draws do.
    """
    text = st.characters(codec='utf-8', exclude_characters=but)
    control = st.characters(categories=['Cc'], exclude_characters=but)
    return st.text(st.one_of(control, text))


class LogEntryTests(TestCase):
    """Property tests for battodo.mutate.changeset.LogEntry, read back."""

    maxDiff = None

    @given(st.data())
    def test_text(t, data: st.DataObject) -> None:
        title_paths = st.lists(record_titles(), min_size=1, max_size=3)
        titles = data.draw(title_paths)
        fields = data.draw(schema_fields())
        attrs = data.draw(attribute_maps())
        day = data.draw(st.dates())
        logged = stand_in(titles, fields, day, attrs)
        expected = Record(day, 'a-list', shown(titles), attrs)

        with temporary_source() as source:
            line = LogEntry(logged).text
            now = datetime.combine(day, datetime.min.time())
            with CompletedLog(source).appended([line]):
                ret = Digest(source, now, period='today').records

        t.assertEqual(ret, [expected])


class DigestViewTests(TestCase):
    """Property tests for battodo.present.DigestView, on any stored text."""

    @given(stored_texts('\n\r|'), stored_texts('\n'))
    def test_text(t, name: str, title: str) -> None:
        with temporary_source() as source:
            line = f'2026-08-05 | a{name} | DONE | A{title}\n'
            (source / COMPLETED_LOG).write_bytes(line.encode())
            digest = Digest(source, UTC_MORNING, period='today')

            ret = DigestView(digest).text

        t.assertEqual(len(digest.records), 1)
        t.assertEqual(controls(ret), {'\n'})


def record_titles() -> st.SearchStrategy[str]:
    """A title, rich in the text an attribute syntax could claim.

    No bracket of a piece closes an attribute block, so no title ends
    the line as one would.
    """
    pieces = st.one_of(st.sampled_from(CLAIMED), grammar.titles)
    titles = st.lists(pieces, min_size=1, max_size=4).map(''.join)
    return titles.filter(str.strip)


def schema_fields() -> st.SearchStrategy[dict[str, str]]:
    """The SCHEMA.md fields of a task, each left off or given a value."""
    return st.dictionaries(
        st.sampled_from(SCHEMA_FIELDS),
        grammar.field_values,
        max_size=3,
    )


def attribute_maps() -> st.SearchStrategy[dict[str, str]]:
    """Up to four attributes, each value on one line.

    A value holds any other character, `]`, `"` and a comma before a
    key among them: the text of `--note` never runs through the split.
    """
    text = st.text(
        st.characters(codec='utf-8', exclude_characters='\n\r'),
        min_size=1,
        max_size=6,
    )
    pieces = st.one_of(st.sampled_from(ENDINGS), text)
    values = st.lists(pieces, min_size=1, max_size=4).map(''.join)
    keys = st.from_regex(ATTRIBUTE_KEY, fullmatch=True)
    return st.dictionaries(keys, values, max_size=4)


def stand_in(
    titles: list[str],
    fields: dict[str, str],
    day: date,
    attrs: dict[str, str],
) -> Event:
    """The close of the last of `titles`, which carries `fields`."""
    tasks = [
        TaskNode(index, index * 2, False, title, {'LOE': '1'})
        for index, title in enumerate(titles)
    ]
    tasks[-1].fields = fields
    return TaskEvent(
        COMPLETED_EVENT,
        'zz01ab',
        tasks[-1],
        'a-list',
        path=Ancestry(tasks).path,
        attrs=attrs,
        day=day,
    ).event


def shown(titles: list[str]) -> str:
    """The path of `titles` as a digest shows it: spaces collapsed."""
    path = ' > '.join(titles)
    return ' '.join(path.split())
