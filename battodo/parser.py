"""Read and write SCHEMA.md-format todo lists.

`TodoDocument` keeps every source line verbatim and records only
*indices* into that line list, so its text gives the source back byte
for byte. A field edit rewrites one raw line where it stands. Field
order varies from line to line, so a line rebuilt from its parsed
fields would reorder the fields of every line it touched.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from functools import cached_property
from itertools import accumulate, pairwise
from typing import Any

FIELD_NAMES: tuple[str, ...] = (
    'P',
    'LOE',
    'DUE',
    'BUMPED',
    'ADDED',
    'REPEAT',
    'TAGS',
    'ID',
)
FIELD_START_RE = re.compile(rf'\[({"|".join(FIELD_NAMES)}):')
FIELD_RE = re.compile(rf'{FIELD_START_RE.pattern}([^\]]*)\]')
CHECKBOX_RE = re.compile(r'^(\s*)- \[([ xX])\]\s?(.*)$')
OPEN_HEADING = '## Open'
FENCE_RE = re.compile(r'`{3,}|~{3,}')
# SCHEMA.md fixes this field order. btodo writes the fields that it authors
# in it, and leaves the order of a hand-written line alone.
SCHEMA_FIELDS = ('P', 'LOE', 'DUE', 'REPEAT', 'TAGS')
DATE_FIELDS = ('DUE',)
DESCRIPTION_INDENT = len('- [ ] ')
ANCESTRY_SEPARATOR = ' > '


class TodoDocument:
    """One SCHEMA.md-format todo list, held as the text it was read from.

    Tasks record only indices into `lines`, the document's editable
    state, so `text` gives the source back byte for byte until a write.
    The document performs every edit of a list itself: `set_fields`,
    `set_field`, `set_title` and `mark_done` rewrite one raw line where
    it stands, `append_open` and `insert` add a line,
    `insert_description` adds description lines, `set_description`
    replaces them, and `drop` removes lines. An edit leaves `tasks` as it
    was read.
    """

    def __init__(self, source: str) -> None:
        self._raw_source = source

    @cached_property
    def lines(self) -> list[str]:
        """The source text, split into verbatim lines."""
        return self._raw_source.split('\n')

    @cached_property
    def tasks(self) -> list['TaskNode']:
        """The open-section task tree, in file order.

        Each node goes under the node that `Section.parents` names. A
        node with none is a top-level task.
        """
        tasks: list[TaskNode] = []
        for section in self._sections:
            nodes = section.nodes
            for node, parent in zip(nodes, section.parents):
                siblings = tasks if parent is None else nodes[parent].children
                siblings.append(node)
        return tasks

    @property
    def _sections(self) -> list['Section']:
        """A `Section` per `## Open` heading, in file order."""
        return [
            Section(self.lines, indices) for indices in self._open_sections
        ]

    @property
    def _open_sections(self) -> list[list[int]]:
        """The line indices under each `## Open` heading, in file order."""
        return [
            list(range(start + 1, stop)) for start, stop in self._open_bounds
        ]

    @property
    def _open_bounds(self) -> list[tuple[int, int]]:
        """The heading index and the stop index of each `## Open` section.

        In file order. A section stops at the next `## ` heading or at
        the end of the file.
        """
        return [
            (start, stop)
            for start, stop in pairwise(self._bounds)
                if self.lines[start].strip() == OPEN_HEADING
        ]  # fmt: skip

    @property
    def _bounds(self) -> list[int]:
        """The index of every `## ` heading, then the end of the file."""
        return [*self._heading_indices, len(self.lines)]

    @property
    def _heading_indices(self) -> list[int]:
        """The index of every `## ` heading line, in file order."""
        return [
            index
            for index, line in enumerate(self.lines)
                if line.strip().startswith('## ')
        ]  # fmt: skip

    @property
    def open_headings(self) -> list[int]:
        """The index of each `## Open` heading outside fenced code.

        `_open_bounds` reads a fenced heading too, so this is the stricter
        set: a line in fenced code is an example, not a heading.
        """
        return [
            start
            for start, _ in self._open_bounds
                if not self._fences[start]
        ]  # fmt: skip

    @property
    def _fences(self) -> list[str]:
        """The code fence open before each line, or '' outside one."""
        return list(accumulate(self.lines[:-1], self._fence_after, initial=''))

    @staticmethod
    def _fence_after(fence: str, line: str) -> str:
        """The code fence open after `line`, with `fence` open before it.

        A fence is the run that opens it, and '' is no fence. Only a line
        that holds nothing but a run of the same character, at least as
        long, closes it.

        Returns
        -------
        str
            The fence open after `line`, or ''.
        """
        stripped = line.strip()
        found = FENCE_RE.match(stripped)
        run = found.group() if found else ''
        if not fence:
            return run
        if run.startswith(fence) and run == stripped:
            return ''
        return fence

    @property
    def loose_lines(self) -> list[str]:
        """Each line that belongs to no task, in file order.

        Read it before an edit: an edit moves the lines, not `_owned`.
        """
        return [
            line
            for index, line in enumerate(self.lines)
                if index not in self._owned
        ]  # fmt: skip

    @cached_property
    def _owned(self) -> set[int]:
        """The index of each line that belongs to a task, as it was read.

        Cached: one walk of the tasks answers for each line.
        """
        return set().union(*(task.block for task in self.tasks))

    @property
    def ancestries(self) -> list[list['TaskNode']]:
        """Every open task at any depth, each with its ancestry.

        In file order. Each ancestry runs from a top-level task down.
        """
        return [
            ancestry
            for task in self.tasks
            for ancestry in task.ancestries
        ]  # fmt: skip

    @property
    def task_ids(self) -> set[str]:
        """The id of each open task and of each subtask at any depth."""
        return {
            task.task_id
            for *_, task in self.ancestries
                if task.task_id
        }  # fmt: skip

    @property
    def text(self) -> str:
        """The list as it stands; the source until a method writes."""
        return '\n'.join(self.lines)

    def set_fields(self, index: int, fields: Mapping[str, str | None]) -> str:
        """Set each of `fields` on the line at `index`, in order.

        Returns
        -------
        str
            The edited line.
        """
        for name, value in fields.items():
            self.set_field(index, name, value)
        return self.lines[index]

    def set_field(self, index: int, name: str, value: str | None) -> str:
        """Set `name` to `value` on the line at `index`.

        An existing field is replaced where it stands; a new one is
        appended after the last field. Either way every other field
        keeps its position, which is what the round-trip guarantee
        rests on -- field order varies line to line in hand-edited
        files. A None value removes each copy of the field and the space
        before it.

        Returns
        -------
        str
            The edited line.
        """
        raw = self.lines[index]
        field = rf'\[{name}:[^\]]*\]'
        if value is None:
            edited = re.sub(f' ?{field}', '', raw)
        else:
            written = f'[{name}:{value}]'
            found = re.search(field, raw)
            if found:
                edited = f'{raw[: found.start()]}{written}{raw[found.end() :]}'
            else:
                edited = f'{raw.rstrip()} {written}'
        self.lines[index] = edited
        return edited

    def set_title(self, index: int, title: str) -> str:
        """Replace the title of the task line at `index`.

        Only the text before the first field changes.

        Returns
        -------
        str
            The edited line.

        Raises
        ------
        ValueError
            The line is not a task line. A note or a heading carries no
            title to set.
        """
        indent, mark, body = _match_checkbox(self.lines[index]).groups()
        found = FIELD_RE.search(body)
        tail = body[found.start() :] if found else ''
        edited = f'{indent}- [{mark}] {f"{title} {tail}".strip()}'
        self.lines[index] = edited
        return edited

    def append_open(self, entry: str) -> int:
        """Insert `entry` as the last entry of the `## Open` section.

        Returns
        -------
        int
            The index `entry` now occupies.

        Raises
        ------
        StopIteration
            There is no `## Open` heading. Carrying one is what makes a
            file a todo list at all, so `TodoSource.lists` has already
            ruled this out for every caller that goes through it.
        """
        index = self.open_end
        self.insert(index, entry)
        return index

    @property
    def open_end(self) -> int:
        """Where an entry appended to the `## Open` section goes.

        After the last non-blank line of the section, so the entry
        follows whatever the previous item ended with -- its notes, its
        children -- and the blank run before the next heading stays
        where it is.

        Raises
        ------
        StopIteration
            There is no `## Open` heading.
        """
        start, stop = next(iter(self._open_bounds))
        # The heading at `start` is non-blank, so an empty section appends
        # directly under it. A range from 0 gives the same maximum.
        # pragma: no mutate start
        last = max(
            index
            for index in range(start, stop)
                if self.lines[index].strip()
        )  # fmt: skip
        # pragma: no mutate end
        return last + 1

    def insert(self, index: int, line: str) -> None:
        """Insert `line` at `index`. Every later line moves down one."""
        self.lines.insert(index, line)

    def insert_description(self, index: int, lines: list[str]) -> None:
        """Insert `lines` as description lines of the task line at `index`.

        They go directly under the task line, in order, each indented
        DESCRIPTION_INDENT past the task line's own indent.
        """
        raw = self.lines[index]
        indent = raw[: len(raw) - len(raw.lstrip())]
        lead = indent + ' ' * DESCRIPTION_INDENT
        for offset, line in enumerate(lines, start=1):
            self.insert(index + offset, f'{lead}{line}')

    def set_description(self, node: 'TaskNode', lines: list[str]) -> None:
        """Replace the description lines of `node` with `lines`.

        `node` is a task as this document read it.
        """
        self.drop(set(node.note_indices))
        self.insert_description(node.raw_index, lines)

    def drop(self, indices: set[int]) -> None:
        """Remove the lines at `indices`.

        Items are separated by a blank line in some lists and not in
        others, so only when the removal would leave two blank lines
        together does the one after the removed span go too.
        """
        if not indices:
            return
        before, after = min(indices) - 1, max(indices) + 1
        blank_pair = (
            before >= 0
            and after < len(self.lines)
            and not self.lines[before].strip()
            and not self.lines[after].strip()
        )
        gone = indices | {after} if blank_pair else indices
        self.lines[:] = [
            line
            for index, line in enumerate(self.lines)
                if index not in gone
        ]  # fmt: skip

    def mark_done(self, index: int) -> None:
        """Check the box of the task line at `index`."""
        self.lines[index] = self.lines[index].replace('- [ ]', '- [x]', 1)

    def mark_open(self, index: int) -> None:
        """Clear the box of the task line at `index`, either case of x."""
        self.lines[index] = re.sub(
            r'^(\s*- \[)[xX]\]', r'\1 ]', self.lines[index]
        )


@dataclass
class TaskNode:
    """One `- [ ]` line, plus its children and note lines.

    A note line is a description line: its text, stripped, is one line
    of the task's description.
    """

    raw_index: int
    indent: int
    done: bool
    title: str
    fields: dict[str, str]
    raw: str = ''
    children: list['TaskNode'] = field(default_factory=list)
    note_indices: list[int] = field(default_factory=list)
    description_lines: list[str] = field(default_factory=list)

    @property
    def loe(self) -> int | None:
        """The level of effort, or None when the value is unreadable."""
        try:
            # Any text that `int` refuses gives the same None.
            return int(self.fields.get('LOE', ''))  # pragma: no mutate
        except ValueError:
            return None

    @property
    def due(self) -> str | None:
        return self.fields.get('DUE')

    @property
    def earliest_due(self) -> str | None:
        """The earliest `DUE` of the task and of its open subtasks.

        At any depth, and as its line holds it. On a tie, the text of
        the task itself. Where no date can be read, the stored `due`.
        """
        return min(
            self._readable_dues, key=date.fromisoformat, default=self.due
        )

    @property
    def _readable_dues(self) -> list[str]:
        """Each `DUE` that reads as a date, that of the task first."""
        return [
            task.due
            for task in (self, *self._open_subtasks)
                if task.due and parse_date(task.due)
        ]  # fmt: skip

    @property
    def _open_subtasks(self) -> list['TaskNode']:
        """The open tasks below this one, at any depth, in file order.

        An open task below a closed one counts.
        """
        return [
            ancestry[-1]
            for ancestry in self.ancestries[1:]
                if not ancestry[-1].done
        ]  # fmt: skip

    @property
    def added(self) -> str | None:
        """The task's entry day, rewritten on a reschedule (ADR 0026).

        Absent on every hand-written task and on everything predating
        the field, so readers must tolerate None.
        """
        return self.fields.get('ADDED')

    @property
    def repeat(self) -> str | None:
        return self.fields.get('REPEAT')

    @property
    def task_id(self) -> str | None:
        return self.fields.get('ID')

    @property
    def tags(self) -> list[str]:
        return [
            tag
            for tag in self.fields.get('TAGS', '').split(',')
                if tag
        ]  # fmt: skip

    @property
    def block(self) -> set[int]:
        """Every line the task owns: its own, its notes, its children's."""
        owned = {self.raw_index, *self.note_indices}
        for child in self.children:
            owned |= child.block
        return owned

    @property
    def ancestries(self) -> list[list['TaskNode']]:
        """The task, then each task below it, each with its ancestry.

        In file order. Each ancestry runs from this task down.
        """
        found = [[self]]
        for child in self.children:
            found.extend([self, *below] for below in child.ancestries)
        return found

    @property
    def repeating_subtasks(self) -> list['TaskNode']:
        """The open tasks below this one that repeat, at any depth.

        In file order. A `[REPEAT:]` with nothing in it is no repeat.
        """
        return [task for task in self._open_subtasks if task.repeat]

    @property
    def description(self) -> str | None:
        """The description lines joined by newlines, or None if none."""
        return join_description(self.description_lines)

    @property
    def snapshot(self) -> dict[str, Any]:
        """The task's full state, as a journal event records it.

        Each child nests in it as its own snapshot. Snapshots are what
        make a later authority flip replayable despite hand-edits that
        never reached the journal.
        """
        snapshot: dict[str, Any] = {
            'title': self.title,
            'done': self.done,
            'fields': dict(self.fields),
        }
        if self.description is not None:
            snapshot['description'] = self.description
        if self.children:
            snapshot['children'] = [child.snapshot for child in self.children]
        return snapshot

    def listed_snapshot(self, list_name: str) -> dict[str, Any]:
        """The snapshot of the task and the list that holds it.

        A journal event names the list of its task by the filename stem.
        """
        return {**self.snapshot, 'list': list_name}

    def with_subtask_ids(self, ids: Mapping[int, str]) -> 'TaskNode':
        """A copy of the task, each task below it with its id in `ids`.

        Parameters
        ----------
        ids : Mapping[int, str]
            The id of each task that takes one, by its line. The copy
            keeps the fields of the task itself, also where `ids` names
            its line.

        Returns
        -------
        TaskNode
            The copy. A task below it that `ids` leaves out keeps its
            fields.
        """
        children = [child.with_subtask_ids(ids) for child in self.children]
        for child in children:
            if child.raw_index in ids:
                child.fields = {**child.fields, 'ID': ids[child.raw_index]}
        return replace(self, children=children)

    def field_delta(
        self, fields: Mapping[str, str | None]
    ) -> dict[str, list[str | None]]:
        """Each of `fields` against the value that the task line holds.

        Parameters
        ----------
        fields : Mapping[str, str | None]
            The fields set on the task line, in order. None clears one.

        Returns
        -------
        dict[str, list[str | None]]
            Each field as the old value and the new one, in the same order.
            The old value is None where the line does not carry the field,
            and `""` where it carries an empty one.
        """
        return {
            name: [self.fields.get(name), value]
            for name, value in fields.items()
        }

    @property
    def needs_added(self) -> bool:
        """Whether an open top-level task with no `[ADDED:]` takes one.

        A task whose date fields cannot be read is never touched.
        Template files carry placeholders like `[DUE:YYYY-MM-DD]`, and
        rewriting a line btodo cannot interpret is exactly the
        corruption the round-trip guarantee exists to prevent.
        """
        if self.done or self.indent or self.added:
            return False
        return all(
            parse_date(self.fields[name]) is not None
            for name in DATE_FIELDS
                if name in self.fields
        )  # fmt: skip


