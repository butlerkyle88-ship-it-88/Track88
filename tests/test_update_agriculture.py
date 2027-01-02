"""Checks grain dates without using the internet."""

import io
import json
import unittest
from datetime import date, datetime, timezone
from unittest.mock import patch

from scripts import update_agriculture as grains


class GrainDateTest(unittest.TestCase):
    def check(self, times, today, expected):
        chart = {"chart": {"error": None, "result": [{
            "meta": {"symbol": "ZC=F", "instrumentType": "FUTURE",
                     "currency": "USX"},
            "timestamp": [int(t.timestamp()) for t in times],
            "indicators": {"quote": [{"close": [444, 442]}]},
        }]}}
        reply = io.BytesIO(json.dumps(chart).encode())
        with patch.object(grains, "urlopen", return_value=reply):
            row = grains.fetch("ZC=F", today)
        self.assertEqual(row["session_date"], expected)
        self.assertEqual(row["price"], 4.42)
        self.assertEqual(row["daily_change_percent"], -0.45)

    def test_winter(self):
        self.check([datetime(2026, 12, 30, 5, tzinfo=timezone.utc),
                    datetime(2026, 12, 31, 5, tzinfo=timezone.utc)],
                   date(2027, 1, 2), "2026-12-31")

    def test_summer(self):
        self.check([datetime(2026, 6, 30, 4, tzinfo=timezone.utc),
                    datetime(2026, 7, 1, 4, tzinfo=timezone.utc)],
                   date(2026, 7, 2), "2026-07-01")


if __name__ == "__main__":
    unittest.main()
