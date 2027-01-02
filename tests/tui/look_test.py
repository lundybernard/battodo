"""The look of each kind of screen of the terminal UI, as painted text.

Each page here is in a state that shows many parts of its screen. A change of
a layout, of a column or of a key changes the page in this file. The tests do
not see a colour or a text style.
"""

from pathlib import Path
from unittest import IsolatedAsyncioTestCase

from battodo.tui.app import TodoApp
from tests.pinned_keys import quick_tick
from tests.sources import source_dir, write

from .apps import todo_app
from .closes import (
    after_real_keys,
    key_at,
    no_burst_time,
    press_with_pause,
    settled,
    unchanged,
)
from .form_fields import fill, no_burst, send
from .task_test import write_notes

HOME = """\
                              battodo — /a/source
 'A step without an id' is not closed: it has no id. On the command line, a
 note gives it one: btodo task '<a part of its title>' note '<a note>'
 Wednesday 2026-08-05 10:30
   RANK     P   LOE  TASK                                        DUE
 A list
    7.7   3.0     8  A task with each part (+1)                  OVERDUE
    2.0   2.0        A task without an id (+1)
 … and 1 more













 ? Help  ⏎ Update  l/→ Open  o New  d Complete  a All  r Read again  ^q Quit
 Press ctrl+q to quit, or type :q.\
"""
LIST = """\
                              battodo — /a/source
 A list — a-list
   RANK     P   LOE  TASK                                        DUE
    7.7   3.0     8  A task with each part (+1)                  OVERDUE
    2.0   2.0        A task without an id (+1)
    1.0   1.0        A task that the view holds back
















 ? Help  ⏎ Update  l/→ Open  o New  d Complete  r Read again  h/← Back
"""
EMPTY_LIST = """\
                              battodo — /a/source
 Empty list — empty-list
   RANK     P   LOE  TASK                                        DUE
 no items


















 ? Help  ⏎ Update  l/→ Open  o New  d Complete  r Read again  h/← Back
"""
TASK = """\
                              battodo — /a/source
 A task with each part

 Fields
 List      a-list
 ID        ab12cd
 Rank      7.7
 Priority  3.0
 Effort    8
 Due       2026-08-01

 Description
   A line of the description

 Subtasks
 [x] A closed step
 [ ] An open step

 Notes
 2026-10-02  A note


 ? Help  ⏎ Update  space Tick  e/E Edit  o New  d Complete  i Info  h/← Back
 The source is read again.\
"""
HISTORY = """\
                              battodo — /a/source
 History: A task
 2026-10-02  Note · agent
             A note


















 ? Help  h/← Back  r Read again
"""
HELP = """\
                              battodo — /a/source
 Help: task
 j/↓        move down
 k/↑        move up
 g/home     go to the first line
 G/end      go to the last line
 :          type a command, then press enter to run it
 r          read the source again
 J          scroll a long message at the top down
 K          scroll a long message at the top up
 ⏎          open the form that updates the task or subtask, or open the list
 space      open the form of the task or subtask, or reopen a ticked subtask
 e          on a task: open the form that changes it
 E          on a task: open the form that changes the subtask under the cursor
 n          on a task: open the form that adds a note to it
 N          on a task: open the form of a note on the subtask under the cursor
 o          open the form of a new task, or on a task that of a new subtask
 d          on a task: open the form that closes it, as Complete
 x          on a task: open the form that closes it, as scratched
 D          on a task: open the form that closes the subtask under the cursor
 i          on a task: open its history, the newest event first
 I          on a task: open the history of the subtask under the cursor
 h/←/esc/q  go back
 ?          show the keys of the page, or go back from them
 pgdn       move down by a page
 pgup       move up by a page
 ^q/^c      quit. While text is selected, ctrl+c copies it

 Commands
 :x/:wq           save a change, and go back. At home, say how to quit
 :q/:qa/:q!/:qa!  quit
 :e/:edit         read the source again
 :h/:help         show the keys of the page
 h/← Back
"""
FORM = """\
 New task
 List         a-list
 Title !      needed
 Due          such as 2026-08-31
 Priority     a whole number
 Tags         home�
 Effort       a whole number of 1 or more
 Repeat       such as 7d or weekly:mon
 Description  enter starts a line, ctrl+s saves


 A field shows � for each character that a screen cannot show. The text of the
 task keeps the character itself, unless btodo refuses it: then delete the �.
 Writer
 Recorded as  agent
              The name is a label that the writing program supplied.
              It does not prove who wrote the record.





 ? Help  ⏎ Edit  ^s Save  esc Back  u Undo  ^r Redo  : Command
 a title is needed: type one, then press ctrl+s\
"""
QUESTION = """\
 This is the last open subtask. Tick it and complete the parent task?
 Parent       A task with each part
 Parent ID    ab12cd
 List         a-list
 ID           st01ab
 Title        An open step
 Due          -
 Subtasks     0 open
 Recorded as  agent
              The name is a label that the writing program supplied.
              It does not prove who wrote the record.










 Press y to confirm, or n to go back.
 n No
"""


