from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.core.cache import cache, caches
from django.test import SimpleTestCase

from trips import corridor, planner, route_options
from trips.errors import ProviderError, TripError
from trips.geo import decode_polyline, interpolate, simplify
from trips.providers import valhalla
from trips.providers.open_meteo import FIELDS, Forecast
from trips.providers.valhalla import Path


def straight_path(miles=100, hours=2.0, lat=40.0):
    """West to east along a parallel, one point per mile, constant speed."""
    steps = range(miles + 1)
    return Path(
        [(lat, -100 + i / 52.9) for i in steps],
        [float(i) for i in steps],
        [hours * 3600 * i / miles for i in steps],
        {"I 80 West": miles},
    )


def forecast(start, hours=96, **values):
    return Forecast("America/Chicago", start, {f: values.get(f, [0.0] * hours) for f in FIELDS})


class CheckpointTests(SimpleTestCase):
    def test_marks_include_both_ends(self):
        self.assertEqual(planner.checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(planner.checkpoint_miles(50, 25), [0, 25, 50])
        self.assertEqual(planner.checkpoint_miles(50.4, 25), [0, 25, 50.4])
        self.assertEqual(planner.checkpoint_miles(0.5, 10), [0, 0.5])

    def test_stretches_cover_the_route_exactly(self):
        stretches = planner.covered_stretches([0, 25, 50, 60])
        self.assertEqual(stretches, [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_and_rain_uses_the_hour_being_driven(self):
        f = forecast(0, wind_speed_10m=[10, 20, 30], rain=[0.1, 0.2, 0.3], showers=[0, 0.05, 0])
        self.assertEqual(f.at(1800).wind_mph, 15)
        self.assertEqual(f.at(1800).rain_in_hr, 0.25)
        self.assertEqual(f.at(3600).rain_in_hr, 0.3)

    def test_level_is_judged_on_the_figures_shown(self):
        f = forecast(0, wind_speed_10m=[34.96] * 3, rain=[0.7] * 3, showers=[0.1] * 3)
        self.assertEqual((f.at(1800).wind_mph, f.at(1800).rain_in_hr), (35.0, 0.8))

    def test_missing_data_is_an_error_not_low_risk(self):
        with self.assertRaises(ProviderError):
            forecast(0, wind_speed_10m=[None, None, None]).at(1800)
        with self.assertRaises(ProviderError):
            forecast(0, hours=2).at(7200)


class PlanTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def test_weather_is_read_at_arrival_time_not_departure(self):
        in_two_days = datetime.now(UTC) + timedelta(days=2)
        local = in_two_days.replace(minute=0, second=0, microsecond=0, tzinfo=None)
        departure = planner.localize(local, "America/Chicago")
        # A storm that begins exactly four hours after departure.
        wind = [50.0 if hour >= 4 else 5.0 for hour in range(96)]
        storm = forecast(int(departure.timestamp()), wind_speed_10m=wind)
        paths = [straight_path(hours=3.0), straight_path(hours=8.0, lat=41.0)]
        with (
            patch.object(planner.open_meteo, "timezone_at", return_value="America/Chicago"),
            patch.object(planner.open_meteo, "forecasts", side_effect=lambda p, *_: [storm] * len(p)),
            patch.object(planner, "find_routes", return_value=paths),
        ):
            result = planner.plan((40, -100), (40, -98), local, 20_000, 25)
        fast, slow = result["routes"]
        self.assertEqual(result["recommendation"]["route_id"], fast["id"])
        self.assertEqual(fast["worst_level"], "LOW")
        levels = [c["level"] for c in slow["checkpoints"]]
        self.assertEqual(levels, ["LOW", "LOW", "SEVERE", "SEVERE", "SEVERE"])
        self.assertEqual(slow["checkpoints"][2]["eta"] - result["departure"], 4 * 3600)
        self.assertEqual(slow["miles_by_level"]["SEVERE"], 62.5)
        self.assertEqual(sum(slow["miles_by_level"].values()), slow["distance_mi"])
        self.assertIn("Only 2", result["notice"])

    def test_route_names_are_short_and_never_repeat(self):
        roads = [
            {"I 80 West": 90, "I 80": 60, "US 30": 20, "West 5th Avenue": 95},
            {"US 30": 90, "I 80": 60, "NE 2": 20},
            {"Main Street": 5},
        ]
        paths = [straight_path() for _ in roads]
        for path, road_miles in zip(paths, roads):
            path.road_miles = road_miles
        self.assertEqual(
            planner.route_names(paths),
            ["via I-80 and US 30", "via US 30 and NE 2", "Local roads, option 3"],
        )


    def name(self, road_miles, miles=100):
        path = straight_path(miles)
        path.road_miles = road_miles
        return planner.route_names([path])[0]

    def test_road_numbers_from_other_countries(self):
        self.assertEqual(self.name({"N1": 83, "AH2": 80, "N105": 5}), "via N1 and N105")
        self.assertEqual(self.name({"A 9": 87, "E 51": 37, "B 2": 2}), "via A 9 and B 2")
        self.assertEqual(self.name({"BR-116": 90, "Rodovia Presidente Dutra": 90}), "via BR-116")
        self.assertEqual(self.name({"27": 60, "TAH 1": 40, "21": 20}), "via Road 27 and Road 21")

    def test_named_expressways_name_the_route_when_few_roads_are_numbered(self):
        roads = {"Delhi - Vadodara Expressway": 57, "NH248A": 5, "Sardar Patel Marg": 8}
        self.assertEqual(self.name(roads), "via Delhi - Vadodara Expressway and NH248A")
        tokyo = {"新東名高速道路": 65, "Shin-Tomei Expressway": 65, "E1": 6}
        self.assertEqual(self.name(tokyo), "via Shin-Tomei Expressway and E1")

    def test_a_trip_far_too_long_is_refused_before_routing(self):
        with patch.object(planner, "find_routes") as find_routes:
            with self.assertRaisesRegex(TripError, "about .* two parts"):
                planner.plan((23.81, 90.41), (51.5, -0.12), None, 40_000, 50)
        find_routes.assert_not_called()

class TruckAccessTests(SimpleTestCase):
    """Roads mapped as closed to trucks are a last resort, and are always flagged."""

    trip = {
        "legs": [
            {
                "shape": "_p~iF~ps|U_ulLnnqC",
                "maneuvers": [
                    {"begin_shape_index": 0, "end_shape_index": 1, "length": 10, "time": 600}
                ],
            }
        ]
    }

    def route(self, *responses):
        with patch.object(valhalla, "fetch_json", side_effect=responses) as fetch:
            return valhalla.route((38, -120), (40, -120), 40_000), fetch.call_count

    def test_open_road_is_not_flagged(self):
        paths, calls = self.route((200, {"trip": self.trip}))
        self.assertEqual((paths[0].restricted, calls), (False, 1))

    def test_a_town_centre_without_truck_roads_looks_further_out(self):
        no_path = (400, {"error_code": 442})
        with patch.object(valhalla, "fetch_json", side_effect=[no_path, (200, {"trip": self.trip})]) as fetch:
            paths = valhalla.route((38, -120), (40, -120), 40_000)
        wider = fetch.call_args.kwargs["json"]
        self.assertFalse(paths[0].restricted)
        self.assertEqual([p["radius"] for p in wider["locations"]], [1500, 1500])
        self.assertNotIn("hgv_no_access_penalty", wider["costing_options"]["truck"])

    def test_closed_roads_are_the_last_resort_and_flagged(self):
        no_path = (400, {"error_code": 442})
        paths, calls = self.route(no_path, no_path, (200, {"trip": self.trip}))
        self.assertEqual((paths[0].restricted, calls), (True, 3))

    def test_no_route_at_all_is_reported(self):
        refused = (400, {"error_code": 171})
        with self.assertRaises(TripError):
            self.route(refused, refused, refused)


class RouteOptionTests(SimpleTestCase):
    def test_overlapping_routes_are_not_distinct(self):
        self.assertFalse(route_options.is_distinct(straight_path(), [straight_path()]))
        self.assertTrue(route_options.is_distinct(straight_path(lat=40.5), [straight_path()]))

    def test_missing_alternates_are_filled_by_sensible_detours(self):
        caches["routes"].clear()
        detours = [
            straight_path(),  # same road: rejected
            None,  # doubles back: rejected
            straight_path(lat=41, hours=2.5),
            straight_path(lat=42, hours=9),  # far too slow: rejected
            straight_path(lat=39, hours=2.2),
        ]
        with (
            patch.object(route_options, "_routes", return_value=[straight_path()]),
            patch.object(route_options, "_detour", side_effect=detours),
        ):
            found = route_options.find_routes((40, -100), (40, -98), 1000)
        self.assertEqual([p.seconds[-1] / 3600 for p in found], [2.0, 2.2, 2.5])

    def test_route_that_stops_short_of_the_destination_is_refused(self):
        caches["routes"].clear()
        with (
            patch.object(route_options, "_routes", return_value=[straight_path()]),
            self.assertRaisesMessage(TripError, "No road route"),
        ):
            route_options.find_routes((40, -100), (48.85, 2.35), 1000)

    def test_outage_during_detours_keeps_the_routes_already_found(self):
        caches["routes"].clear()
        with (
            patch.object(route_options, "_routes", return_value=[straight_path()]),
            patch.object(route_options, "_detour", side_effect=ProviderError("down")) as detour,
        ):
            self.assertEqual(len(route_options.find_routes((40, -100), (40, -98), 1000)), 1)
        self.assertEqual(detour.call_count, 1)


class GeoTests(SimpleTestCase):
    def test_decode_polyline(self):
        points = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
        rounded = [(round(lat, 3), round(lon, 3)) for lat, lon in points]
        self.assertEqual(rounded, [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)])

    def test_simplify_keeps_corners(self):
        self.assertEqual(simplify([(0, 0), (0, 1), (0, 2), (1, 2)]), [0, 2, 3])

    def test_interpolate_clamps(self):
        values = [interpolate(x, [0, 10], [0, 100]) for x in (-1, 5, 11)]
        self.assertEqual(values, [0, 50, 100])

    def test_corridor_respects_point_budget(self):
        grid = corridor.build([straight_path(miles=900), straight_path(miles=900, lat=43)])
        self.assertLessEqual(len(grid["points"]), corridor.MAX_POINTS)
        self.assertGreater(len(grid["points"]), 60)


class ApiTests(SimpleTestCase):
    def post(self, **changes):
        body = {
            "origin": {"lat": 40, "lon": -100},
            "destination": {"lat": 41, "lon": -100},
            "departure_local": "2030-01-01T08:00",
            "load_lb": 30000,
            "interval_mi": 25,
            **changes,
        }
        return self.client.post("/api/plan", body, content_type="application/json")

    def test_bad_input_is_rejected_with_a_message(self):
        for changes in (
            {"interval_mi": 30},
            {"load_lb": -1},
            {"destination": {"lat": 40, "lon": -100}},
            {"departure_local": "2030-01-01T08:00Z"},
        ):
            with self.subTest(changes=changes):
                response = self.post(**changes)
                self.assertEqual(response.status_code, 400)
                self.assertTrue(response.json()["error"])

    def test_past_and_far_departures_are_rejected(self):
        with patch.object(planner.open_meteo, "timezone_at", return_value="America/Chicago"):
            past = self.post(departure_local="2020-01-01T08:00")
            far = self.post(departure_local="2090-01-01T08:00")
            farthest = self.post(departure_local="9999-12-31T23:59")
        self.assertIn("already passed", past.json()["error"])
        self.assertIn("do not reach", far.json()["error"])
        self.assertEqual(farthest.status_code, 422)
