"""External data connectors.

Contract for every connector in this package:
  * Each returns a ``Feed`` (list of items + a ``live`` flag + ``source`` name).
  * If its key/endpoint is missing or a call fails, it returns clearly flagged
    ``live=False`` sample data — never an exception, never an empty screen.
This is what makes the prototype demoable on day one and progressively "lights
up" as the user adds keys.
"""
from .base import Feed, http_get_json  # noqa: F401
