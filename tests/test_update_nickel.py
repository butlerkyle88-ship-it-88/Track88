import unittest
import sys
import types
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


class UpdateNickelTests(unittest.TestCase):
    @patch.object(update_nickel.requests, "get")
    def test_westmetall_without_previous_settlement_has_no_daily_change(self, get):
        get.return_value = Mock(
            status_code=200,
            text=(
                "<tr><td>01.01.2027</td><td>stocks</td>"
                "<td>14,700.00</td></tr>"
            ),
        )

        price, daily_change, _ = update_nickel.fetch_from_westmetall()

        self.assertEqual(price, 14700.0)
        self.assertIsNone(daily_change)

    @patch.object(update_nickel.requests, "get")
    def test_trading_economics_price_has_no_inferred_daily_change(self, get):
        get.return_value = Mock(
            status_code=200,
            text='{"price": 14700.00}',
        )

        price, daily_change, _ = update_nickel.fetch_from_trading_economics()

        self.assertEqual(price, 14700.0)
        self.assertIsNone(daily_change)


if __name__ == "__main__":
    unittest.main()
