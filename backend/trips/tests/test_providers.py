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
    def fetch(self, *outcomes, service="place search", **options):
        session = Mock(request=Mock(side_effect=outcomes))
        with patch.object(http, "_session", return_value=session), patch.object(http.time, "sleep"):
            try:
                return http.fetch_json(service, "GET", "https://example.test", **options)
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

    def test_a_usually_quick_service_is_asked_again_after_a_timeout(self):
        outcome = self.fetch(requests.ReadTimeout(), response(body=[1]), retry_slow=True)
        self.assertEqual((outcome, self.calls), ((200, [1]), 2))
        with self.assertRaises(ProviderError):
            self.fetch(requests.ReadTimeout(), requests.ReadTimeout(), retry_slow=True)

    def test_rate_limit_advice_fits_the_service(self):
        with self.assertRaisesRegex(ProviderError, "wider checkpoint"):
            self.fetch(response(429), service="weather")
        with self.assertRaisesRegex(ProviderError, r"Wait a minute\.$"):
            self.fetch(response(429))


class PlaceSearchTests(SimpleTestCase):
    town = {
        "name": "Chicago",
        "admin1": "Illinois",
        "country": "United States",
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

    def feature(self, name, kind, state="Missouri", country="United States"):
        return {
            "properties": {"name": name, "type": kind, "state": state, "country": country},
            "geometry": {"coordinates": [-90.2, 38.6]},
        }

    def test_city_comes_first_and_areas_are_left_out(self):
        found = [
            self.feature("St. Louis Airport", "house"),
            self.feature("Saint Louis County", "county"),
            self.feature("Saint Louis", "city"),
            self.feature("Saint-Louis", "city", "Grand Est", "France"),
        ]
        labels = self.search("St. Louis", (200, {"features": found}))
        self.assertEqual(
            labels,
            [
                "Saint Louis, Missouri, United States",
                "Saint-Louis, Grand Est, France",
                "St. Louis Airport, Missouri, United States",
            ],
        )

    def test_postcode_gives_the_towns_it_serves_in_any_country(self):
        reply = {"results": [self.town]}
        self.assertEqual(
            self.search("60601", towns_reply=reply), ["Chicago, Illinois 60601, United States"]
        )
        brussels = {**self.town, "name": "Brussels", "admin1": "Brussels Capital",
                    "country": "Belgium", "postcodes": ["1000"]}
        sofia = {**self.town, "name": "Sofia", "admin1": "Sofia-Capital",
                 "country": "Bulgaria", "postcodes": ["1000"]}
        self.assertEqual(
            self.search("1000", towns_reply={"results": [brussels, sofia, self.town]}),
            ["Brussels, Brussels Capital 1000, Belgium", "Sofia, Sofia-Capital 1000, Bulgaria"],
        )

    def test_unknown_postcode_is_searched_as_a_name(self):
        self.assertEqual(self.search("99999", (200, {"features": []}), {}), [])
        self.assertEqual(self.photon.call_count, 1)

    def test_towns_take_over_when_photon_is_down(self):
        mountain = {**self.town, "name": "Chicago Peak", "feature_code": "MT"}
        reply = {"results": [self.town, mountain]}
        down = ProviderError("down")
        self.assertEqual(self.search("chicago", down, reply), ["Chicago, Illinois, United States"])
        # The next search goes straight to the towns instead of waiting again.
        self.assertEqual(self.search("chicag", down, reply), ["Chicago, Illinois, United States"])
        self.assertEqual(self.photon.call_count, 0)
