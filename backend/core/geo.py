"""Rough location (city, region, country) for an IP address, shown next to shared test-login sign-ins.

Lookups go to ipapi.co over HTTPS, only for public addresses, and are cached for a day so each address is
looked up once. Set GEO_LOOKUP=0 to turn this off; the page then shows the IP address alone.
"""

import ipaddress
import json
import urllib.request

from django.conf import settings
from django.core.cache import cache

CACHE_SECONDS = 24 * 60 * 60
TIMEOUT_SECONDS = 2


def location_for(ip):
    """'Omaha, Nebraska, United States', or '' when the address is private, unknown or the lookup fails."""
    if not ip or not settings.GEO_LOOKUP:
        return ""
    try:
        if not ipaddress.ip_address(ip).is_global:
            return ""
    except ValueError:
        return ""
    key = f"geo:{ip}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    place = ""
    try:
        with urllib.request.urlopen(f"https://ipapi.co/{ip}/json/", timeout=TIMEOUT_SECONDS) as response:
            data = json.load(response)
        if not data.get("error"):
            place = ", ".join(p for p in (data.get("city"), data.get("region"), data.get("country_name")) if p)
    except (OSError, ValueError):
        return ""  # don't cache failures; try again next load
    cache.set(key, place, CACHE_SECONDS)
    return place
