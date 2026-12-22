from django.test import SimpleTestCase

from trips.recommend import recommend


def route(id, no_travel=0, severe=0, high=0, average=0.0, hours=10.0):
    miles = {"LOW": 100, "MODERATE": 0, "HIGH": high, "SEVERE": severe, "NO_TRAVEL": no_travel}
    return {"id": id, "miles_by_level": miles, "average_risk": average, "duration_s": hours * 3600}


class RecommendTests(SimpleTestCase):
    def best(self, *routes):
        return recommend(list(routes))[1]["route_id"]

    def test_fewest_severe_miles_wins_first(self):
        self.assertEqual(self.best(route("a", severe=20, hours=5), route("b", severe=10, high=90)), "b")

    def test_then_fewest_high_miles(self):
        self.assertEqual(self.best(route("a", high=20, hours=5), route("b", high=10, average=2)), "b")

    def test_then_lowest_average_risk(self):
        self.assertEqual(self.best(route("a", average=0.6, hours=5), route("b", average=0.3)), "b")

    def test_then_shortest_time(self):
        self.assertEqual(self.best(route("a", hours=11), route("b", hours=10)), "b")

    def test_invisible_risk_difference_falls_through_to_time(self):
        self.assertEqual(
            self.best(route("slow", average=0.111, hours=12), route("fast", average=0.114)), "fast"
        )

    def test_no_travel_route_loses_to_any_open_route(self):
        self.assertEqual(self.best(route("a", no_travel=0.3, hours=5), route("b", severe=300)), "b")

    def test_nothing_recommended_when_every_route_is_blocked(self):
        ranking, result = recommend([route("a", no_travel=50), route("b", no_travel=5)])
        self.assertIsNone(result["route_id"])
        self.assertEqual(ranking, ["b", "a"])

    def test_distance_reasons_carry_their_figures_for_other_units(self):
        result = recommend([route("a", high=20, hours=5), route("b", high=10)])[1]
        self.assertEqual(result["distances"], {"level": "High-risk", "best_mi": 10, "next_mi": 20})
        result = recommend([route("a", hours=11), route("b", hours=10)])[1]
        self.assertIsNone(result["distances"])

    def test_average_risk_reason_shows_two_decimals(self):
        result = recommend([route("a", average=0.05, hours=5), route("b", average=0.0)])[1]
        self.assertIn("0.00 against 0.05", result["reason"])
