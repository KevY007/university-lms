"""Validation for course meeting links (Jitsi / Google Meet / Zoom / Teams ...)."""
from __future__ import annotations

import re
from typing import Optional
from urllib.parse import urlsplit

MAX_LENGTH = 500
_CONTROL_OR_SPACE = re.compile(r"[\s\x00-\x1f\x7f]")


def normalize_meeting_url(value: Optional[str]) -> Optional[str]:
    """Return a clean https URL, or None for empty input. Raises ``ValueError`` when invalid.

    Only ``https://`` links with a real host are accepted: no ``http``, ``javascript:``,
    ``data:``, ``file:`` or credentials embedded in the URL.
    """
    if value is None:
        return None
    url = value.strip()
    if not url:
        return None
    if len(url) > MAX_LENGTH:
        raise ValueError(f"The meeting link must be at most {MAX_LENGTH} characters.")
    if _CONTROL_OR_SPACE.search(url):
        raise ValueError("The meeting link must not contain spaces or control characters.")
    try:
        parts = urlsplit(url)
    except ValueError:
        raise ValueError("That is not a valid link.")
    if parts.scheme.lower() != "https":
        raise ValueError("The meeting link must start with https://")
    if not parts.hostname or "." not in parts.hostname:
        raise ValueError("The meeting link needs a valid host name.")
    if parts.username or parts.password:
        raise ValueError("The meeting link must not contain a username or password.")
    return url
