import unittest

from nmc_client import normalize_forecast, normalize_point, wind_force_level


class WindForceTests(unittest.TestCase):
    def test_standard_boundaries(self) -> None:
        cases = [
            (0.2, 0),
            (0.3, 1),
            (1.5, 1),
            (1.6, 2),
            (17.1, 7),
            (17.2, 8),
            (20.7, 8),
            (20.8, 9),
            (56.0, 16),
            (56.1, 17),
            (70, 17),
        ]

        for speed, expected in cases:
            with self.subTest(speed=speed):
                self.assertEqual(wind_force_level(speed), expected)

    def test_invalid_speed_has_no_level(self) -> None:
        for speed in (None, "", -1, float("nan"), float("inf")):
            with self.subTest(speed=speed):
                self.assertIsNone(wind_force_level(speed))

    def test_point_and_forecast_include_wind_force(self) -> None:
        point = normalize_point([1, "202607131600", 0, "TS", 124.3, 29.5, 990, 18])
        forecast = normalize_forecast([6, "202607131600", 124.3, 29.5, 990, 18, "BABJ", "TS"])

        for item in (point, forecast):
            self.assertEqual(item["wind_force_level"], 8)
            self.assertEqual(item["wind_force_label"], "8级")


if __name__ == "__main__":
    unittest.main()
