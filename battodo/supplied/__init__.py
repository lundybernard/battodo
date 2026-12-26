"""The values a caller supplies to a write, read before any write.

Each class reads one supplied input and refuses a value that does not
read: the fields, title, description and list an update names, a title,
the title of a list, a description, the fields of a task, the
attributes of an event, and the day of a change or a note. A write object
reads them before it writes anything, so a refusal leaves the source as
it was.

The package re-exports the names of its modules that production code
outside it reads. A test imports any other name from the module that
defines it.
"""

from .attributes import SuppliedAttributes
from .day import SuppliedDay
from .description import SuppliedDescription
from .edit import CLEAR_TOKEN, SuppliedEdit
from .fields import SuppliedFields
from .text import SuppliedListTitle, SuppliedTitle
