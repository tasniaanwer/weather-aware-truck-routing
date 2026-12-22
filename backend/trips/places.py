"""Find the origin and destination from what the driver types."""
import re
from hashlib import sha256

from django.core.cache import cache

from .errors import ProviderError
from .providers import photon, towns

LIMIT = 5
PHOTON_DOWN = "photon-down"


def _by_name(query):
    """Photon knows addresses. If it fails, towns alone still let the driver plan a trip."""
    if not cache.get(PHOTON_DOWN):
        try:
            return photon.search(query)
        except ProviderError:
            cache.set(PHOTON_DOWN, True, 60)  # do not make every keystroke wait for it
    return towns.by_name(query)


def search(query):
    key = f"places:{sha256(query.lower().encode()).hexdigest()}"
    if (found := cache.get(key)) is None:
        # Photon puts many postcodes in the wrong town.
        by_postcode = towns.by_postcode(query) if re.fullmatch(r"[0-9]{4,6}", query) else []
        found = (by_postcode or _by_name(query))[:LIMIT]
        cache.set(key, found, 60 if cache.get(PHOTON_DOWN) else 24 * 3600)
    return found
