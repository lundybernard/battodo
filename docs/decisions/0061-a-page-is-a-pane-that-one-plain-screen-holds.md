# 0061 — A page is a pane that one plain screen holds

Date: 2026-12-29
Status: Accepted

## Context

Each page of the terminal UI is a screen class of its own. It stands on a chain
of screen classes of this project, one for the time at which a screen shows, one
for the command line, and one for the frame of a page. Each class adds state and
methods to the same object.

A change of one class needs the whole chain in view, because each class can read
and change the state of the others. A page such as the help also takes parts
that it never uses. The project composes objects, and takes a base class only
where a dependency forces one. The UI toolkit forces one base for a screen and
one for a widget.

## Decision

A page is a pane: a widget that stands directly on a container of the toolkit.
One screen class holds one pane, and stands directly on the screen class of the
toolkit. The screen has what each page shares: the title, the line of the keys,
the message row, and an object with the rules of the command line. The pane has
its data, its widgets, and a table that names the action of each of its keys.

The screens of the toolkit stay the stack of the pages: a page above another one
is one more screen with its own pane.

## Options considered

### A pane for each page, on one plain screen (chosen)

- each class has one base, and the toolkit gives it [pro]
- a page shows what it shares through the public names of the screen [pro]
- the action of a key is a text in a table, so a test compares the table with
  the bindings of the screen [con]
- two kinds of page screen exist until the last page moves [con]

### Keep a screen class for each page

- no code moves [pro]
- each level of the chain can still change the state of the others [con]
- each new rule of a page finds its place in the chain, and the chain grows
  [con]

### Another UI toolkit

- it possibly does not need a base class for a page [pro]
- nothing in the way of this decision comes from the toolkit, so a change of it
  is not needed [con]
- every page and each of its tests would change [con]

## Rationale

The toolkit asks for one base class, and the rest of the chain was the choice of
this project. The parts that the pages share have clear borders, so one object
can hold each of them. A pane that knows only its own data is also the smallest
unit that a reader can check.

The bindings stand on the screen and not on the pane. The toolkit asks a pane
for a key only while one of its widgets has the focus, and a key can come before
that.

## Consequences

- The history and the help are panes. The page of a task, a list and the home
  page still stand on the old chain. Until they move, a change of what every
  page shares touches both kinds of screen.
- An action that needs the screen belongs to the screen: a key can come before
  the pane stands on it.
- The chain loses a level only when its last page has moved.
- A command of a page names its target in its action, because the program runs
  it and not the pane.

## Amendment — 2026-12-30

The page of a task is a pane. A list and the home page still stand on the old
chain.

An entry in the table of a pane is one of two things: the name of an action, or
a method of the pane. The method gives the screen a reply for its key: a message
to post, a pane to open, or a line to say. The screen acts on the reply. The
pane posts no message and opens no page. So a test compares the reply without a
running application.

The message holds the screen, because the program checks that the page that
asks is still the highest one. A hint above the text is not a reply: the pane
shows it, because it holds the widget of the hint.

## Amendment — 2026-12-30: every page is a pane

The home page and a list are panes too, so one screen class holds every page.
The classes `HomeScreen`, `ListScreen`, `LineScreen` and `PageScreen` are gone.
A form and a question are not pages, and each of them keeps a screen class.

Each pane says whether one of its keys can ask for a write, and whether its page
stays after that write. The screen has no default for either, so the type check
fails for a pane that leaves one out.

The home page has a key and a state that a list does not have, and a list has a
name, so they are two panes. Both hold an object with the parts that they share.
This object is not a widget, so it adds no level to the widgets that a message
passes.

One message opens a line, for a key and for a click. The screen checks that it
is the highest one, and the pane gives the reply.
