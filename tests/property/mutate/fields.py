"""The expected check and rendering of each supplied value."""

from pathlib import Path

from battodo.lists import ListError
from battodo.parser import CHECKBOX_RE, TaskNode, TodoDocument, parse_date
from battodo.refusal import RefusalError
from battodo.repeat import next_due

from ..strategies import TODAY
from .inputs import FIELD_MARKERS
from .model import SOURCE, Source

UPDATE_OPTIONS = {
    'P': 'priority',
    'LOE': 'loe',
    'DUE': 'due',
    'REPEAT': 'repeat',
    'TAGS': 'tags',
}
# SCHEMA.md's field order, which an add and a log entry write in.
SCHEMA_FIELDS = ('P', 'LOE', 'DUE', 'REPEAT', 'TAGS')
# The fields an update clears with `None` (ADR 0028 and ADR 0040).
CLEARABLE_FIELDS = ('LOE', 'DUE', 'REPEAT', 'TAGS')
# The fields only a top-level task carries.
ROOT_FIELDS = ('P',)
# The indent each level of the schema adds.
INDENT = '  '
# How far a description line indents past its task line.
DESCRIPTION_INDENT = ' ' * 6


def unheld(
    values: dict[str, str | None],
    task: TaskNode,
) -> dict[str, str | None]:
    """The values that change `task`.

    A value the task holds is no change, and so is a clear of a field it
    does not carry or carries empty.
    """
    return {
        field: value
        for field, value in values.items()
            if value != task.fields.get(field)
            and (value is not None or task.fields.get(field))
    }  # fmt: skip


def list_file(before: Source, list_name: str) -> str:
    """The file of the list `list_name` names.

    Raises
    ------
    ListError
        No list in the source carries that name.
    """
    name = f'{list_name}.md'
    if name not in before.lists:
        stems = ', '.join(Path(file).stem for file in sorted(before.lists))
        raise ListError(
            f'no list named {list_name!r} in {SOURCE}; available: {stems}'
        )
    return name


def checked(fields: dict[str, str]) -> dict[str, str]:
    """The fields as written: each readable, a due date in ISO form.

    Raises
    ------
    RefusalError
        A `P`, `LOE`, `DUE`, `REPEAT` or `TAGS` does not read, checked
        in that order.
    """
    values = dict(fields)
    priority = fields.get('P')
    if priority is not None and not priority.isdecimal():
        raise RefusalError(f'P must be a whole number, not {priority!r}')
    loe = fields.get('LOE')
    if loe is not None and not (loe.isdecimal() and int(loe) >= 1):
        raise RefusalError(
            f'LOE must be a whole number of 1 or more, not {loe!r}'
        )
    due = fields.get('DUE')
    if due is not None:
        day = parse_date(due)
        if day is None:
            raise RefusalError(f'DUE must be an ISO date, not {due!r}')
        values['DUE'] = day.isoformat()
    if 'REPEAT' in fields:
        next_due(fields['REPEAT'], TODAY)
        refuse_broken_line('REPEAT', fields['REPEAT'])
    if 'TAGS' in fields:
        refuse_field('TAGS', fields['TAGS'])
        if ']' in fields['TAGS']:
            raise RefusalError(
                f"TAGS must hold no ']', not {fields['TAGS']!r}"
            )
    return values


def changed(fields: dict[str, str]) -> dict[str, str | None]:
    """The fields as an update writes them: a clear of None is None.

    Raises
    ------
    RefusalError
        A field does not read, as in `checked`. A clear is not read.
    """
    cleared = [
        name
        for name, value in fields.items()
            if value == 'None' and name in CLEARABLE_FIELDS
    ]  # fmt: skip
    kept = {
        name: value
        for name, value in fields.items()
            if name not in cleared
    }  # fmt: skip
    values: dict[str, str | None] = {**checked(kept)}
    for name in cleared:
        values[name] = None
    return values


def supplied(options: dict[str, str], table: dict[str, str]) -> dict[str, str]:
    """The fields the supplied options carry, in the order of `table`."""
    return {
        field: options[option]
        for field, option in table.items()
            if option in options
    }  # fmt: skip


def refuse_broken_line(name: str, text: str) -> None:
    """Refuse a text that would break its task line.

    `name` names the text in the refusal.

    Raises
    ------
    RefusalError
        `text` holds a line feed or a carriage return.
    """
    if '\n' in text or '\r' in text:
        raise RefusalError(f'{name} must hold no line break, not {text!r}')


def refuse_field(name: str, text: str) -> None:
    """Refuse a text that would add a field to its task line.

    `name` names the text in the refusal.

    Raises
    ------
    RefusalError
        `text` breaks its task line, or holds one of `FIELD_MARKERS`,
        checked in that order. The refusal names the first marker.
    """
    refuse_broken_line(name, text)
    held = [marker for marker in FIELD_MARKERS if marker in text]
    if held:
        first = min(held, key=text.index)
        raise RefusalError(
            f'{name} must hold no field marker {first!r}, not {text!r}'
        )


def checked_title(title: str) -> str:
    """The supplied title as written, without its outer spaces.

    Raises
    ------
    RefusalError
        The title is refused as in `refuse_field`, or it is blank.
    """
    refuse_field('title', title)
    if not title.strip():
        raise RefusalError(f'title must hold text, not {title!r}')
    return title.strip()


def updated_lines(description: str | None) -> list[str] | None:
    """The description lines an update writes, or None for no change.

    A description of `None` clears, as an empty one does.
    """
    if description is None:
        return None
    return description_lines('' if description == 'None' else description)


def description_lines(description: str) -> list[str]:
    """The lines of a supplied description, each stripped.

    An empty description holds none.

    Raises
    ------
    RefusalError
        A line is blank, reads as a task line, a heading or a comment,
        or holds a carriage return.
    """
    if not description:
        return []
    lines = description.split('\n')
    for line in lines:
        text = line.strip()
        reason = (
            'is blank' if not text
            else 'reads as a task line' if CHECKBOX_RE.match(text)
            else 'reads as a heading' if text.startswith('## ')
            else 'reads as a comment' if text.startswith('<!--')
            else 'holds a carriage return' if '\r' in line
            else None
        )  # fmt: skip
        if reason is not None:
            raise RefusalError(f'description line {line!r} {reason}')
    return [line.strip() for line in lines]


def describe(
    doc: TodoDocument,
    index: int,
    indent: str,
    lines: list[str],
) -> None:
    """Insert `lines` under the task line at `index`, which `indent` leads."""
    for offset, line in enumerate(lines, start=1):
        doc.insert(index + offset, f'{indent}{DESCRIPTION_INDENT}{line}')


def refuse_root_fields(fields: dict[str, str]) -> None:
    """Refuse a field only a top-level task carries.

    Raises
    ------
    RefusalError
        `fields` names one.
    """
    for field in ROOT_FIELDS:
        if field in fields:
            raise RefusalError(
                f'{field} belongs to the top-level task, not to a subtask'
            )