def join_description(lines: list[str]) -> str | None:
    """The description `lines` hold, joined by newlines, or None if none."""
    return '\n'.join(lines) or None


def parse_date(value: str | None) -> date | None:
    """Parse an ISO date field, tolerating placeholders.

    Hand-edited files and templates carry literal placeholder text such
    as `[DUE:YYYY-MM-DD]`. Reading one must never raise: btodo operates
    on files people type into by hand.
    """
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


@dataclass
class Section:
    """The lines under one `## Open` heading.

    `lines` holds every line of the document, and `indices` addresses
    the lines of the section.
    """

    lines: list[str]
    indices: list[int]

    @property
    def nodes(self) -> list[TaskNode]:
        """A node per task line, with the note lines below it.

        In file order. A note line before the first task line of the
        section belongs to no node.
        """
        return [
            TaskNode(
                raw_index=line.index,
                indent=line.indent,
                done=line.done,
                title=line.title,
                fields=line.fields,
                raw=line.raw,
                note_indices=notes,
                description_lines=description,
            )
            for line, notes, description in zip(
                self._task_lines, self._notes, self._descriptions
            )
        ]

    @property
    def _task_lines(self) -> list['TaskLine']:
        """A `TaskLine` per checkbox line of the section, in file order."""
        return [
            TaskLine(index, self.lines[index])
            for index in self.indices
                if CHECKBOX_RE.match(self.lines[index])
        ]  # fmt: skip

    @property
    def _notes(self) -> list[list[int]]:
        """The note line indices below each task line, in file order.

        The notes of a task line run up to its stop. A line with text
        there is a note.
        """
        texts = self._texts
        return [
            [
                index
                for index in range(line.index + 1, stop)
                    if index in texts
            ]
            for line, stop in zip(self._task_lines, self._stops)
        ]  # fmt: skip

    @property
    def _texts(self) -> dict[int, str]:
        """The stripped text of each section line, by index.

        A blank line and a `<!--` comment line hold no text.
        """
        return {
            index: text
            for index, text in self._stripped_lines.items()
                if text and not text.startswith('<!--')
        }  # fmt: skip

    @property
    def _stripped_lines(self) -> dict[int, str]:
        """Each section line without the space around it, by index."""
        return {index: self.lines[index].strip() for index in self.indices}

    @property
    def _stops(self) -> list[int]:
        """Where the note range of each task line stops.

        At the next task line, or at the end of the section for the last
        one.
        """
        return [stop for _, stop in pairwise([*self._starts, self._end])]

    @property
    def _starts(self) -> list[int]:
        """The index of each task line, in file order."""
        return [line.index for line in self._task_lines]

    @property
    def _end(self) -> int:
        """The index after the last line of the section, 0 if it is empty."""
        return max(self.indices, default=-1) + 1

    @property
    def _descriptions(self) -> list[list[str]]:
        """The text of the notes of each task line, in file order."""
        texts = self._texts
        return [[texts[index] for index in notes] for notes in self._notes]

    @property
    def parents(self) -> list[int | None]:
        """The position of the parent of each task line, in file order.

        The parent is the nearest earlier task line of the section with
        a lower indent. A task line with none has None.
        """
        return [
            max(above, default=None) for above in self._shallower_positions
        ]

    @property
    def _shallower_positions(self) -> list[list[int]]:
        """The positions of the earlier task lines with a lower indent.

        One list per task line, in file order.
        """
        indents = [line.indent for line in self._task_lines]
        return [
            [
                above
                for above in range(position)
                    if indents[above] < indent
            ]
            for position, indent in enumerate(indents)
        ]  # fmt: skip


