"""Home Assistant test helpers from the plugin that matches the installed release."""

try:
    from pytest_homeassistant.common import MockConfigEntry, mock_restore_cache
except ModuleNotFoundError:
    from pytest_homeassistant_custom_component.common import MockConfigEntry, mock_restore_cache

__all__ = ["MockConfigEntry", "mock_restore_cache"]