class LookTests(IsolatedAsyncioTestCase):
    """End-to-end tests for the look of each screen of battodo.tui."""

    maxDiff = None

    async def asyncSetUp(t) -> None:
        # The application needs the running loop of the test.
        t.app = todo_app(t, look_source(t), top='2')
        # The path of a temporary directory is another one for each test.
        t.app.sub_title = '/a/source'

    async def test_home(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        start = after_real_keys()

        async with t.app.run_test(size=(80, 24)) as pilot:
            # The refusal of a close stays in the banner of the home screen.
            await press_with_pause(pilot, 'j', 'j', 'l', 'g', 'space')
            await settled(pilot)
            await pilot.press('escape')
            for time, name in ((0.0, 'k'), (0.125, 'q')):
                t.app.post_message(key_at(start + time, name))
            await unchanged(pilot)
            ret = page(t.app)

        t.assertEqual(ret, HOME)

    async def test_list(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('enter')
            ret = page(t.app)

        t.assertEqual(ret, LIST)

    async def test_empty_list(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('a', 'G', 'enter')
            ret = page(t.app)

        t.assertEqual(ret, EMPTY_LIST)

    async def test_task(t) -> None:
        start = after_real_keys()

        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l')
            for time, name in ((0.0, 'j'), (0.125, 'r')):
                t.app.post_message(key_at(start + time, name))
            await unchanged(pilot)
            ret = page(t.app)

        t.assertEqual(ret, TASK)

    async def test_history(t) -> None:
        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('j', 'l', 'i')
            await pilot.pause()
            ret = page(t.app)

        t.assertEqual(ret, HISTORY)

    async def test_help(t) -> None:
        async with t.app.run_test(size=(80, 35)) as pilot:
            await pilot.press('j', 'l', '?')
            ret = page(t.app)

        t.assertEqual(ret, HELP)

    async def test_form(t) -> None:
        no_burst(t)

        async with t.app.run_test(size=(80, 24)) as pilot:
            await pilot.press('o')
            # The form refuses an empty title, and it marks a character that
            # shows nothing.
            await fill(pilot, '', '', '', 'home\u200b')
            await send(pilot)
            await unchanged(pilot)
            ret = page(t.app)

        t.assertEqual(ret, FORM)

    async def test_question(t) -> None:
        quick_tick(t)
        no_burst_time(t)
        async with t.app.run_test(size=(80, 24)) as pilot:
            await press_with_pause(pilot, 'j', 'l', 'k', 'j', 'space')
            await settled(pilot)
            ret = page(t.app)

        t.assertEqual(ret, QUESTION)


def look_source(t: IsolatedAsyncioTestCase) -> Path:
    """A list whose first task has each part of a page, and an empty list."""
    source = source_dir(t)
    write(
        source,
        'a-list',
        '- [ ] A task with each part'
        ' [P:3] [LOE:8] [DUE:2026-08-01] [ID:ab12cd]',
        '      A line of the description',
        '  - [x] A closed step',
        '  - [ ] An open step [ID:st01ab]',
        '- [ ] A task without an id [P:2]',
        '  - [ ] A step without an id',
        '- [ ] A task that the view holds back [P:1]',
    )
    write(source, 'empty-list')
    write_notes(source, 'A note')
    return source


def page(app: TodoApp) -> str:
    """Each line of the screen, without the space at its end."""
    strips = app.screen._compositor.render_strips()
    return '\n'.join(strip.text.rstrip() for strip in strips)
