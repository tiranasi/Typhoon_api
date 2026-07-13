import unittest

from nmc_client import normalize_forecast, parse_nmc_time


class NmcTimeTests(unittest.TestCase):
    def test_nmc_utc_time_is_converted_to_china_time(self) -> None:
        self.assertEqual(parse_nmc_time("202607131600"), "2026-07-14T00:00:00+08:00")

    def test_forecast_keeps_china_timezone_after_hour_offset(self) -> None:
        point = normalize_forecast([6, "202607131600", 124.3, 29.5, 990, 18, "BABJ", "TS"])

        self.assertEqual(point["base_time"], "2026-07-14T00:00:00+08:00")
        self.assertEqual(point["valid_time"], "2026-07-14T06:00:00+08:00")
        self.assertEqual(point["valid_time_label"], "2026-07-14 06:00")


if __name__ == "__main__":
    unittest.main()
