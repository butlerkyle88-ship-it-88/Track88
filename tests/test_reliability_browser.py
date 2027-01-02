"""Browser test for the reliability badges and the US market label.

Serves the site locally and opens it in Chromium. Most tests use fixed sample
prices and a fixed clock. Nothing here changes the repository or the live site.

Run: python -m unittest -v tests.test_reliability_browser
"""
import copy
import functools
import json
import re
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "test-screenshots"
SIZES = {
    "desktop": {"width": 1280, "height": 900},
    "mobile": {"width": 390, "height": 844},
}
VIEWS = {"Metals": 8, "Energy": 3, "Agriculture": 3}

# Monday, January 4, 2027, 10:00 a.m. Eastern. The previous US trading day is
# Thursday, December 31, because January 1 is a holiday.
NOW = "2027-01-04T15:00:00Z"
LABELS = {
    "delayed": "Delayed",
    "last": "Last available",
    "unavailable": "Unavailable",
    "unverified": "Unverified",
}


def quote(price, **changes):
    data = {
        "price": price,
        "currency": "USD",
        "date": "2026-12-31",
        "source": "Test source",
        "daily_change_percent": 1.25,
    }
    data.update(changes)
    return data


def grain(symbol, price, **changes):
    data = {
        "price": price,
        "currency": "USD",
        "unit": "bushel",
        "symbol": symbol,
        "session_date": "2026-12-31",
        "daily_change": 0.05,
        "daily_change_percent": 1.0,
    }
    data.update(changes)
    return data


