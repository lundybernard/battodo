"""Property tests for the undo and the redo of the edits of a form."""

from unittest import TestCase

from hypothesis import given
from hypothesis import strategies as st

from battodo.tui.form_steps import Step, Steps

NAMES = ('title', 'due', 'description')
# A move of the focus to a field, with the text that the user leaves in it, or
# to a line. Few letters make an edit without a change likely.
MOVES = st.tuples(
    st.sampled_from((*NAMES, None)), st.text(alphabet='ab', max_size=2)
)
ACTIONS = st.lists(st.one_of(MOVES, st.sampled_from(('undo', 'redo'))))


class StepsTests(TestCase):
    """Property tests for battodo.tui.form_steps.Steps."""

    @given(ACTIONS)
    def test_steps(t, actions: list[tuple[str | None, str] | str]) -> None:
        form = Form()
        first = dict(form.texts)
        for action in actions:
            if action == 'undo':
                form.undo()
            elif action == 'redo':
                form.redo()
            else:
                form.move(*action)
        while form.redo():
            pass
        last = dict(form.texts)

        # Each text is the one that the undone edit left.
        while step := form.undo():
            t.assertEqual(form.replaced, step.after)
        undone = dict(form.texts)
        while step := form.redo():
            t.assertEqual(form.replaced, step.before)

        t.assertEqual(undone, first)
        t.assertEqual(form.texts, last)


class Form:
    """A model of a form: its texts, and the text that a step replaced."""

    def __init__(self) -> None:
        self.texts = dict.fromkeys(NAMES, '')
        self.replaced = ''
        self._steps = Steps()

    def move(self, name: str | None, text: str) -> None:
        """Go to the field `name`, and leave `text` in it, or go to a line."""
        self._steps.move(name, dict(self.texts))
        if name is not None:
            self.texts[name] = text

    def undo(self) -> Step | None:
        """Go to a line, and take the last edit back."""
        self.move(None, '')
        step = self._steps.undo()
        if step:
            self._put(step.name, step.before)
        return step

    def redo(self) -> Step | None:
        """Go to a line, and repeat the edit of the last undo."""
        self.move(None, '')
        step = self._steps.redo()
        if step:
            self._put(step.name, step.after)
        return step

    def _put(self, name: str, text: str) -> None:
        """Put `text` in the field `name`."""
        self.replaced, self.texts[name] = self.texts[name], text
