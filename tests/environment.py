"""An environment for a test run that no battodo setting of the host reaches.

The host's other variables stay. A cleared environment also hides the
variable that tells mutmut which mutant is active, so no test under it
runs against a mutant.

The module also holds the clock value `NOW`, and `configured`, which
builds configuration values.

Not named `*_test.py`, so the discovery pattern imports it without
collecting it.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime
from os import environ
from unittest.mock import patch
from zoneinfo import ZoneInfo

from battodo.conf import GlobalConfig, ViewConfig

# The zone of every fixture clock. A named zone, not a fixed offset, so
# a fixture date keeps its local day across a daylight-saving change.
TZ = ZoneInfo('America/Los_Angeles')

# Wednesday mid-morning.
NOW = datetime(2026, 8, 5, 10, 30, tzinfo=TZ)

# The `datetime` that a CLI run reads. A test patches it to pin the clock.
CLOCK = 'battodo.conf.datetime'

# The variable that names the source directory of a run. It outranks any
# config file in the checkout.
SOURCE_VAR = 'BATTODO_SOURCE_DIR'

# The variable that names the writer of a run, and the name that a test
# gives it. Without a name, a write reads the user database of the host.
ACTOR_VAR = 'BATTODO_ACTOR'
ACTOR = 'agent'

# The variables a run reads its configuration from: the environment
# source of the configuration, and the user config directory.
_CONFIG_PREFIX = 'BATTODO_'
_CONFIG_HOME = 'XDG_CONFIG_HOME'


@contextmanager
def isolate_environ(values: Mapping[str, str] | None = None) -> Iterator[None]:
    """Remove the battodo variables of the host, then set `values`.

    The writer is `ACTOR`, unless `values` names one. Every change is
    undone on exit.
    """
    with patch.dict(environ):
        for name in list(environ):
            if name.startswith(_CONFIG_PREFIX) or name == _CONFIG_HOME:
                del environ[name]
        environ[ACTOR_VAR] = ACTOR
        environ.update(values or {})
        yield


def configured(settings: dict[str, str]) -> GlobalConfig:
    """The configured values of a run: `settings`, over the defaults.

    The writer is `ACTOR`, unless `settings` names one.
    """
    values = {'actor': ACTOR} | settings
    top = {'source_dir', 'format', 'actor'} & values.keys()
    view = {name: values[name] for name in values.keys() - top}
    return GlobalConfig(
        ViewConfig(**view), **{name: values[name] for name in top}
    )
