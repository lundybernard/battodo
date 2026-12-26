"""Contract tests for what the task commands take from the clock.

Each test gives battodo.lib a clock with a fixed offset. The offsets of a
test differ so far that no zone of the host gives the answers of both.
"""

from datetime import datetime, timedelta, timezone
from typing import Any
from unittest import TestCase

from battodo.journal import Journal
from battodo.lib import add_item, complete_item, get_history, update_item
from tests.environment import configured
from tests.events import a_task_close
from tests.samples import an_id_choice
from tests.sources import held, source_dir, write

WEST = timezone(timedelta(hours=-7))
EAST = timezone(timedelta(hours=9))
# Each case: the clock, its local day. The UTC day of each clock is the
# local day of the other.
LOCAL_DAYS = {
    'late in the evening, behind UTC: the local day': (
        datetime(2026, 8, 5, 20, 30, tzinfo=WEST),
        '2026-08-05',
    ),
    'early in the morning, ahead of UTC: the local day': (
        datetime(2026, 8, 6, 7, 30, tzinfo=EAST),
        '2026-08-06',
    ),
}


class CommandClockTests(TestCase):
    """Contract tests for the day and the zone of a call of battodo.lib."""

    maxDiff = None

    def test_day_of_a_close(t) -> None:
        """A close with no date is recorded under the local day."""
        for name, (now, day) in LOCAL_DAYS.items():
            with t.subTest(name):
                source = source_dir(t)
                write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
                conf: Any = configured({'source_dir': str(source)})

                ret = complete_item(
                    conf, now, front_end='cli', selector='ta01ab'
                )

                payload = Journal(source).events[-1]['payload']
                t.assertEqual(
                    ret.entries, (f'{day} | a-list | DONE | A task',)
                )
                t.assertEqual(payload['completed_on'], day)

    def test_day_of_an_add(t) -> None:
        """A new task carries the local day as its add date."""
        id_choice = an_id_choice(t)
        for name, (now, day) in LOCAL_DAYS.items():
            with t.subTest(name):
                id_choice.reset_mock()
                source = source_dir(t)
                path = write(source, 'a-list', '- [ ] A task [ID:ta01ab]')
                conf: Any = configured({'source_dir': str(source)})
                id_choice.side_effect = 'nt01ab'

                ret = add_item(
                    conf,
                    now,
                    front_end='cli',
                    list_name='a-list',
                    title='A new task',
                )

                line = f'- [ ] A new task [ADDED:{day}] [ID:nt01ab]'
                t.assertEqual((ret.entries, ret.path), ((line,), path))
                t.assertEqual(
                    path.read_text(encoding='utf-8'),
                    '# a-list\n\n## Open\n\n'
                    f'- [ ] A task [ID:ta01ab]\n{line}\n',
                )

    def test_days_of_closed_tasks(t) -> None:
        """A refusal lists each closed task under its day in the zone.

        A record without `completed_on` gives the time of the close alone.
        """
        source = source_dir(t)
        write(source, 'a-list')
        closes = {
            '2026-08-01T16:00:00+00:00': ('ct01ab', 'A closed twin'),
            '2026-08-02T16:00:00+00:00': ('ct02ab', 'Another closed twin'),
        }
        for occurred_at, (task_id, title) in closes.items():
            Journal(source).append(
                *a_task_close(task_id, title, {'ID': task_id}),
                actor='agent',
                source_file='a-list.md',
                occurred_at=occurred_at,
            )
        conf: Any = configured({'source_dir': str(source)})
        # Each case: the zone of the clock, the day of each close.
        cases = {
            'ahead of UTC: the day after the UTC day': (
                EAST,
                ('2026-08-03', '2026-08-02'),
            ),
            'behind UTC: the UTC day': (WEST, ('2026-08-02', '2026-08-01')),
        }
        for name, (zone, (later, earlier)) in cases.items():
            inputs: Any
            for call, inputs in (
                (update_item, {'front_end': 'cli'}),
                (get_history, {}),
            ):
                with t.subTest(name, call=call.__name__):
                    now = datetime(2026, 8, 6, 12, 30, tzinfo=zone)
                    before = held(source)

                    with t.assertRaises(ValueError) as caught:
                        call(conf, now, **inputs, selector='closed twin')

                    t.assertEqual(
                        str(caught.exception),
                        "'closed twin' matches 2 tasks in the journal:\n"
                        f'ct02ab  {later}  Another closed twin\n'
                        f'ct01ab  {earlier}  A closed twin',
                    )
                    t.assertEqual(held(source), before)