# None means the file returns an HTTP 500 error.
SAMPLE = {
    "gold.json": quote(4000),
    "prices.json": quote(80, date="2026-12-30"),
    "natural-gas.json": quote(3, refresh_failed=True),
    "copper.json": quote(None, status="unavailable"),
    "nickel.json": quote(14000, source=""),
    "platinum.json": quote(1500, date=None),
    "palladium.json": quote(950, date="2027-02-01"),
    "aluminium.json": quote(2600),
    "zinc.json": None,
    "cobalt.json": quote(49000, date="2026-11-30", change_period="monthly"),
    "uranium.json": quote(30),
    "agriculture.json": {
        "corn": grain("ZC=F", 4.5),
        "wheat": grain("ZW=F", 5.5, refresh_failed=True),
        "soybeans": grain("ZS=F", None),
    },
    "exchange-rates.json": {
        "base": "USD",
        "date": "2026-12-31",
        "rates": {"CAD": 1.4, "EUR": 0.9, "GBP": 0.8, "AUD": 1.5, "JPY": 150},
    },
    "crude-stocks.json": [
        {"symbol": "TEST", "name": "Test Oil", "price": 50, "currency": "USD"}
    ],
}
EXPECTED = {
    "Gold": "delayed",
    "Crude Oil": "last",
    "Natural Gas": "last",
    "Copper": "unavailable",
    "Nickel": "unverified",
    "Platinum": "unverified",
    "Palladium": "unverified",
    "Aluminium": "delayed",
    "Zinc": "unavailable",
    "Cobalt": "delayed",
    "Uranium": "delayed",
    "Corn": "delayed",
    "Wheat": "last",
    "Soybeans": "unavailable",
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


class ReliabilityBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        SHOTS.mkdir(exist_ok=True)
        cls.server = ThreadingHTTPServer(
            ("127.0.0.1", 0), functools.partial(QuietHandler, directory=str(ROOT))
        )
        cls.addClassCleanup(cls.server.server_close)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/index.html"
        cls.playwright = sync_playwright().start()
        cls.addClassCleanup(cls.playwright.stop)
        cls.browser = cls.playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def new_page(self, size="desktop", sample=None):
        context = self.browser.new_context(viewport=SIZES[size])
        self.addCleanup(context.close)
        page = context.new_page()
        self.errors = []
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        if sample is not None:
            def respond(route):
                path = urlparse(route.request.url).path
                name = path.rsplit("/", 1)[-1]
                if path.startswith("/api/"):
                    route.fulfill(status=404, body="")
                elif name in sample and sample[name] is None:
                    route.fulfill(status=500, body="")
                elif name in sample:
                    route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(sample[name]),
                    )
                else:
                    route.continue_()

            page.route("**/*", respond)
        return page

    def open_sample(self, size="desktop"):
        sample = copy.deepcopy(SAMPLE)
        page = self.new_page(size, sample)
        page.clock.set_fixed_time(NOW)
        page.goto(self.url)
        self.wait_loaded(page)
        return page, sample

    def wait_loaded(self, page):
        expect(page.locator("#connection-status")).to_have_text(
            re.compile(r"files updated|Update completed"), timeout=20000
        )

    def card(self, page, name):
        return page.locator(
            ".commodity-card", has=page.locator("h3", has_text=name)
        )

    def check_badges(self, page, expected):
        for name, state in expected.items():
            with self.subTest(card=name):
                badge = self.card(page, name).locator(".reliability88")
                expect(badge).to_have_count(1)
                expect(badge).to_have_attribute("data-state", state)
                expect(badge).to_have_text(LABELS[state])
                self.assertTrue(badge.get_attribute("title"))

    def open_view(self, page, view):
        page.locator("#market-nav").get_by_role(
            "link", name=view, exact=True
        ).click()
        expect(page.locator(".commodity-card:visible")).to_have_count(VIEWS[view])

    def check_layout(self, page):
        problems = page.evaluate(
            """() => {
              const found = [];
              const root = document.documentElement;
              if (root.scrollWidth > root.clientWidth + 1)
                found.push(`page is ${root.scrollWidth - root.clientWidth}px too wide`);
              for (const card of document.querySelectorAll('.commodity-card')) {
                if (!card.getClientRects().length) continue;
                const name = card.querySelector('h3').textContent;
                const badge = card.querySelector('.reliability88');
                if (!badge) { found.push(`${name}: no badge`); continue; }
                const c = card.getBoundingClientRect();
                const b = badge.getBoundingClientRect();
                const p = card.querySelector('.price').getBoundingClientRect();
                if (!b.width || !b.height) found.push(`${name}: badge not visible`);
                if (b.left < c.left - 1 || b.right > c.right + 1 ||
                    b.top < c.top - 1 || b.bottom > c.bottom + 1)
                  found.push(`${name}: badge is outside the card`);
                if (b.left < p.right - 1 && b.right > p.left + 1 &&
                    b.top < p.bottom - 1 && b.bottom > p.top + 1)
                  found.push(`${name}: badge overlaps the price`);
              }
              return found;
            }"""
        )
        self.assertEqual(problems, [])

    def test_badge_rules(self):
        page, _ = self.open_sample()
        self.check_badges(page, EXPECTED)
        self.assertEqual(self.errors, [])

    def test_currency_switching(self):
        page, _ = self.open_sample()
        self.check_badges(page, EXPECTED)
        page.locator("#currency-select").select_option("CAD")
        expect(self.card(page, "Gold").locator(".price")).to_have_text(
            re.compile(r"CAD\s*5,600\.00")
        )
        expect(self.card(page, "Corn").locator(".price")).to_have_text("CAD 6.3000")
        self.check_badges(page, EXPECTED)
        page.locator("#currency-select").select_option("USD")
        expect(self.card(page, "Corn").locator(".price")).to_have_text("USD 4.5000")
        self.check_badges(page, EXPECTED)
        self.assertEqual(self.errors, [])

    def test_refresh_button(self):
        page, sample = self.open_sample()
        self.check_badges(page, EXPECTED)

        # Gold and every grain now fail to refresh; zinc comes back.
        sample["gold.json"]["refresh_failed"] = True
        sample["zinc.json"] = quote(3600)
        sample["agriculture.json"] = None
        page.locator("#refresh-button").click()
        self.wait_loaded(page)
        self.check_badges(
            page, {**EXPECTED, "Gold": "last", "Zinc": "delayed", "Corn": "last"}
        )

        # A good refresh clears the warnings again.
        sample.update(copy.deepcopy(SAMPLE))
        page.locator("#refresh-button").click()
        self.wait_loaded(page)
        self.check_badges(page, EXPECTED)
        self.assertEqual(self.errors, [])

    def test_market_hours(self):
        closed, opened = "US market closed", "US market open"
        cases = [
            ("2027-01-04T14:29:00Z", closed, "9:29 a.m."),
            ("2027-01-04T14:30:00Z", opened, "9:30 a.m."),
            ("2027-01-04T20:59:00Z", opened, "3:59 p.m."),
            ("2027-01-04T21:00:00Z", closed, "4:00 p.m."),
            ("2027-07-06T13:30:00Z", opened, "9:30 a.m. in summer"),
            ("2027-01-02T16:00:00Z", closed, "Saturday"),
            ("2027-01-01T16:00:00Z", closed + " · New Year's Day", "holiday"),
            ("2027-07-05T16:00:00Z", closed + " · Independence Day", "observed holiday"),
            ("2027-11-26T17:59:00Z", opened, "before early close"),
            ("2027-11-26T18:00:00Z", closed, "after early close"),
        ]
        for time, text, label in cases:
            with self.subTest(case=label):
                page = self.new_page(sample=copy.deepcopy(SAMPLE))
                page.clock.set_fixed_time(time)
                page.goto(self.url)
                self.wait_loaded(page)
                status = page.locator("#market-status")
                expect(status).to_have_text(text)
                is_open = status.evaluate("el => el.classList.contains('open')")
                self.assertEqual(is_open, text == opened)
                self.assertEqual(self.errors, [])

    def test_market_label_changes_while_page_is_open(self):
        page = self.new_page(sample=copy.deepcopy(SAMPLE))
        page.clock.install(time="2027-01-04T14:29:00Z")
        page.goto(self.url)
        expect(page.locator("#market-status")).to_have_text("US market closed")
        page.clock.fast_forward("02:00")
        expect(page.locator("#market-status")).to_have_text("US market open")
        self.assertEqual(self.errors, [])

    def test_layout_on_desktop_and_mobile(self):
        for size in SIZES:
            page, _ = self.open_sample(size)
            self.check_badges(page, EXPECTED)
            for view in VIEWS:
                with self.subTest(size=size, view=view):
                    self.open_view(page, view)
                    page.screenshot(
                        path=str(SHOTS / f"sample-{size}-{view.lower()}.png"),
                        full_page=True,
                    )
                    self.check_layout(page)
            self.assertEqual(self.errors, [])

    def test_mobile_layout_on_market_holiday(self):
        page = self.new_page("mobile", copy.deepcopy(SAMPLE))
        page.clock.set_fixed_time("2027-01-18T16:00:00Z")
        page.goto(self.url)
        self.wait_loaded(page)
        expect(page.locator("#market-status")).to_have_text(
            "US market closed · Martin Luther King Jr. Day"
        )
        self.check_layout(page)
        self.assertEqual(self.errors, [])

    def test_real_saved_data(self):
        """Uses the repository's own price files and today's date."""
        for size in SIZES:
            page = self.new_page(size)
            page.goto(self.url)
            self.wait_loaded(page)
            expect(page.locator(".commodity-card")).to_have_count(len(EXPECTED))
            expect(page.locator(".reliability88")).to_have_count(len(EXPECTED))
            for view in VIEWS:
                with self.subTest(size=size, view=view):
                    self.open_view(page, view)
                    page.screenshot(
                        path=str(SHOTS / f"real-{size}-{view.lower()}.png"),
                        full_page=True,
                    )
                    self.check_layout(page)
            self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
