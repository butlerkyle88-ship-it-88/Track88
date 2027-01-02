import datetime
import json
import os
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

try:
    from scripts import update_nickel
except ModuleNotFoundError as error:
    if error.name != "requests":
        raise
    requests_stub = types.ModuleType("requests")
    requests_stub.get = Mock()
    sys.modules["requests"] = requests_stub
    from scripts import update_nickel


TODAY = datetime.date(2027, 1, 4)

HEADER = (
    "<tr><th>date</th><th>LME Nickel stock</th>"
    "<th>LME Nickel Cash-Settlement</th><th>LME Nickel 3-month</th></tr>"
)

SAVED = {
    "commodity": "Nickel",
    "price": 14681.5,
    "daily_change_percent": 0.9,
    "currency": "USD",
    "unit": "tonne",
    "status": "available",
    "date": "2026-12-31",
    "source": "Manually entered reference price",
    "group": "metals",
    "refresh_failed": True,
    "stale_days": 1,
    "session_date": "2026-12-31",
}


def row(date, cash):
    return (
        f"<tr><td>{date}</td><td>250,000</td>"
        f"<td>{cash}</td><td>15,000.00</td></tr>"
    )


def page(text):
    return Mock(status_code=200, text=text)


def missing_page():
    response = Mock(status_code=404, text="not found")
    response.raise_for_status.side_effect = RuntimeError("404 not found")
    return response


def fake_get(pages):
    """Serve pages by a piece of their URL; anything else is a 404."""

    def get(url, **kwargs):
        for url_part, text in pages.items():
            if url_part in url:
                return page(text)
        return missing_page()

    return get


class NickelTestCase(unittest.TestCase):
    def setUp(self):
        today = patch.object(update_nickel, "utc_today", return_value=TODAY)
        today.start()
        self.addCleanup(today.stop)

    def serve(self, pages):
        get = patch.object(
            update_nickel.requests, "get", side_effect=fake_get(pages)
        )
        get.start()
        self.addCleanup(get.stop)


class FetchTests(NickelTestCase):
    def test_westmetall_without_previous_settlement_has_no_daily_change(self):
        self.serve({"year=2027": HEADER + row("01.01.2027", "14,700.00")})

        price, daily_change, _, quote_date = update_nickel.fetch_from_westmetall()

        self.assertEqual(price, 14700.0)
        self.assertIsNone(daily_change)
        self.assertEqual(quote_date, datetime.date(2027, 1, 1))

    def test_trading_economics_price_has_no_inferred_daily_change(self):
        self.serve({"tradingeconomics.com": '{"price": 14700.00}'})

        price, daily_change, _, quote_date = (
            update_nickel.fetch_from_trading_economics()
        )

        self.assertEqual(price, 14700.0)
        self.assertIsNone(daily_change)
        self.assertEqual(quote_date, TODAY)

    def test_missing_new_year_page_uses_last_year(self):
        self.serve({
            "year=2026": (
                HEADER
                + row("31. December 2026", "14,700.00")
                + row("30. December 2026", "14,000.00")
            )
        })

        price, daily_change, _, quote_date = update_nickel.fetch_from_westmetall()

        self.assertEqual(price, 14700.0)
        self.assertAlmostEqual(daily_change, 5.0)
        self.assertEqual(quote_date, datetime.date(2026, 12, 31))

    def test_first_price_of_year_is_compared_with_last_year(self):
        self.serve({
            "year=2027": HEADER + row("04. January 2027", "14,700.00"),
            "year=2026": HEADER + row("31. December 2026", "14,000.00"),
        })

        price, daily_change, _, quote_date = update_nickel.fetch_from_westmetall()

        self.assertEqual(price, 14700.0)
        self.assertAlmostEqual(daily_change, 5.0)
        self.assertEqual(quote_date, TODAY)

    def test_header_decides_which_column_is_the_cash_price(self):
        rows = update_nickel.parse_westmetall_rows(
            "<tr><th>date</th><th>Cash-Settlement</th><th>stock</th></tr>"
            "<tr><td>31. December 2026</td><td>14,700.00</td>"
            "<td>250,000</td></tr>"
        )

        self.assertEqual(rows, {datetime.date(2026, 12, 31): 14700.0})

    def test_no_westmetall_prices_raises(self):
        self.serve({})

        with self.assertRaises(RuntimeError):
            update_nickel.fetch_from_westmetall()


class CheckQuoteTests(unittest.TestCase):
    def test_normal_move_is_accepted(self):
        update_nickel.check_quote(15000.0, TODAY, SAVED)

    def test_price_outside_range_is_rejected(self):
        for price in (158.85, 4999.99, 60000.01):
            with self.subTest(price=price), self.assertRaises(ValueError):
                update_nickel.check_quote(price, TODAY, SAVED)

    def test_move_over_25_percent_is_rejected(self):
        for price in (10000.0, 19000.0):
            with self.subTest(price=price), self.assertRaises(ValueError):
                update_nickel.check_quote(price, TODAY, SAVED)

    def test_older_quote_is_rejected(self):
        with self.assertRaises(ValueError):
            update_nickel.check_quote(
                14740.0, datetime.date(2026, 12, 23), SAVED
            )

    def test_bad_saved_price_does_not_block_a_good_one(self):
        update_nickel.check_quote(14700.0, TODAY, {**SAVED, "price": 158.85})


class MainTests(NickelTestCase):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "nickel.json")
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(SAVED, f)
        nickel_file = patch.object(update_nickel, "NICKEL_FILE", self.path)
        nickel_file.start()
        self.addCleanup(nickel_file.stop)

    def run_main(self, pages):
        self.serve(pages)
        update_nickel.main()
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_bad_backup_price_keeps_the_saved_one(self):
        data = self.run_main({"tradingeconomics.com": '{"price": 158.85}'})

        self.assertEqual(data, {**SAVED, "refresh_failed": True})

    def test_good_price_is_saved_under_its_own_date(self):
        data = self.run_main({
            "year=2026": (
                HEADER
                + row("31. December 2026", "14,700.00")
                + row("30. December 2026", "14,000.00")
            )
        })

        self.assertEqual(data["price"], 14700.0)
        self.assertEqual(data["daily_change_percent"], 5.0)
        self.assertEqual(data["date"], "2026-12-31")
        self.assertEqual(data["session_date"], "2026-12-31")
        self.assertEqual(data["stale_days"], 4)
        self.assertFalse(data["refresh_failed"])


if __name__ == "__main__":
    unittest.main()
