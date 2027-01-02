"""What the terminal UI reads of btodo, and what it writes.

This module imports no Textual.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from functools import cached_property, partial
from pathlib import Path
from typing import Any, Generic, TypeVar

from batconf import Configuration

# battodo.lib gives no name of the writer before a write.
from ..author import Author
from ..conf import current_time
from ..history import TaskHistory
from ..lib import (
    FrontEnd,
    LastSubtaskError,
    RefusalError,
    add_item,
    add_subtask,
    annotate_item,
    complete_item,
    get_history,
    get_item,
    get_journal_warning,
    get_list_warnings,
    get_lists,
    get_view,
    update_item,
)

# battodo.lib gives no path of the source.
from ..lists import source_path
from ..parser import TaskNode
from ..receipt import TaskReceipt
from ..view import Selection
from .addition import Addition
from .annotation import Annotation
from .closing import Closing
from .edit import Edit
from .history_event import HistoryEvent
from .managing import Managing
from .outcome import Change, Outcome
from .reopening import Reopening
from .text import error_text

T = TypeVar('T')
# A change that a new read of the source must find again.
C = TypeVar('C', Addition, Annotation, Edit, Managing, Reopening)
# A change that holds the fields of a stored task.
E = TypeVar('E', Edit, Managing)
# What each record of this program names as its front end.
_FRONT_END: FrontEnd = 'tui'


class Session:
    """The source that one configuration names, its last read and write."""

    def __init__(self, conf: Configuration) -> None:
        self._conf = conf
        self._running: Change | None = None
        self._messages: tuple[str, ...] = ()

    @property
    def source_dir(self) -> Path:
        """The absolute path of the source, with no link in it.

        Raises
        ------
        ValueError
            The configuration names the source by an old name.
        RuntimeError
            The path starts with `~`, and no home directory is known for it.
        """
        return source_path(self._conf).expanduser().resolve()

    @cached_property
    def view(self) -> 'Answer[Selection]':
        """Every list, and what a view shows of each.

        Every screen reads this one answer until `read_again`.
        """
        return self._answer('get_view', self._selection)

    def _selection(self, now: datetime) -> Selection:
        """The selection at `now`, with the rows of every list computed.

        A list that a view leaves out can hold an error too, and a screen
        that opens the list has no answer to carry it.
        """
        selection = get_view(self._conf, now, show_all=False)
        for category in selection.every_category:
            _ = category.rows
        return selection

    def read_again(self) -> None:
        """Drop the view, so that its next reader reads the source.

        The messages of the last write go too.
        """
        self.__dict__.pop('view', None)
        self._messages = ()

    def notes(self, task_id: str | None) -> 'Answer[tuple[Note, ...]]':
        """The notes that the journal holds for one task, the newest first.

        Parameters
        ----------
        task_id : str or None
            The id of the task. A task without one has no notes.

        Returns
        -------
        Answer[tuple[Note, ...]]
            The notes of the task with exactly this id.
        """
        if not task_id:
            return Answer(())
        return self._answer(
            'get_history', lambda now: self._recorded_notes(now, task_id)
        )

    def _recorded_notes(
        self, now: datetime, task_id: str
    ) -> tuple['Note', ...]:
        """The notes at `now`, or none for a task that has no history."""
        history = self._task_history(now, task_id)
        if history is None:
            return ()
        # A damaged record can hold a value that is no text.
        return tuple(
            Note(entry.day, f'{entry.attrs["note"]}')
            for entry in history.entries
                if 'note' in entry.attrs
        )  # fmt: skip

    def _task_history(self, now: datetime, task_id: str) -> TaskHistory | None:
        """The history at `now`, or None where the journal holds none."""
        try:
            return get_history(
                self._conf, now, selector=task_id, exact_id=True
            )
        except RefusalError as error:
            if error.field == 'selector':
                return None
            raise

    def history(self, task_id: str) -> 'Answer[History]':
        """Each event that the journal holds for one task, the newest first.

        Parameters
        ----------
        task_id : str
            The id of the task, open or closed.

        Returns
        -------
        Answer[History]
            The history of the task with exactly this id.
        """
        return self._answer(
            'get_history', lambda now: self._recorded_history(now, task_id)
        )

    def _recorded_history(self, now: datetime, task_id: str) -> 'History':
        """The history at `now`, each stored value as a text.

        A page that reads a damaged record has no answer to carry the error.
        """
        history = self._task_history(now, task_id)
        if history is None:
            return History('', ())
        events = tuple(map(HistoryEvent.of_entry, history.every_entry))
        return History(f'{history.title or ""}', events)

    def _answer(self, call: str, read: Callable[[datetime], T]) -> 'Answer[T]':
        """What `read` gives, after the warnings on `call`.

        `call` is the function of `battodo.lib` that `read` calls. An error
        of any type becomes the refusal of the answer, so no read ends the
        program with a traceback.
        """
        warnings: tuple[str, ...] = ()
        try:
            warnings = self._warnings(call)
            return Answer(read(self._now), warnings)
        except Exception as error:  # noqa: BLE001
            return Answer(None, warnings, error_text(error))

    @cached_property
    def actor(self) -> str:
        """The name in each record of this program: one read serves them all.

        Raises
        ------
        RefusalError
            No record can hold the configured name.
        """
        return Author.from_config(self._conf, _FRONT_END).actor

    @property
    def notices(self) -> tuple[str, ...]:
        """What every screen says of the write that runs, or of the last one.

        A new read by the user drops the messages of the last one.
        """
        if self._running:
            return (self._running.progress,)
        return self._messages

    @property
    def writes(self) -> bool:
        """Whether a write runs."""
        return self._running is not None

    def accepts(self, change: Closing | Reopening) -> bool:
        """Whether the user can confirm a change. The notices say why not."""
        return self._accepts(change, change.require_id)

    def accepts_form(self, change: Change) -> bool:
        """Whether the form of a change can open. The notices say why not."""
        return self._accepts(change)

    def _accepts(self, change: Change, *checks: Callable[[], None]) -> bool:
        """Whether a write can start, by each of `checks` and the actor."""
        if self._running:
            return False
        self._messages = ()
        try:
            for check in checks:
                check()
            _ = self.actor
        # A typed value of the configuration can fail with any type of error.
        except Exception as error:  # noqa: BLE001
            self._messages = change.after_refusal(error).messages
        return not self._messages

    def begin(self, change: Change) -> bool:
        """Note that the write of a change runs, unless another one runs.

        The answer says whether the caller can start the write.
        """
        if self._running:
            return False
        self._running = change
        return True

    def add(self, addition: Addition) -> Outcome:
        """Write a new task, with the fields that the user filled.

        It can run in a thread beside the screens, as `close` can. A subtask
        needs its parent as the UI last read it. The comparison and the write
        are two steps: a parent that gets another title or another list
        between them still gets the subtask, by its exact id.
        """
        return self._send(addition, self._found_addition, self._write_addition)

    def _send(
        self,
        change: C,
        find: Callable[[C], C],
        write: Callable[[C], TaskReceipt],
        **given: Any,
    ) -> Outcome:
        """Write a change, if a new read finds the same one.

        `find` gives the change as the new read holds it. `given` holds what
        the change needs beside the receipt to say what the write did.
        """
        try:
            found = find(change)
        except Exception as error:  # noqa: BLE001
            return change.after_refusal(error)
        if found != change:
            return found.after_change()
        # `found` is equal. A `Managing` also knows the tasks above it now.
        try:
            receipt = write(found)
        except RefusalError as error:
            return found.after_refusal(error)
        except Exception as error:  # noqa: BLE001
            return found.after_failure(error)
        return found.after_write(receipt, **given)

    def _found_addition(self, addition: Addition) -> Addition:
        """The same new task, below its parent as a new read holds it."""
        if addition.parent is None:
            return addition
        item = get_item(
            self._conf,
            self._now,
            selector=addition.parent.task_id,
            exact_id=True,
        )
        return addition.below(item.category, item.node)

    def _write_addition(self, addition: Addition) -> TaskReceipt:
        """Write a subtask of the exact parent, or else a top-level task."""
        if addition.parent:
            return add_subtask(
                self._conf,
                self._now,
                front_end=_FRONT_END,
                selector=addition.parent.task_id,
                title=addition.title,
                due=addition.due or None,
                tags=addition.tags or None,
                loe=addition.loe or None,
                repeat=addition.repeat or None,
                description=addition.description or None,
                exact_id=True,
            )
        return add_item(
            self._conf,
            self._now,
            front_end=_FRONT_END,
            list_name=addition.list_name,
            title=addition.title,
            due=addition.due or None,
            priority=addition.priority or None,
            tags=addition.tags or None,
            loe=addition.loe or None,
            repeat=addition.repeat or None,
            description=addition.description or None,
        )

    def edit(self, edit: Edit) -> Outcome:
        """Write the fields of a task that the user changed.

        It can run in a thread beside the screens, as `close` can. A task that
        another writer changed after the last read of the UI stays as it is.
        The comparison and the write are two steps: a change between them
        stays, but for a field that the user changed too.
        """
        return self._send(edit, self._found_edit, self._write_edit)

    def _found_edit(self, edit: E) -> E:
        """The same change to the task as a new read holds it."""
        item = get_item(
            self._conf, self._now, selector=edit.task_id, exact_id=True
        )
        return edit.over(item.category, item.node)

    def _write_edit(self, edit: Edit, **given: Any) -> TaskReceipt:
        """Write the changed fields of the exact task, if it is open.

        `given` holds the note, the attributes and the day of the record, if
        the change has them.

        The library has no word that clears a title or a priority, so it
        refuses an empty one.
        """
        return update_item(
            self._conf,
            self._now,
            front_end=_FRONT_END,
            selector=edit.task_id,
            title=edit.given('title', empty=''),
            due=edit.given('due'),
            priority=edit.given('priority', empty=''),
            tags=edit.given('tags'),
            loe=edit.given('loe'),
            repeat=edit.given('repeat'),
            description=edit.given('description'),
            reopen=False,
            **given,
        )

    def manage(self, managing: Managing) -> Outcome:
        """Close a task, or change it and keep it open, by one call.

        It can run in a thread beside the screens, as `close` can. A task that
        another writer changed after the last read of the UI stays as it is.
        The comparison and the write are two steps, as in `edit`. The close of
        a last subtask needs a second call, with the question in `asked`.
        """
        return self._send(
            managing,
            self._found_managing,
            self._write_managing,
            today=self.today,
            reopened=self._reopened,
        )

    def _found_managing(self, managing: Managing) -> Managing:
        """The same request, for the task and those above it in a new read."""
        found = self._found_edit(managing)
        return found.below(self._above(managing.task_id))

    def _write_managing(self, managing: Managing) -> TaskReceipt:
        """Write the outcome of the exact task, if it is open."""
        note, attrs = managing.given_note, managing.given_attrs
        if managing.end.closes:
            if managing.close_refusal:
                raise RefusalError(managing.close_refusal)
            return self._complete(
                managing.closing,
                managing.asked or managing.closing,
                date=managing.date,
                note=note,
                attrs=attrs,
            )
        # Details can hold a state, and a change of state is an update.
        if managing.edit.is_changed or attrs:
            return self._write_edit(
                managing.edit, note=note, attrs=attrs, date=managing.date
            )
        return annotate_item(
            self._conf,
            self._now,
            front_end=_FRONT_END,
            selector=managing.task_id,
            text=note,
            date=managing.date,
            exact_id=True,
        )

    def annotate(self, annotation: Annotation) -> Outcome:
        """Write a new note on a task, if the task is open and unchanged.

        It can run in a thread beside the screens, as `close` can. A new read
        first compares the title and the list of the task. A task that changes
        between that read and the write still gets the note, by its exact id.
        """
        return self._send(
            annotation, self._found_annotation, self._write_annotation
        )

    def _found_annotation(self, annotation: Annotation) -> Annotation:
        """The same note, on its task as a new read holds it."""
        item = get_item(
            self._conf, self._now, selector=annotation.task_id, exact_id=True
        )
        return Annotation.of_task(
            item.category,
            item.node,
            annotation.text,
            is_subtask=annotation.is_subtask,
        )

    def _write_annotation(self, annotation: Annotation) -> TaskReceipt:
        """Write the note on the exact task."""
        return annotate_item(
            self._conf,
            self._now,
            front_end=_FRONT_END,
            selector=annotation.task_id,
            text=annotation.text,
            exact_id=True,
        )

    def reopen(self, reopening: Reopening) -> Outcome:
        """Open a ticked subtask again, below a top-level task that is open.

        It can run in a thread beside the screens, as `close` can. The
        comparison and the write are two steps: if another writer closes the
        top-level task between them, the write opens that task too, unless
        it repeats.
        """
        return self._send(
            reopening, self._found_reopening, self._write_reopening
        )

    def _found_reopening(self, reopening: Reopening) -> Reopening:
        """The same reopen, by a new read of the one line with its id.

        A closed top-level task has no row, so no line below it is found.
        """
        lines = self._lines(reopening.task_id)
        if [ancestry[-1].done for _, ancestry in lines] != [True]:
            raise RefusalError(
                'it is not a ticked subtask of an open task any more, or '
                'another line has its id'
            )
        return Reopening.of_task(*lines[0])

    def _lines(self, task_id: str) -> list[tuple[str, list[TaskNode]]]:
        """Each line with this id, at or below an open task.

        A line is the name of its list and the tasks down to it, the
        top-level one first.
        """
        return [
            (category.name, ancestry)
            for category in get_lists(self._conf, self._now)
            for row in category.rows
            for ancestry in row.task.ancestries
                if ancestry[-1].task_id == task_id
        ]  # fmt: skip

    def _write_reopening(self, reopening: Reopening) -> TaskReceipt:
        """Open the exact subtask, and each ticked task above it."""
        return update_item(
            self._conf,
            self._now,
            front_end=_FRONT_END,
            selector=reopening.task_id,
            exact_id=True,
        )

    def close(self, closing: Closing) -> Outcome:
        """Write a close, if its task is still as the UI last read it.

        It can run in a thread beside the screens, so it changes nothing of
        the session. The comparison and the write are two steps. The library
        checks the exact id again, under the lock of the write.
        """
        try:
            found = self._found(closing)
        except Exception as error:  # noqa: BLE001
            return closing.after_refusal(error)
        if found != closing:
            return closing.after_change(found.list_name)
        try:
            receipt = self._complete(found, closing)
        except RefusalError as error:
            return found.after_refusal(error, again=closing.last is not None)
        except Exception as error:  # noqa: BLE001
            return found.after_failure(error)
        return found.after_write(receipt, self._reopened(closing))

    def _found(self, closing: Closing) -> Closing:
        """The same close, by a new read of the task with exactly its id."""
        item = get_item(
            self._conf, self._now, selector=closing.task_id, exact_id=True
        )
        # A subtask that another writer made a top-level task keeps the old
        # titles, because the task of the page is still open.
        found = Closing.of_task(
            item.category,
            item.node,
            above=closing.above,
        )
        return found.below(self._above(closing.task_id))

    def _above(self, task_id: str) -> list[TaskNode]:
        """The tasks above the open one with this id, the top-level one first.

        `get_item` gives no task above its own. A ticked line can have the
        same id, and the library does not close it.
        """
        return next(
            (
                ancestry[:-1]
                for _, ancestry in self._lines(task_id)
                    if not ancestry[-1].done
            ),
            [],
        )  # fmt: skip

    def _complete(
        self, closing: Closing, asked: Closing, **given: Any
    ) -> TaskReceipt:
        """Write a close, and finish a top-level task only as `asked` says.

        `given` holds the day, the note and the attributes of the record, if
        the close has them.

        The first call refuses the last subtask, also after the answer of the
        user: another writer can change the source while the question shows
        (ADR 0045).
        """
        write = partial(
            complete_item,
            self._conf,
            self._now,
            front_end=_FRONT_END,
            selector=closing.task_id,
            scratch=closing.scratch,
            exact_id=True,
            **given,
        )
        try:
            return write(last_subtask='refuse')
        except LastSubtaskError as error:
            if not asked.confirms(closing, error):
                raise
        return write(last_subtask='finish')

    def _reopened(self, closing: Closing) -> TaskNode | None:
        """The top-level task of a last subtask, if it is open after the write.

        A task that repeats opens again. The write is done, so a read that
        fails takes only the next due date from the user.
        """
        last = closing.last
        if not (last and last.repeats and last.task_id):
            return None
        try:
            return get_item(
                self._conf, self._now, selector=last.task_id, exact_id=True
            ).node
        except Exception:  # noqa: BLE001
            return None

    def end(self, outcome: Outcome) -> None:
        """Note that the write is over, and drop the view of before it."""
        self._running = None
        self.read_again()
        self._messages = outcome.notices

    def drop_messages(self) -> None:
        """Drop the messages of the last write, and keep the view."""
        self._messages = ()

    @property
    def today(self) -> str:
        """The day in the configured zone, as the library reads one."""
        return self._now.date().isoformat()

    @property
    def _now(self) -> datetime:
        """The time in the configured zone."""
        return current_time(self._conf)

    def _warnings(self, call: str) -> tuple[str, ...]:
        """The warnings that the library has for `call`, the journal first."""
        journal = get_journal_warning(self._conf, call=call)
        lists = get_list_warnings(self._conf, call=call)
        return (journal, *lists) if journal else tuple(lists)


@dataclass(frozen=True)
class Answer(Generic[T]):
    """One read of the source: a value, or the reason why there is none.

    Each text is as btodo gives it. The models filter what a screen shows.
    """

    value: T | None
    warnings: tuple[str, ...] = ()
    refusal: str | None = None


@dataclass(frozen=True)
class Note:
    """One note of a task, and the day of its event."""

    day: date
    text: str


@dataclass(frozen=True)
class History:
    """The events of a task, and its current title.

    A task that the journal does not name has an empty title and no event.
    """

    title: str
    events: tuple[HistoryEvent, ...]
