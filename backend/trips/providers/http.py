"""One place for outbound requests, so failures always read the same way."""
import logging
import threading
import time

import requests

from ..errors import ProviderError

log = logging.getLogger(__name__)
_local = threading.local()
BRIEF_FAILURES = (502, 503, 504)


def _session():
    if not hasattr(_local, "session"):
        _local.session = requests.Session()
        _local.session.headers["User-Agent"] = "weather-aware-truck-routing/1.0"
    return _local.session


def _send(method, url, retry_slow, **kwargs):
    """Send once, and once more after a brief failure. Every call here only reads data."""
    try:
        response = _session().request(method, url, **kwargs)
        if response.status_code not in BRIEF_FAILURES:
            return response
    except requests.Timeout:
        if not retry_slow:
            raise  # already waited long enough
    except requests.ConnectionError:
        pass  # often an idle connection the server has closed
    time.sleep(1)
    return _session().request(method, url, **kwargs)


def fetch_json(service, method, url, timeout=30, accept_status=(), retry_slow=False, **kwargs):
    """Return (status, body). Any error status not in accept_status raises ProviderError.

    `retry_slow` asks once more after a timeout, for a service that is usually quick.
    """
    try:
        response = _send(method, url, retry_slow, timeout=timeout, **kwargs)
        if response.status_code == 429:
            advice = ", or use a wider checkpoint spacing" if service == "weather" else ""
            raise ProviderError(
                f"The {service} service is limiting requests. Wait a minute{advice}."
            )
        if not response.ok and response.status_code not in accept_status:
            log.warning("%s returned %s: %s", service, response.status_code, response.text[:300])
            raise ProviderError(f"The {service} service returned an error. Try again shortly.")
        return response.status_code, response.json()
    except requests.RequestException as exc:
        log.warning("%s request failed: %s", service, exc)
        raise ProviderError(f"The {service} service did not respond. Try again shortly.") from exc
