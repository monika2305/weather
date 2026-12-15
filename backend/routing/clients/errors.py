class ExternalAPIError(Exception):
    """A third-party API failed or returned something unusable (HTTP 502)."""


class InputError(Exception):
    """The user's input cannot be served, e.g. an address that does not geocode (HTTP 400)."""
