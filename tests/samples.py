"""The shared lists, sources and writes.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from datetime import date, datetime, time
from functools import partial
from itertools import chain
from pathlib import Path
from secrets import choice
from string import ascii_lowercase
from unittest import TestCase
from unittest.mock import MagicMock, patch

from battodo.author import Author
from battodo.lists import TodoSource
from battodo.mutate import (
    Annotation,
    Completion,
    Reopen,
    SubtaskAddition,
    Update,
)
from battodo.supplied import SuppliedEdit
from battodo.task import Task
from tests.environment import ACTOR, TZ
from tests.sources import empty_dir, source_dir

TODAY = date(2026, 8, 8)
# A clock whose local day is TODAY.
TODAY_MORNING = datetime.combine(TODAY, time(10, 30), TZ)
# A completion day the user gives, earlier than TODAY.
GIVEN_DAY = date(2026, 8, 1)
# The author of a write that a test builds by hand.
AUTHOR = Author(ACTOR, 'cli')
# A list holding every case the writes tell apart. The titles name the
# role each line plays.
A_LIST = """# A list

## Open

- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:ta01ab]
      A note that stays put.
  - [ ] A subtask of it [LOE:2]
  - [ ] A fieldless subtask
- [ ] A task with no id [P:2]
- [ ] A recurring task [P:3] [DUE:2026-08-05] [REPEAT:7d] [ID:rr01ab]
  - [ ] A subtask that does not recur [LOE:1]

- [ ] A task between blank lines [P:1] [ID:bb01cd]

