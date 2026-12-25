"""Contract tests for the refusal order of each read that takes a format.

Each case lists the rules of a call in the order of their refusals, and each
pair of them is broken in one call.
"""

from functools import partial
from unittest import TestCase

from battodo.lib import get_completed, get_history, get_item, get_view

from .refusals import EMPTY, MISSING, NO_HOME, Refusal, source_and_fixture
from .refusals import assert_order as assert_refusal_order

FORMAT = Refusal(
    'format',
    {},
    "unknown format 'x'; choose one of text, json",
    {'format': 'x'},
    field='format',
)
SHOW_ALL = Refusal(
    'view.all',
    {},
    "unknown view.all value 'x'; choose one of false, true",
    {'all': 'x'},
    field='view.all',
)
TOP = Refusal(
    'view.top',
    {},
    'the item count must be a whole number of 1 or more: 0',
    {'top': '0'},
    field='view.top',
)
WINDOWS = Refusal(
    'view.windows',
    {},
    "a view.windows entry must read <category>=<window>: 'x'",
    {'windows': 'x'},
    field='view.windows',
)
CURVE = Refusal(
    'view.rank_due_curve',
    {},
    "a rank due curve point must read days:factor: 'x'",
    {'rank_due_curve': 'x'},
    field='view.rank_due_curve',
)


class ReadRefusalOrderTests(TestCase):
    """Contract tests for each battodo.lib read that takes a format."""

    maxDiff = None
    assert_order = assert_refusal_order

    def setUp(t) -> None:
        t.source, t.fixture = source_and_fixture(t)

    def test_get_view(t) -> None:
        read = partial(get_view, show_all=False)
        values = [SHOW_ALL, TOP, FORMAT, WINDOWS]
        # The refusals name the resolved path.
        empty = t.source.resolve() / 'no-lists'
        no_source = t.source.resolve() / 'no-source'
        uninitialized = Refusal(
            'directory',
            {},
            f"'{no_source}' is not a btodo source: initialize it, or "
            'correct source_dir',
            {'source_dir': str(no_source)},
            field='source_dir',
        )
        no_lists = Refusal(
            'lists',
            {},
            f'no todo lists (no file with a "## Open" heading) in: {empty}',
            {'source_dir': str(empty)},
            field='source_dir',
        )

        for form in ('text', 'json'):
            for source in (NO_HOME, uninitialized):
                with t.subTest(case=f'the {form} form, {source.rule}'):
                    t.assert_order(read, [source, *values, CURVE], format=form)

            with t.subTest(case=f'the {form} form, {no_lists.rule}'):
                t.assert_order(read, [*values, no_lists, CURVE], format=form)

        with t.subTest(case='every list is parked'):
            parked = str(t.source / 'parked')
            t.assert_order(read, [CURVE], source_dir=parked)

        with t.subTest(case='every list is shut by its window'):
            # NOW is a Wednesday.
            shut = 'a-list=sat 9-10; b-list=sat 9-10'
            t.assert_order(read, [CURVE], windows=shut)

        with t.subTest(case='no list holds an open task'):
            no_open_task = str(t.source / 'no-open-task')
            t.assert_order(read, [CURVE], source_dir=no_open_task)

        with t.subTest(case='a new source'):
            new_source = str(t.source / 'new-source')
            t.assert_order(read, [CURVE], source_dir=new_source)

    def test_get_item(t) -> None:
        read = partial(get_item, selector='ta01aa')

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                for selector in (MISSING, EMPTY):
                    t.assert_order(
                        read, [NO_HOME, FORMAT, selector, CURVE], format=form
                    )

    def test_get_history(t) -> None:
        read = partial(get_history, selector='cl01aa')
        no_task = Refusal(
            'selector',
            {'selector': 'missing'},
            "no task in the journal matches 'missing'",
            field='selector',
        )

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                for selector in (no_task, EMPTY):
                    t.assert_order(
                        read, [NO_HOME, FORMAT, selector], format=form
                    )

    def test_get_completed(t) -> None:
        read = partial(get_completed, period='week')
        period = Refusal(
            'period',
            {'period': 'x'},
            "unknown period 'x'; choose one of today, week, month",
            field='period',
        )
        # No task of the fixture has a line in a completed log.
        no_log = Refusal(
            'log',
            {},
            f'completed log not found: {t.source}/completed.md',
            field='source_dir',
        )

        for form in ('text', 'json'):
            with t.subTest(case=f'the {form} form'):
                t.assert_order(
                    read, [NO_HOME, FORMAT, period, no_log], format=form
                )
