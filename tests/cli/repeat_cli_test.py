"""Round-trip tests for the repeat of a task and of a subtask.

The narratives are the ones ADR 0028 and ADR 0029 ask of an agent. Set,
change and clear the repeat of a task through `update`, and read each
state back through `show`. Then give a chore a repeating step, and close
the chore once the repeat of the step is cleared.
"""

from datetime import datetime
from json import loads
from pathlib import Path
from typing import Any
from unittest import TestCase
from unittest.mock import patch

from tests.environment import CLOCK, SOURCE_VAR, TZ
from tests.sources import source_dir

from .cli_runner import run_cli

FROZEN = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)
# A list that holds one chore.
CHORES = '# Chores\n\n## Open\n\n- [ ] Clear the yard [P:3] [ID:cy01ab]\n'
# More digits than Python converts to an int.
DIGITS = '9' * 4301
# From FROZEN, 2912226 days and 416032 weeks are the longest intervals
# that end by 9999-12-31.
RANGE = f"""# Range

## Open

- [ ] Last day [REPEAT:2912226d] [ID:ld01ab]
- [ ] Last week [REPEAT:416032w] [ID:lw01ab]
- [ ] Day past [REPEAT:2912227d] [ID:dp01ab]
- [ ] Week past [REPEAT:416033w] [ID:wp01ab]
- [ ] Long [REPEAT:1000000000d] [ID:lo01ab]
- [ ] Longer [REPEAT:99999999999w] [ID:lr01ab]
- [ ] Longest [REPEAT:{DIGITS}d] [ID:lt01ab]
- [ ] Daily [REPEAT:1d] [ID:da01ab]
- [ ] Weekly [REPEAT:weekly:fri] [ID:we01ab]
- [ ] Monthly [REPEAT:monthly:31] [ID:mo01ab]
- [ ] Repeating parent [REPEAT:2912227d] [ID:rp01ab]
  - [ ] Last child [ID:lc01ab]
- [ ] Plain parent [ID:pp01ab]
  - [ ] Repeating child [REPEAT:2912227d] [ID:rc01ab]
"""


