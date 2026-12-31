"""Property tests for the text that the terminal UI shows."""

from dataclasses import fields, replace
from datetime import UTC, datetime
from itertools import chain
from typing import Any
from unittest import TestCase
from unittest.mock import Mock, sentinel

from hypothesis import given
from hypothesis import strategies as st
from rich.cells import cell_len
from textual.style import Style
from textual.visual import RenderOptions

from battodo.lib import LastSubtaskError, RefusalError
from battodo.tui.addition import Addition
from battodo.tui.annotation import Annotation
from battodo.tui.app import TodoApp
from battodo.tui.closing import Closing
from battodo.tui.edit import Edit
from battodo.tui.form_page import AdditionPage, AnnotationPage, EditPage
from battodo.tui.history_event import HistoryEvent
from battodo.tui.history_page import HistoryPage
from battodo.tui.line_list import CellRow
from battodo.tui.models import (
    COLUMNS,
    HomePage,
    ListPage,
    TaskLine,
    with_notices,
)
from battodo.tui.question_page import QuestionPage
from battodo.tui.reopen_page import ReopenPage
from battodo.tui.reopening import Reopening
from battodo.tui.session import Answer, History, Note
from battodo.tui.task_page import (
    OutlineLine,
    TaskPage,
    cursor_position,
)
from battodo.tui.tests.pinned_labels import pin_labels
from battodo.tui.text import in_place

from .filter_model import HIDDEN, replaced, steered, steers

# A joiner, a non-joiner, two selectors, a skin tone, a vowel of Hangul and
# four marks, with the characters that they can follow, and one that shows
# nothing.
JOINING = (
    '\u200c\u200d\ufe0e\ufe0f🏽\u1161\u0301\u064e\u20e3\U0001e944\u061cیक👩❤1a'
)
# Random text seldom holds a character of one of these kinds, or markup.
CHARACTERS = st.one_of(
    st.characters(),
    st.characters(categories=['Cc', 'Zl', 'Zp']),
    st.characters(categories=['Cs']),
    st.sampled_from(HIDDEN).flatmap(
        lambda ends: st.characters(
            min_codepoint=ord(ends[0]), max_codepoint=ord(ends[1])
        )
    ),
    st.sampled_from(JOINING + '[]/\\='),
)
# Random text seldom joins two characters, or holds five marks in a row.
JOINED = st.text(st.sampled_from(JOINING), min_size=1)
PATHS = st.one_of(st.text(CHARACTERS, min_size=1), JOINED)
# Random text seldom holds a wide or a combining character, and it is seldom
# longer than a line.
WIDE = st.text(st.sampled_from('Ａ漢e\u0301\u200d\ufe0f👩🚒🇫🇷 '))
TEXTS = st.one_of(
    st.text(CHARACTERS),
    JOINED,
    WIDE,
    st.builds(lambda text: text * 200, st.text(CHARACTERS, max_size=9)),
)
# Few ids, so that two reads share some. A task without one has the id None.
OUTLINES = st.lists(
    st.builds(
        OutlineLine,
        st.none() | st.sampled_from('abcdefgh'),
        text=st.just('A step'),
        depth=st.just(0),
        is_open=st.booleans(),
        closing=st.just(Closing('a-list', '', 'A step', scratch=False)),
        edit=st.just(sentinel.edit),
    ),
    min_size=1,
)
# The least width that shows each column.
MIN_WIDTH = 46


class TodoAppTests(TestCase):
    """Property tests for battodo.tui.app.TodoApp."""

    @given(PATHS)
    def test_header(t, path: str) -> None:
        session = Mock(spec=['source_dir'], source_dir=path)
        app = TodoApp(session)

        ret = app.format_title(app.title, app.sub_title)

        t.assertEqual(ret.plain, f'battodo — {replaced(path)}')


