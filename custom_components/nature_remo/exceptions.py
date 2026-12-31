"""Errors with a message in the language of the user."""

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN


class NatureRemoError(HomeAssistantError):
    """A request or a command that failed."""

    def __init__(self, key: str, **placeholders: str) -> None:
        """Take the message from the exceptions section of the translations."""
        super().__init__(
            translation_domain=DOMAIN,
            translation_key=key,
            translation_placeholders=placeholders,
        )


class NatureRemoRateLimitError(NatureRemoError):
    """Nature Remo refused a request, because the account used up its requests."""

    def __init__(self, retry_after: int) -> None:
        """Keep the seconds until the next request can succeed."""
        super().__init__("rate_limited", seconds=str(retry_after))
        self.retry_after = retry_after
