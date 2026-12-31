"""Constants for the Nature Remo integration."""

from datetime import timedelta
from typing import Final

DOMAIN: Final = "nature_remo"

CONF_COOL_TEMP: Final = "cool_temperature"
CONF_HEAT_TEMP: Final = "heat_temperature"
DEFAULT_COOL_TEMP: Final = 28
DEFAULT_HEAT_TEMP: Final = 20
UPDATE_INTERVAL: Final = timedelta(seconds=60)