class PageTests(TestCase):
    """Property tests for the pages of the terminal UI."""

    def setUp(t) -> None:
        pin_labels(t)

    @given(TEXTS, TEXTS, TEXTS, TEXTS)
    def test_lines(
        t, title: str, due: str, list_name: str, message: str
    ) -> None:
        view = a_view(a_row(title, due), list_name, message)

        for page in (
            HomePage(view, every_list=False),
            HomePage(view, every_list=True),
            ListPage(view, list_name),
        ):
            shown = [page.banner, page.heading, page.note]
            for line in page.lines:
                shown += (
                    line.cells if isinstance(line, TaskLine) else [line.text]
                )

            t.assertEqual([text for text in shown[1:] if steered(text)], [])
            # A page has one line for the warning and one for the refusal.
            t.assertFalse(steered(shown[0].replace('\n', '', 1)))
            t.assertIn(replaced(title), ''.join(shown))
            t.assertIn(f'{replaced(due)} (+)', shown)

    @given(TEXTS, TEXTS, TEXTS, TEXTS, TEXTS)
    def test_task(
        t, title: str, field: str, list_name: str, text: str, message: str
    ) -> None:
        row = a_row(title, field, text)
        view = a_view(row, list_name, message)
        (line,) = ListPage(view, list_name).lines
        assert isinstance(line, TaskLine)
        notes: tuple[Note, ...] = (Note(NOW.date(), text),)

        page = TaskPage(view, line.key, Answer(notes, (message,), message))

        t.assertEqual(page.heading, replaced(title))
        t.assertFalse(steered(page.banner.replace('\n', '')))
        blocks = {block.title: block.entries for block in page.blocks}
        t.assertEqual(blocks['Fields'][0].text, replaced(list_name))
        steps = [line.entry for line in page.outline]
        t.assertEqual(len(steps), 1)
        for entry in chain(*blocks.values(), steps, page.notes):
            t.assertFalse(steered(entry.text.replace('\t', '')))
        for entries, mark in (
            (blocks.get('Description', ()), '  '),
            (page.notes, f'{NOW.date()}  '),
        ):
            marks = [entry.mark for entry in entries]
            lines = [entry.text for entry in entries]
            # No line of the text stands without a mark or an indent.
            t.assertEqual(marks[:1], [mark][: len(marks)])
            t.assertEqual(''.join(marks[1:]).strip(), '')
            t.assertEqual('\n'.join(lines), replaced(text, but='\n\t'))
        # A write takes the stored values, which no filter changes.
        managing = page.managing('done', message)
        assert managing
        stored = (
            *(managing.list_name, managing.task_id, managing.title),
            *(managing.text('due'), managing.subtasks, managing.added),
        )
        t.assertEqual(stored, (list_name, field, title, field, 1, field))
        (step,) = page.outline
        ret = (step.edit.list_name, step.edit.task_id, step.edit.title)
        t.assertEqual(ret, (list_name, field, title))

    @given(TEXTS, TEXTS, TEXTS)
    def test_history(t, title: str, text: str, name: str) -> None:
        event = HistoryEvent(
            day=f'{NOW.date()}',
            kind=text,
            reopen=False,
            closes=False,
            changes={name: (text, None), 'title': (None, text)},
            attrs={'note': text, name: text},
            actor=text,
            front_end=name,
        )

        answer = Answer(History(title, (event,)), (text,), name)
        page = HistoryPage(answer)

        (block,) = page.blocks
        writer = {
            (True, True): f' · {text}, {name}',
            (True, False): f' · {text}',
            (False, True): f' · via {name}',
            (False, False): '',
        }[bool(text), bool(name)]
        t.assertEqual(block.writer, replaced(writer))
        heading = f'History: {title}' if title else 'History'
        t.assertEqual(page.heading, replaced(heading))
        t.assertFalse(steered(block.headline))
        t.assertRegex(block.headline, r"""^Unknown event (['"]).*\1$""")
        t.assertFalse(steered(page.banner.replace('\n', '')))
        for line in block.details:
            t.assertFalse(steered(line.text.replace('\t', '')))
        details = '\n'.join(line.text for line in block.details)
        t.assertIn(replaced(text, but='\n\t'), details)

    @given(TEXTS, TEXTS, TEXTS, TEXTS, TEXTS)
    def test_question(
        t, title: str, task_id: str, list_name: str, due: str, actor: str
    ) -> None:
        last = LastSubtaskError(actor, title, repeats=True, subtask_count=1)
        closing = Closing(list_name, task_id, title, False, due, last=last)

        page = QuestionPage(closing, actor)

        parent, parent_id, *rest = page.entries
        texts = [entry.text for entry in rest]
        values = (list_name, task_id, title, due or '-', '0 open', actor)
        t.assertEqual(texts[:6], [replaced(text) for text in values])
        t.assertEqual(len(texts), 8)
        names = [parent.text, parent_id.text]
        t.assertEqual(
            names, [replaced(name or '-') for name in (actor, title)]
        )

    @given(TEXTS, TEXTS, TEXTS, TEXTS, TEXTS)
    def test_reopen_question(
        t, title: str, task_id: str, list_name: str, group: str, actor: str
    ) -> None:
        reopening = Reopening(list_name, task_id, title, (group,))

        page = ReopenPage(reopening, actor)

        texts = [entry.text for entry in page.entries]
        values = (list_name, task_id, title, group, actor)
        t.assertEqual(texts[:5], [replaced(text) for text in values])
        t.assertEqual(len(texts), 7)

    @given(TEXTS, TEXTS, TEXTS)
    def test_form(t, list_name: str, title: str, actor: str) -> None:
        addition = Addition(list_name)
        page = AdditionPage(addition, actor, sentinel.write)
        task = specced(task_id='ab12cd', title=title)
        subtask = addition.below(list_name, task)
        subtask_page = AdditionPage(subtask, actor, sentinel.write)

        (target,) = page.target.entries
        targets = [entry.text for entry in subtask_page.target.entries]
        writer, *_ = page.writer.entries

        t.assertEqual(target.text, replaced(list_name))
        t.assertEqual(targets, [replaced(title), replaced(list_name)])
        t.assertEqual(writer.text, replaced(actor))

    @given(TEXTS, TEXTS, TEXTS)
    def test_note(t, list_name: str, title: str, text: str) -> None:
        task = specced(task_id='ab12cd', title=title)
        annotation = Annotation.of_task(list_name, task)

        page = AnnotationPage(annotation, 'agent', sentinel.write)
        filled = page.filled({'text': text})

        targets = [entry.text for entry in page.target.entries]
        t.assertEqual(targets, [replaced(title), replaced(list_name)])
        # A write takes the text of the field, which no filter changes.
        t.assertEqual(filled.change.text, text)

    @given(TEXTS, TEXTS, TEXTS, TEXTS)
    def test_edit(
        t, list_name: str, title: str, value: str, actor: str
    ) -> None:
        values = dict.fromkeys(('DUE', 'P', 'TAGS', 'LOE', 'REPEAT'), value)
        task = specced(
            task_id='ab12cd', title=title, fields=values, description=value
        )
        for is_subtask, left_out in ((False, ()), (True, ('priority',))):
            edit = Edit.of_task(list_name, task, is_subtask=is_subtask)

            page = EditPage(edit, actor, sentinel.write)

            targets = [entry.text for entry in page.target.entries]
            t.assertEqual(targets, [replaced(title), replaced(list_name)])
            # A write takes the texts of the fields, which no filter changes.
            texts = [field.text for field in page.fields]
            t.assertEqual(texts, [title, *[value] * (len(texts) - 1)])
            names = [field.name for field in page.fields]
            stored = [field.name for field in fields(edit.stored)]
            t.assertEqual(
                names, [name for name in stored if name not in left_out]
            )

    @given(TEXTS)
    def test_field(t, text: str) -> None:
        ret = in_place(text)

        t.assertEqual(
            ret,
            ''.join(
                '\ufffd' if steers(text, place) else character
                for place, character in enumerate(text)
            ),
        )

    @given(TEXTS, TEXTS, TEXTS)
    def test_notices(t, title: str, field: str, message: str) -> None:
        closing = Closing('a-list', 'ab12cd', title, scratch=False)
        addition = Addition(field, title)
        task = specced(task_id=None, title=message)
        subtask = addition.below(title, task)
        note = Annotation(field, '', title, message)
        refusal = RefusalError(message, field=field)
        receipt = specced(
            task=specced(due=field),
            task_id=field,
            entries=('a line', 'another line'),
            warnings=(message,),
        )
        due = {'DUE': field}
        stored = specced(title=title, task_id='', fields=due, description=None)
        edit = replace(Edit.of_task('a-list', stored), title='A task', due='')
        changed = specced(
            title=message, task_id='', fields=due, description=field
        )
        edited = specced(task=changed, warnings=(message,))
        ticked = OutlineLine(None, title, 0, False, closing, edit, None)
        tick = replace(closing, above=(field,))
        last = LastSubtaskError(field, None, repeats=True, subtask_count=1)
        reopening = Reopening('a-list', 'ab12cd', title, (field,))
        for notice in (
            addition.progress,
            *addition.after_write(receipt).notices,
            *addition.after_refusal(refusal).messages,
            *addition.after_failure(ValueError(message)).messages,
            subtask.refusal,
            *subtask.after_write(receipt).notices,
            *subtask.after_refusal(last).messages,
            *subtask.after_change().messages,
            *subtask.after_failure(ValueError(message)).messages,
            note.refusal,
            note.progress,
            *note.after_write(receipt).notices,
            *note.after_refusal(refusal).messages,
            *note.after_change().messages,
            *note.after_failure(ValueError(message)).messages,
            edit.refusal,
            ticked.edit_refusal,
            ticked.note_refusal,
            edit.progress,
            *edit.after_write(edited).notices,
            *edit.after_refusal(refusal).messages,
            *edit.after_change().messages,
            *edit.after_failure(ValueError(message)).messages,
            closing.progress,
            *closing.after_write(receipt).notices,
            *closing.after_change(title).messages,
            *closing.after_refusal(refusal).messages,
            *closing.after_failure(ValueError(message)).messages,
            *tick.after_write(receipt, specced(due=message)).notices,
            *tick.after_refusal(last).messages,
            reopening.progress,
            *reopening.after_write(receipt).notices,
            *reopening.after_change().messages,
            *reopening.after_refusal(refusal).messages,
            *reopening.after_failure(ValueError(message)).messages,
            message,
        ):
            ret = with_notices([notice], '')

            t.assertFalse(steered(ret))
            # The mark of the cut comes on top of the limit.
            t.assertLessEqual(len(ret), 501)


