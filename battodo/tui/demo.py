"""Demo todo lists for a trial of the screens, dated around one day."""

from datetime import date, timedelta
from pathlib import Path

# The text of each list by its name. The names in braces are the days of
# `DemoLists`.
LISTS = {
    'work': """# Work

## Open

- [ ] Send the invoice [P:5] [LOE:1] [DUE:{yesterday}] \
[ADDED:{last_week}] [ID:dw01aa]
      The template is in the shared folder.
- [ ] Prepare the workshop [P:4] [LOE:5] [DUE:{next_week}] [TAGS:talk] \
[ADDED:{last_week}] [ID:dw02aa]
      Two hours, for about ten people.
      The room has a projector.
  - [x] Book the room
  - [ ] Write the outline [DUE:{tomorrow}]
  - [ ] Print the handouts
- [ ] Answer the survey [P:1] [LOE:1] [ADDED:{last_week}] [ID:dw03aa]
- [ ] Review the budget [P:3] [LOE:3] [DUE:{tomorrow}] \
[ADDED:{last_week}] [ID:dw04aa]
- [ ] Update the contact list [P:1] [ADDED:{last_week}] [ID:dw05aa]
- [ ] Plan the team lunch [P:2] [LOE:2] [ADDED:{yesterday}] [ID:dw06aa]
- [ ] Archive the old project [P:1] [LOE:2] [ADDED:{yesterday}] [ID:dw07aa]
""",
    'chores': """# Chores

## Open

- [ ] Water the plants [P:3] [LOE:1] [DUE:{today}] [REPEAT:7d] \
[ADDED:{last_week}] [ID:dc01aa]
      This task repeats: a close sets its next date.
- [ ] Buy groceries [P:4] [LOE:2] [DUE:{today}] [TAGS:shop] \
[ADDED:{yesterday}] [ID:dc02aa]
  - [ ] Milk
  - [ ] Bread
- [ ] Repair the lamp [P:1] [LOE:3] [ADDED:{last_week}] [ID:dc03aa]
""",
    'study': """# Study

## Open

- [ ] Read chapter four [P:3] [LOE:2] [DUE:{next_week}] [TAGS:book] \
[ADDED:{yesterday}] [ID:ds01aa]
- [ ] Practice ten new words [P:2] [LOE:1] [DUE:{tomorrow}] [REPEAT:1d] \
[ADDED:{last_week}] [ID:ds02aa]
""",
}


class DemoLists:
    """The demo lists in one new directory, dated around `today`."""

    def __init__(self, directory: Path, today: date) -> None:
        self._directory = directory
        self._today = today

    def write(self) -> None:
        """Make the directory and write each list.

        Raises
        ------
        FileExistsError
            The directory exists. Nothing is written, so the demo never
            lands among real lists.
        """
        self._directory.mkdir(parents=True)
        for name, text in LISTS.items():
            path = self._directory / f'{name}.md'
            path.write_text(text.format(**self._days))

    @property
    def _days(self) -> dict[str, date]:
        """The days that the texts name."""
        return {
            'last_week': self._today - timedelta(days=7),
            'yesterday': self._today - timedelta(days=1),
            'today': self._today,
            'tomorrow': self._today + timedelta(days=1),
            'next_week': self._today + timedelta(days=7),
        }
