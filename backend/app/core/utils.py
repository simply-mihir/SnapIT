"""
Utility functions: Base62 encoding, short ID generation, URL validation.
"""
import ipaddress
import secrets
import string
from typing import Optional
from urllib.parse import urlparse

import validators

BASE62_ALPHABET = string.ascii_letters + string.digits  # a-zA-Z0-9


def generate_short_id(length: int = 7) -> str:
    """
    Generate a cryptographically secure Base62 random short ID.

    Using secrets.choice avoids the predictability of random.choice and
    gives us ~62^length total namespace (62^7 ≈ 3.5 trillion combinations).
    """
    return "".join(secrets.choice(BASE62_ALPHABET) for _ in range(length))


def is_valid_url(url: str) -> bool:
    """
    Validate a URL's structure and scheme.

    Rejects anything without http(s) scheme to prevent open-redirect
    style abuse via javascript: or data: URIs.
    """
    if not url or len(url) > 2048:
        return False
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.netloc:
        return False
    return bool(validators.url(url))


def target_host_problem(url: str, own_host: str = "", blocked: list[str] | None = None) -> Optional[str]:
    """
    Return a reason string if the destination should not be shortened, else None.
    Blocks loopback/private/internal hosts, links back to this service
    (redirect loops) and operator-configured blocked domains.
    """
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if not host:
        return "Invalid URL."
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return "Links to local or internal addresses are not allowed."
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast or ip.is_unspecified:
            return "Links to private or reserved IP addresses are not allowed."
    except ValueError:
        pass  # a normal hostname
    if own_host and host == own_host.lower():
        return "Links that point back to this service are not allowed."
    for d in blocked or []:
        if host == d or host.endswith("." + d):
            return "This domain is not allowed."
    return None


ALIAS_ALLOWED = set(string.ascii_letters + string.digits + "-_")


def is_valid_alias(alias: str) -> bool:
    """
    Custom aliases must be 3-32 chars, alphanumeric + dash/underscore only.
    Reserved words blocked to avoid collisions with API routes.
    """
    if not alias or not (3 <= len(alias) <= 32):
        return False
    if not all(c in ALIAS_ALLOWED for c in alias):
        return False
    reserved = {"api", "shorten", "docs", "redoc", "openapi.json", "health", "admin", "static"}
    if alias.lower() in reserved:
        return False
    return True


def normalize_url(url: str) -> str:
    """Strip whitespace and lowercase the scheme/host for consistency."""
    url = url.strip()
    parsed = urlparse(url)
    return parsed._replace(
        scheme=parsed.scheme.lower(),
        netloc=parsed.netloc.lower(),
    ).geturl()