@dataclass
class TaskLine:
    """One checkbox line: its index in the document and its raw text."""

    index: int
    raw: str

    @property
    def _checkbox(self) -> re.Match[str]:
        """The `CHECKBOX_RE` match of the line.

        Raises
        ------
        ValueError
            The line is not a task line.
        """
        return _match_checkbox(self.raw)

    @property
    def indent(self) -> int:
        """The width of the indent before the checkbox."""
        return len(self._checkbox.group(1))

    @property
    def done(self) -> bool:
        """Whether the box carries an x, in either case."""
        # The box holds one character, so `XXxXXX` accepts the same boxes.
        return self._checkbox.group(2) in 'xX'  # pragma: no mutate

    @property
    def _body(self) -> str:
        """The text after the checkbox: the title and the fields."""
        return self._checkbox.group(3)

    @property
    def title(self) -> str:
        """The body without its fields."""
        return _clean_title(self._body)

    @property
    def fields(self) -> dict[str, str]:
        """The fields of the body, by name."""
        return _parse_fields(self._body)


def _match_checkbox(raw: str) -> re.Match[str]:
    found = CHECKBOX_RE.match(raw)
    if found is None:
        raise ValueError(f'not a task line: {raw!r}')
    return found


def _clean_title(body: str) -> str:
    return FIELD_RE.sub('', body).strip()


def _parse_fields(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in FIELD_RE.finditer(text)}


class Ancestry:
    """A task and every task above it, outermost first."""

    def __init__(self, tasks: list[TaskNode]) -> None:
        self._tasks = tasks

    @property
    def node(self) -> TaskNode:
        """The task the ancestry ends at."""
        return self._tasks[-1]

    @property
    def nested(self) -> bool:
        """Whether the task sits below another task, at any depth."""
        return len(self._tasks) > 1

    @property
    def nested_path(self) -> str | None:
        """The path of a nested task, or None for a top-level task.

        The path of a top-level task is its own title, which the snapshot
        of its event already carries.
        """
        return self.path if self.nested else None

    @property
    def path(self) -> str:
        """The `Parent > Child` path SCHEMA.md logs a nested task under."""
        return ANCESTRY_SEPARATOR.join(task.title for task in self._tasks)
