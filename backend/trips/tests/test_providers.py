from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import SimpleTestCase

from trips import places
from trips.errors import ProviderError
from trips.providers import http, photon, towns


def response(status=200, body=None):
    return Mock(status_code=status, ok=status < 400, text="", json=lambda: body)


class FetchTests(SimpleTestCase):
    def fetch(self, *outcomes, service="place search"):
        session = Mock(request=Mock(side_effect=outcomes))
        with patch.object(http, "_session", return_value=session), patch.object(http.time, "sleep"):
            try:
                return http.fetch_json(service, "GET", "https://example.test")
            finally:
                self.calls = session.request.call_count

    def test_dropped_connection_is_retried_once(self):
        self.assertEqual(self.fetch(requests.ConnectionError(), response(body=[1])), (200, [1]))
        with self.assertRaises(ProviderError):
            self.fetch(requests.ConnectionError(), requests.ConnectionError())

    def test_timeout_is_not_retried(self):
        for timeout in (requests.ReadTimeout(), requests.ConnectTimeout()):
            with self.assertRaises(ProviderError):
                self.fetch(timeout)
            self.assertEqual(self.calls, 1)

    def test_rate_limit_advice_fits_the_service(self):
        with self.assertRaisesRegex(ProviderError, "wider checkpoint"):
            self.fetch(response(429), service="weather")
        with self.assertRaisesRegex(ProviderError, r"Wait a minute\.$"):
            self.fetch(response(429))


class PlaceSearchTests(SimpleTestCase):
    town = {
        "name": "Chicago",
        "admin1": "Illinois",
        "country_code": "US",
        "feature_code": "PPLA2",
        "latitude": 41.85,
        "longitude": -87.65,
        "postcodes": ["60601"],
    }

    def setUp(self):
        cache.clear()

    def search(self, query, photon_reply=None, towns_reply=None):
        with (
            patch.object(photon, "fetch_json", side_effect=[photon_reply]) as self.photon,
            patch.object(towns, "fetch_json", return_value=(200, towns_reply)),
        ):
            return [place["label"] for place in places.search(query)]

    def feature(self, name, kind, state="Missouri", country="US"):
        return {
            "properties": {"name": name, "type": kind, "state": state, "countrycode": country},
            "geometry": {"coordinates": [-90.2, 38.6]},
        }

    def test_city_comes_first_and_areas_are_left_out(self):
        found = [
            self.feature("St. Louis Airport", "house"),
            self.feature("Saint Louis County", "county"),
            self.feature("Saint Louis", "city"),
            self.feature("Saint-Louis", "city", "Grand Est", "FR"),
        ]
        labels = self.search("St. Louis", (200, {"features": found}))
        self.assertEqual(labels, ["Saint Louis, Missouri", "St. Louis Airport, Missouri"])

    def test_zip_code_gives_the_town_it_serves(self):
        reply = {"results": [self.town]}
        self.assertEqual(self.search("60601", towns_reply=reply), ["Chicago, Illinois 60601"])
        self.assertEqual(self.search("99999", towns_reply={}), [])

    def test_towns_take_over_when_photon_is_down(self):
        mountain = {**self.town, "name": "Chicago Peak", "feature_code": "MT"}
        reply = {"results": [self.town, mountain]}
        down = ProviderError("down")
        self.assertEqual(self.search("chicago", down, reply), ["Chicago, Illinois"])
        # The next search goes straight to the towns instead of waiting again.
        self.assertEqual(self.search("chicag", down, reply), ["Chicago, Illinois"])
        self.assertEqual(self.photon.call_count, 0)