## Done
"""
A_TASK = '- [ ] A task [P:4] [LOE:8] [ADDED:2026-07-06] [ID:ta01ab]'
A_CHILD = '  - [ ] A subtask of it [LOE:2]'
NO_ID_TASK = '- [ ] A task with no id [P:2]'
# A description, and its lines as a top-level task carries them.
DESCRIPTION = 'A first line.\n  A second line.'
DESCRIPTION_LINES = ['      A first line.', '      A second line.']
# The children of A task, as its snapshot records them.
A_TASK_CHILDREN = [
    {'title': 'A subtask of it', 'done': False, 'fields': {'LOE': '2'}},
    {'title': 'A fieldless subtask', 'done': False, 'fields': {}},
]
# The attributes of a note.
_A_NOTE = {'note': 'A note'}
# A second list, its open section empty.
ANOTHER_LIST = '# Another list\n\n## Open\n'
# A list whose task has no id and two fieldless subtasks, so a write to
# one subtask leaves the task in the list. The titles name the role each
# line plays.
_NO_ID_PARENT_LIST = (
    '## Open\n\n- [ ] A parent of subtasks with no id [P:3]\n'
    '  - [ ] A fieldless subtask to write\n'
    '  - [ ] A fieldless subtask that stays open\n'
)
# An open and a closed subtask, each with two ids on its line.
TWO_ID_TASKS = (
    '- [ ] A chore [P:1] [ID:oc01ab]',
    '  - [ ] A step with two ids [ID:id01ab] [ID:id02ab]',
    '  - [ ] A step that stays open [ID:so01ab]',
    '  - [x] A closed step [ID:id03ab] [ID:id04ab]',
)
# Two top-level chores, for the lists that a test writes.
FIRST_CHORE = '- [ ] A first chore [P:1] [ID:fc01ab]'
LAST_CHORE = '- [ ] A last chore [P:1] [ID:lc01ab]'
# A closed step above steps with no id, one of them under an open step. The
# titles name the role each line plays.
STEPS_BELOW = (
    '- [ ] A chore [P:1] [ID:oc05ab]',
    '  - [x] A closed step [ID:cs01ab]',
    '    - [x] A first step below it',
    '      - [x] A deeper step',
    '    - [ ] A step that is open [ID:so05ab]',
    '      - [x] A step under an open one',
    '    - [x] A last step below it',
    '  - [x] A step beside it',
)


# A list of chores with repeating steps. The titles name the role each
# line plays.
STEPPED_LIST = (
    '## Open\n'
    '- [ ] A chore [P:2] [ID:ch01ab]\n'
    '  - [ ] A repeating step [DUE:2026-08-05] [REPEAT:7d] [ID:rs01ab]\n'
    '  - [ ] A plain step [LOE:1] [ID:ps01ab]\n'
    '  - [ ] A repeating step with a step [DUE:2026-08-05] [REPEAT:1w] '
    '[ID:rw01ab]\n'
    '    - [ ] A step below it [LOE:2] [ID:sb01ab]\n'
    '- [ ] A chore with one open step [P:1] [ID:co01ab]\n'
    '  - [ ] Its only open step [DUE:2026-08-05] [REPEAT:monthly:5] '
    '[ID:os01ab]\n'
    '  - [x] A finished step [LOE:1]\n'
    '- [ ] A chore with a deep step [P:1] [ID:cd01ab]\n'
    '  - [ ] A plain step above [LOE:1] [ID:pa01ab]\n'
    '    - [ ] A repeating step below [DUE:2026-08-05] [REPEAT:3d] '
    '[ID:rb01ab]\n'
)
# A list whose one task carries every field an update writes, and a
# description line that the file indents by hand.
FIELDED_LIST = (
    '## Open\n'
    '- [ ] A task with every field [P:2] [DUE:2026-09-01] [REPEAT:7d] '
    '[TAGS:a-tag] [ID:ef01ab]\n'
    '    A description line, indented by hand.\n'
)


def a_task(source: Path, selector: str, today: date) -> Task:
    """The task `selector` names in `source`, on the day `today`."""
    return Task(TodoSource(source), selector, today, TZ)


def a_source(t: TestCase) -> Path:
    """A source that holds both lists, removed at the end."""
    return _with_lists(source_dir(t))


def a_dir_of_lists(t: TestCase) -> Path:
    """Both lists in a directory with no history file."""
    return _with_lists(empty_dir(t))


def _with_lists(directory: Path) -> Path:
    """Write both lists into `directory`, and return it."""
    (directory / 'a-list.md').write_text(A_LIST, encoding='utf-8')
    (directory / 'another-list.md').write_text(ANOTHER_LIST, encoding='utf-8')
    return directory


def an_id_choice(t: TestCase) -> MagicMock:
    """The choice of each character of a new id, at random until set.

    A test sets its `side_effect` to the characters of the ids it draws.
    The patch sits below `new_task_id`, so it holds for every write.
    """
    patcher = patch(
        'battodo.journal.choice', autospec=True, side_effect=choice
    )
    t.addCleanup(patcher.stop)
    return patcher.start()


def next_id(id_choice: MagicMock, task_id: str) -> None:
    """Make `task_id` the next new id. Each id after it is random."""
    id_choice.reset_mock()
    random_letters = iter(partial(choice, ascii_lowercase), None)
    id_choice.side_effect = chain(task_id, random_letters)


def reopen_of(
    source: Path,
    selector: str,
    fields: dict[str, str] | None = None,
    attrs: dict[str, str] | None = None,
    with_subtasks: bool = False,
    **named: str,
) -> Reopen:
    """A reopen of the closed task `selector` names in `source`."""
    task = a_task(source, selector, TODAY)
    supplied = supplied_edit(fields or {}, **named)
    return Reopen(task, supplied, attrs, with_subtasks)


def update_of(
    task: Task,
    fields: dict[str, str],
    attrs: dict[str, str] | None = None,
    **named: str,
) -> Update:
    """The update of `task` that names `fields` and the values in `named`."""
    supplied = supplied_edit(fields, **named)
    return Update(task, supplied, attrs)


def supplied_edit(
    fields: dict[str, str],
    title: str | None = None,
    description: str | None = None,
    list_name: str | None = None,
) -> SuppliedEdit:
    """The edit that a caller supplies on TODAY."""
    return SuppliedEdit(fields, title, description, TODAY, list_name)


def a_no_id_parent_source(t: TestCase) -> Path:
    """A source directory holding both lists and the no-id parent list."""
    source = a_source(t)
    parent = source / 'a-no-id-parent-list.md'
    parent.write_text(_NO_ID_PARENT_LIST, encoding='utf-8')
    return source


def a_stepped_source(t: TestCase) -> Path:
    """A source directory holding both lists and the stepped list."""
    source = a_source(t)
    stepped = source / 'a-stepped-list.md'
    stepped.write_text(STEPPED_LIST, encoding='utf-8')
    return source


def a_fielded_source(t: TestCase) -> Path:
    """A source directory holding both lists and the fielded list."""
    source = a_source(t)
    fielded = source / 'a-fielded-list.md'
    fielded.write_text(FIELDED_LIST, encoding='utf-8')
    return source


def with_line(text: str, index: int, line: str) -> str:
    """`text` with `line` inserted at `index`."""
    lines = text.split('\n')
    lines.insert(index, line)
    return '\n'.join(lines)


def with_lines(text: str, index: int, lines: list[str]) -> str:
    """`text` with `lines` inserted in order from `index`."""
    found = text.split('\n')
    found[index:index] = lines
    return '\n'.join(found)


def id_on(line: str) -> str:
    """The `[ID:]` value a write stamped on `line`."""
    return line.split('[ID:')[1].removesuffix(']')


def subtask(
    source: Path,
    parent: str,
    *,
    fields: dict[str, str] | None = None,
    title: str = 'A new subtask',
    description: str | None = None,
) -> SubtaskAddition:
    """A new subtask under the task `parent` names."""
    return SubtaskAddition(
        a_task(source, parent, TODAY),
        title,
        fields or {},
        description=description,
    )


def without(text: str, *indices: int) -> str:
    """`text` without the lines at `indices`."""
    lines = text.split('\n')
    return '\n'.join(
        line
        for index, line in enumerate(lines)
            if index not in indices
    )  # fmt: skip


def completion_of(
    source: Path,
    selector: str,
    attrs: dict[str, str] | None = None,
) -> Completion:
    """The completion of the task `selector` names."""
    return Completion(a_task(source, selector, TODAY), attrs=attrs)


def scratch_of(
    source: Path,
    selector: str,
    attrs: dict[str, str] | None = None,
) -> Completion:
    """The scratch of the task `selector` names."""
    task = a_task(source, selector, TODAY)
    return Completion(task, attrs=attrs, scratched=True)


def annotation_of(source: Path, selector: str) -> Annotation:
    """A note on the task `selector` names."""
    return Annotation(a_task(source, selector, TODAY), _A_NOTE)
