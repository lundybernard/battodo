"""The writes of the replay tests, and the source that holds them.

A source here starts from import records that `an_import` builds by hand.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import TestCase

from battodo.conf import GlobalConfig, ViewConfig
from battodo.journal import Journal
from battodo.lib import (
    add_item,
    add_subtask,
    annotate_item,
    complete_item,
    update_item,
)
from tests.environment import TZ
from tests.journals import an_import
from tests.sources import source_dir

_A_LIST = (
    '# A list\n'
    '\n'
    '<!-- a comment -->\n'
    '## Open\n'
    '\n'
    '- [ ] One [P:3] [LOE:1] [ID:one111]\n'
    '      its description\n'
    '  - [ ] One a [LOE:1] [ID:onea11]\n'
    '    - [ ] One a deep [LOE:2] [ID:deep11]\n'
    '    - [ ] One a deeper [REPEAT:2d] [DUE:2026-08-03] [ID:deep22]\n'
    '  - [x] One b [ID:oneb11]\n'
    '- [ ] Two [P:1] [DUE:2026-08-01] [REPEAT:7d] [ID:two111]\n'
    '  - [ ] Two a [ID:twoa11]\n'
    '  - [ ] Two b [ID:twob11]\n'
    '- [ ] Three [TAGS:x,y] [ID:three1]\n'
    '\n'
    '## Notes\n'
    '\n'
    'free text\n'
)
_B_LIST = (
    '# B list\n'
    '\n'
    '## Open\n'
    '\n'
    '- [ ] Four [ID:four11]\n'
    '  - [ ] Four a [REPEAT:3d] [DUE:2026-08-02] [ID:foura1]\n'
    '    - [ ] Four a deep [ID:foura2]\n'
    '\n'
    '## Done\n'
)


# Each write: what it shows, the function of `lib`, and its inputs.
WRITES: list[tuple[str, Any, dict[str, Any]]] = [
    (
        'add with a description',
        add_item,
        {
            'list_name': 'a-list',
            'title': 'Five',
            'priority': '2',
            'description': 'x\ny',
        },
    ),
    (
        'add below a top-level task',
        add_subtask,
        {'selector': 'one111', 'title': 'One c', 'loe': '1'},
    ),
    (
        'add below a subtask',
        add_subtask,
        {'selector': 'twoa11', 'title': 'Two a deep'},
    ),
    (
        'change a title',
        update_item,
        {'selector': 'onea11', 'title': 'One renamed'},
    ),
    (
        'change a description',
        update_item,
        {'selector': 'one111', 'description': 'q\nr'},
    ),
    (
        'clear a description',
        update_item,
        {'selector': 'one111', 'description': ''},
    ),
    (
        'change one field and add another',
        update_item,
        {'selector': 'three1', 'tags': 'k', 'due': '2026-09-09'},
    ),
    ('clear a field', update_item, {'selector': 'three1', 'tags': 'None'}),
    (
        'set a cleared field again',
        update_item,
        {'selector': 'three1', 'tags': 'k,l'},
    ),
    (
        'move to another list',
        update_item,
        {'selector': 'three1', 'list_name': 'b-list'},
    ),
    ('note', annotate_item, {'selector': 'four11', 'text': 'a note'}),
    ('complete a subtask', complete_item, {'selector': 'deep11'}),
    (
        'complete a repeat at the third level',
        complete_item,
        {'selector': 'deep22'},
    ),
    ('clear a repeat', update_item, {'selector': 'deep22', 'repeat': 'None'}),
    (
        'complete a subtask above an open one',
        complete_item,
        {'selector': 'onea11'},
    ),
    (
        'complete a repeat at the second level, above an open subtask',
        complete_item,
        {'selector': 'foura1'},
    ),
    (
        'complete a repeat at the top level',
        complete_item,
        {'selector': 'two111'},
    ),
    (
        'scratch a subtask',
        complete_item,
        {'selector': 'One c', 'scratch': True},
    ),
    (
        'complete the last open subtask, and each task above it',
        complete_item,
        {'selector': 'deep22'},
    ),
    ('reopen a top-level task', update_item, {'selector': 'one111'}),
    (
        'reopen a subtask of an open task, and the task between',
        update_item,
        {'selector': 'deep11'},
    ),
    (
        'scratch a top-level task',
        complete_item,
        {'selector': 'one111', 'scratch': True},
    ),
    (
        'reopen a task with its subtasks',
        update_item,
        {'selector': 'one111', 'with_subtasks': True},
    ),
    (
        'complete a top-level task above open subtasks',
        complete_item,
        {'selector': 'one111'},
    ),
    (
        'reopen a task whose subtasks closed with it',
        update_item,
        {'selector': 'one111'},
    ),
    (
        'complete a top-level task above closed subtasks',
        complete_item,
        {'selector': 'one111'},
    ),
    ('complete a task', complete_item, {'selector': 'Five'}),
    (
        'scratch the last task of a list',
        complete_item,
        {'selector': 'two111', 'scratch': True},
    ),
    (
        'add to an emptied list',
        add_item,
        {'list_name': 'a-list', 'title': 'Six', 'repeat': '2d'},
    ),
    (
        'clear a repeat at the second level',
        update_item,
        {'selector': 'foura1', 'repeat': 'None'},
    ),
    (
        'complete the only subtask, and the task above it',
        complete_item,
        {'selector': 'foura1'},
    ),
    (
        'reopen a subtask of a closed task, and that task',
        update_item,
        {'selector': 'foura1'},
    ),
    ('complete a moved task', complete_item, {'selector': 'three1'}),
    (
        'reopen a task in another list, with a new title',
        update_item,
        {'selector': 'three1', 'list_name': 'a-list', 'title': 'Seven'},
    ),
]


def written_source(t: TestCase) -> Path:
    """A source with the lists `a-list` and `b-list`, and no event yet."""
    source = source_dir(t)
    (source / 'a-list.md').write_text(_A_LIST)
    (source / 'b-list.md').write_text(_B_LIST)
    return source


def write_once(source: Path, write: Any, inputs: dict[str, Any]) -> None:
    """Run one function of `lib` on the source, at a fixed clock."""
    conf = GlobalConfig(ViewConfig(), source_dir=str(source))
    now = datetime(2026, 8, 1, 12, tzinfo=TZ)
    write(conf, now, **inputs)


def recorded(source: Path) -> list[dict[str, Any]]:
    """The import of each list, then each event of the journal."""
    imports = [an_import('a-list', _A_LIST), an_import('b-list', _B_LIST)]
    return [*imports, *Journal(source).events]


def list_texts(source: Path) -> dict[str, str]:
    """The text of the lists `a-list` and `b-list`, by the name of the list."""
    return {
        name: (source / f'{name}.md').read_text()
        for name in ('a-list', 'b-list')
    }