class CursorPositionTests(TestCase):
    """Property tests for battodo.tui.task_page.cursor_position."""

    @given(OUTLINES, OUTLINES, st.data())
    def test_line(
        t,
        before: list[OutlineLine],
        lines: list[OutlineLine],
        data: st.DataObject,
    ) -> None:
        position = data.draw(st.integers(0, len(before) - 1))
        task_id = before[position].task_id

        start = cursor_position(lines, (), position)
        ret = cursor_position(lines, before, position)

        t.assertIn(start, range(len(lines)))
        t.assertIn(ret, range(len(lines)))
        if task_id and task_id in [line.task_id for line in lines]:
            t.assertEqual(lines[ret].task_id, task_id)


class CellRowTests(TestCase):
    """Property tests for battodo.tui.line_list.CellRow."""

    @given(
        st.lists(TEXTS, min_size=len(COLUMNS), max_size=len(COLUMNS)),
        st.integers(MIN_WIDTH, 200),
    )
    def test_render_strips(t, texts: list[str], width: int) -> None:
        row = CellRow(tuple(replaced(text) for text in texts))
        options = RenderOptions(
            lambda _: Style.null(), {'text_wrap': 'nowrap'}
        )

        (strip,) = row.render_strips(width, 1, Style.null(), options)

        t.assertEqual(strip.cell_length, width)
        t.assertEqual(cell_len(strip.text), width)