class RepeatCommandTests(TestCase):
    """Round-trip tests for the repeat of a task."""

    maxDiff = None

    def setUp(t) -> None:
        t.source = source_dir(t)
        (t.source / 'chores.md').write_text(CHORES, encoding='utf-8')
        t.env = {SOURCE_VAR: str(t.source)}

        patcher = patch(CLOCK, autospec=True)
        t.datetime = patcher.start()
        t.addCleanup(patcher.stop)
        t.datetime.now.return_value = FROZEN

    def run_ok(t, *args: str) -> str:
        """Run `args`, require it to succeed, and return its stdout."""
        out, err, code = run_cli(list(args), t.env)
        t.assertEqual(err, '')
        t.assertEqual(code, 0)
        return out

    def show(t, selector: str) -> dict[str, Any]:
        return loads(t.run_ok('task', selector, 'show', '--format', 'json'))

    def files(t) -> dict[Path, bytes]:
        """The bytes of each file below the source, by its path."""
        return {
            path: path.read_bytes()
            for path in t.source.rglob('*')
                if path.is_file()
        }  # fmt: skip

    def test_update_repeat(t) -> None:
        t.run_ok('task', 'cy01ab', 'update', '--repeat', '7d')
        set_to = t.show('cy01ab')['repeat']
        t.run_ok('task', 'cy01ab', 'update', '--repeat', '14d')
        changed_to = t.show('cy01ab')['repeat']
        t.run_ok('task', 'cy01ab', 'update', '--repeat', 'None')
        cleared = t.show('cy01ab')['repeat']
        _, refusal, code = run_cli(
            ['task', 'cy01ab', 'update', '--repeat', 'None'], t.env
        )

        with t.subTest('a repeat is set on a task with none'):
            t.assertEqual(set_to, '7d')

        with t.subTest('and changed'):
            t.assertEqual(changed_to, '14d')

        with t.subTest('and cleared with None'):
            t.assertIsNone(cleared)

        with t.subTest('a clear of a task with no repeat changes nothing'):
            t.assertEqual(code, 1)
            t.assertEqual(
                refusal,
                'nothing to update: the task already holds each given value\n',
            )

    def test_repeating_subtask(t) -> None:
        t.run_ok(
            'task',
            'cy01ab',
            'add',
            'Mow the lawn',
            '--due',
            '2026-08-01',
            '--repeat',
            '7d',
        )
        (step,) = t.show('cy01ab')['subtasks']
        _, held, held_code = run_cli(['task', 'cy01ab', 'done'], t.env)
        logged = t.run_ok('task', step['id'], 'done')
        (rescheduled,) = t.show('cy01ab')['subtasks']
        t.run_ok('task', step['id'], 'update', '--repeat', 'None')
        closed = t.run_ok('task', 'cy01ab', 'done')
        listed = (t.source / 'chores.md').read_text(encoding='utf-8')

        with t.subTest('a repeating step holds its chore open'):
            t.assertEqual(held_code, 1)
            t.assertIn(f'task {step["id"]} update --repeat None', held)

        with t.subTest('its done logs it, and moves its due date on'):
            t.assertEqual(
                logged,
                '2026-08-05 | chores | DONE | Clear the yard > Mow the lawn '
                '[DUE:2026-08-01] [REPEAT:7d]\n',
            )
            t.assertEqual(rescheduled['due'], '2026-08-12')

        with t.subTest('with its repeat cleared, the chore closes'):
            t.assertEqual(
                closed, '2026-08-05 | chores | DONE | Clear the yard [P:3]\n'
            )
            t.assertEqual(listed, '# Chores\n\n## Open\n')

    def test_next_date_at_the_end_of_a_short_month(t) -> None:
        cases = {
            # The last day of a month shorter than the day number.
            ('monthly:29', '2027-02-28'): '2027-03-29',
            ('monthly:30', '2027-02-28'): '2027-03-30',
            ('monthly:31', '2027-02-28'): '2027-03-31',
            ('monthly:30', '2028-02-29'): '2028-03-30',
            ('monthly:31', '2028-02-29'): '2028-03-31',
            ('monthly:31', '2027-04-30'): '2027-05-31',
            # The end of the short month is still ahead.
            ('monthly:31', '2027-02-27'): '2027-02-28',
            ('monthly:31', '2027-01-31'): '2027-02-28',
        }

        for (repeat, day), expected in cases.items():
            with t.subTest(f'{repeat} done on {day}'):
                (t.source / 'monthly.md').write_text(
                    '# Monthly\n\n## Open\n\n'
                    f'- [ ] Monthly [DUE:{day}] [REPEAT:{repeat}] '
                    '[ID:mo01ab]\n',
                    encoding='utf-8',
                )
                t.datetime.now.return_value = datetime.fromisoformat(
                    f'{day}T10:30'
                ).replace(tzinfo=TZ)

                t.run_ok('task', 'mo01ab', 'done')
                ret = t.show('mo01ab')['due']

                t.assertEqual(ret, expected)

    def test_next_date_on_the_last_date(t) -> None:
        (t.source / 'range.md').write_text(RANGE, encoding='utf-8')
        eve = '9999-12-30'
        cases = {
            'an interval in days': ('ld01ab', '2026-08-05', '9999-12-31'),
            'an interval in weeks': ('lw01ab', '2026-08-05', '9999-12-29'),
            'an interval from the eve': ('da01ab', eve, '9999-12-31'),
            'a weekday from the eve': ('we01ab', eve, '9999-12-31'),
            'a day of the month from the eve': ('mo01ab', eve, '9999-12-31'),
        }

        for label, (task_id, day, expected) in cases.items():
            with t.subTest(f'done reschedules {label}'):
                t.run_ok('task', task_id, 'done', '--date', day)
                ret = t.show(task_id)['due']
                t.assertEqual(ret, expected)

        with t.subTest('update sets the longest interval that fits'):
            t.run_ok('task', 'cy01ab', 'update', '--repeat', '2912226d')
            ret = t.show('cy01ab')['repeat']
            t.assertEqual(ret, '2912226d')

    def test_next_date_past_the_last_date(t) -> None:
        (t.source / 'range.md').write_text(RANGE, encoding='utf-8')
        last = ('--date', '9999-12-31')
        long = ('--repeat', '2912227d')
        day_past = (
            "REPEAT must come due by 9999-12-31, not '2912227d' "
            'from 2026-08-05\n'
        )
        cases = {
            'done, one day past': (('task', 'dp01ab', 'done'), day_past),
            'done, one week past': (
                ('task', 'wp01ab', 'done'),
                (
                    "REPEAT must come due by 9999-12-31, not '416033w' "
                    'from 2026-08-05\n'
                ),
            ),
            'done, more days than a timedelta holds': (
                ('task', 'lo01ab', 'done'),
                (
                    "REPEAT must come due by 9999-12-31, not '1000000000d' "
                    'from 2026-08-05\n'
                ),
            ),
            'done, more days than a C int holds': (
                ('task', 'lr01ab', 'done'),
                (
                    "REPEAT must come due by 9999-12-31, not '99999999999w' "
                    'from 2026-08-05\n'
                ),
            ),
            'done, more digits than an int reads': (
                ('task', 'lt01ab', 'done'),
                (
                    f"REPEAT must come due by 9999-12-31, not '{DIGITS}d' "
                    'from 2026-08-05\n'
                ),
            ),
            'done on the last date, an interval': (
                ('task', 'da01ab', 'done', *last),
                (
                    "REPEAT must come due by 9999-12-31, not '1d' "
                    'from 9999-12-31\n'
                ),
            ),
            'done on the last date, a weekday': (
                ('task', 'we01ab', 'done', *last),
                (
                    "REPEAT must come due by 9999-12-31, not 'weekly:fri' "
                    'from 9999-12-31\n'
                ),
            ),
            'done on the last date, a day of the month': (
                ('task', 'mo01ab', 'done', *last),
                (
                    "REPEAT must come due by 9999-12-31, not 'monthly:31' "
                    'from 9999-12-31\n'
                ),
            ),
            'done of the last child of a repeating task': (
                ('task', 'lc01ab', 'done'),
                day_past,
            ),
            'done of a repeating child': (
                ('task', 'rc01ab', 'done'),
                day_past,
            ),
            'add': (('list', 'chores', 'add', 'New', *long), day_past),
            'add of a child': (
                ('task', 'cy01ab', 'add', 'New', *long),
                day_past,
            ),
            'update': (('task', 'cy01ab', 'update', *long), day_past),
        }
        before = t.files()

        for label, (args, refusal) in cases.items():
            with t.subTest(f'refused, and nothing is written: {label}'):
                ret = run_cli(list(args), t.env)
                t.assertEqual(ret, ('', refusal, 1))
                t.assertEqual(t.files(), before)
