from django.test import SimpleTestCase

from trips.risk import (
    RAIN_IN_HR,
    SNOW_IN_HR,
    Conditions,
    Level,
    assess,
    precipitation_level,
    severities,
    wind_level,
)

L, M, H, S, N = Level


def weather(wind=0.0, rain=0.0, snow=0.0):
    return Conditions(wind, wind, rain, snow)


class ThresholdTests(SimpleTestCase):
    def check(self, classify, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(classify(value), expected)

    def test_wind(self):
        self.check(
            wind_level,
            [(0, L), (24.9, L), (25, M), (34.9, M), (35, H), (44.9, H), (45, S), (54.9, S), (55, N)],
        )

    def test_rain(self):
        self.check(
            lambda v: precipitation_level(v, RAIN_IN_HR),
            [(0, L), (0.09, L), (0.1, M), (0.24, M), (0.25, H), (0.49, H), (0.5, S), (1.0, S), (1.01, N)],
        )

    def test_snow(self):
        self.check(
            lambda v: precipitation_level(v, SNOW_IN_HR),
            [(0, L), (0.49, L), (0.5, M), (1.0, H), (2.0, S), (3.0, S), (3.1, N)],
        )


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            (55, 0, N),
            (45, 30_000, S),
            (45, 30_001, N),
            (54.9, 45_000, N),
            (35, 40_000, H),
            (35, 40_001, S),
            (44.9, 60_000, S),
            (34.9, 60_000, M),
        ]
        for wind, load, expected in cases:
            with self.subTest(wind=wind, load=load):
                self.assertEqual(assess(weather(wind=wind), load).level, expected)

    def test_load_does_not_change_rain_or_snow(self):
        self.assertEqual(assess(weather(rain=0.3), 60_000).level, H)
        self.assertEqual(assess(weather(snow=1.5), 60_000).level, H)

    def test_worst_condition_sets_level_and_cause(self):
        result = assess(weather(wind=30, rain=0.3, snow=2.5), 10_000)
        self.assertEqual((result.level, result.cause, result.load_adjusted), (S, "snow", False))

    def test_load_adjusted_flag(self):
        self.assertTrue(assess(weather(wind=40), 45_000).load_adjusted)
        self.assertFalse(assess(weather(wind=40), 20_000).load_adjusted)


class SeverityTests(SimpleTestCase):
    def test_heatmap_severity_always_matches_the_level(self):
        for load in (0, 35_000, 45_000):
            for step in range(141):
                c = weather(step / 2, step / 100, step / 30)
                with self.subTest(load=load, conditions=c):
                    self.assertEqual(int(severities(c, load)["risk"]), assess(c, load).level)

    def test_severity_never_falls_as_wind_rises(self):
        for load in (0, 35_000, 45_000):
            values = [severities(weather(wind=w), load)["wind"] for w in range(80)]
            self.assertEqual(values, sorted(values))