NOW = datetime(2026, 8, 5, 10, 30, tzinfo=UTC)


def a_row(title: str, field: str = '', text: str = '') -> Mock:
    """A row of a view, with `field` in each text field of its task."""
    values: dict[str, Any] = {
        'title': title,
        'done': False,
        'loe': 8,
        'due': field,
        'earliest_due': field,
        'repeat': field,
        'tags': [field],
        'added': field,
        'task_id': field,
        'fields': {'DUE': field},
    }
    step = specced(**values, description=None, children=[], open_subtasks=[])
    return specced(
        task=specced(
            **values, description=text, children=[step], open_subtasks=[step]
        ),
        rank=6.0,
        priority=3.0,
        subtasks=1,
        due_label=field,
        due_below=True,
        overdue=True,
    )


def a_view(row: Mock, list_name: str, message: str) -> Answer[Any]:
    """A view of one list with `message` as a warning and as a refusal."""
    todo_list = specced(
        name=list_name,
        todo=specced(parked=False),
        rows=[row],
        shown=[row],
        hidden=1,
    )
    selection = specced(
        now=NOW,
        active={list_name},
        empty=False,
        categories=[todo_list],
        every_category=[todo_list],
    )
    return Answer(selection, (message,), message)


def specced(**values: Any) -> Mock:
    """A mock with the attributes `values` and no other one."""
    mock = Mock(spec=list(values))
    # `name` as a keyword of the constructor names the mock itself.
    mock.configure_mock(**values)
    return mock
