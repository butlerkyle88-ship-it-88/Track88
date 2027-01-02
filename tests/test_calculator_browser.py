"""Browser test for the Calculator tab. It never changes the repository or live site.

Run: python -m unittest -v tests.test_calculator_browser
"""

import copy
import unittest

from playwright.sync_api import expect

from tests import test_reliability_browser as base

Helpers = base.ReliabilityBrowserTest
SIZES = {
    "desktop": {"width": 1280, "height": 900},
    "tablet": {"width": 768, "height": 1024},
    "mobile": {"width": 390, "height": 844},
}


def sample_prices():
    data = copy.deepcopy(base.SAMPLE)
    data["gold.json"] = base.quote(4000, unit="troy oz")
    data["silver.json"] = base.quote(50, unit="troy oz")
    return data


class CalculatorBrowserTest(unittest.TestCase):
    setUpClass = classmethod(Helpers.setUpClass.__func__)
    new_page = Helpers.new_page
    wait_loaded = Helpers.wait_loaded

    def open_calculator(self, size="desktop", sample=None, real=False):
        if not real and sample is None:
            sample = sample_prices()
        page = self.new_page("desktop", sample)
        page.set_viewport_size(SIZES[size])
        if not real:
            page.clock.set_fixed_time(base.NOW)
        page.goto(self.url)
        self.wait_loaded(page)
        self.nav(page, "Calculator").click()
        expect(page.locator("#calc88")).to_be_visible()
        expect(page.locator("#calc88-notes")).not_to_contain_text("Loading prices")
        return page, sample

    def nav(self, page, name):
        return page.locator("#market-nav").get_by_role("link", name=name, exact=True)

    def check(self, page, **expected):
        for name, text in expected.items():
            expect(page.locator("#calc88-" + name)).to_have_text(text)

    def test_calculations(self):
        page, _ = self.open_calculator()
        self.check(
            page,
            spot="USD 4,000.00",
            pure="31.072 g (0.9990 troy oz)",
            melt="USD 3,996.00",
            final="USD 3,996.00",
        )
        cases = [
            ("gold", "1", "kg", ".9999 fine", "USD 128,590.13"),
            ("gold", "10", "g", "18K (75%)", "USD 964.52"),
            ("gold", "20", "dwt", "14K (58.33%)", "USD 2,333.33"),
            ("silver", "100", "ozt", "Sterling .925", "USD 4,625.00"),
        ]
        for metal, weight, unit, purity, melt in cases:
            with self.subTest(metal=metal, unit=unit, purity=purity):
                page.locator("#calc88-metal").select_option(metal)
                page.locator("#calc88-weight").fill(weight)
                page.locator("#calc88-unit").select_option(unit)
                page.locator("#calc88-purity").select_option(label=purity)
                self.check(page, melt=melt, final=melt)
        self.assertEqual(self.errors, [])

    def test_custom_purity_and_premium(self):
        page, _ = self.open_calculator()
        custom = page.locator("#calc88-custom")
        premium = page.locator("#calc88-premium")
        expect(custom).to_be_hidden()
        for percent, total in (
            ("5", "USD 4,195.80"), ("-5", "USD 3,796.20"), ("-100", "USD 0.00")
        ):
            with self.subTest(premium=percent):
                premium.fill(percent)
                self.check(page, melt="USD 3,996.00", final=total)
        premium.fill("0")
        page.locator("#calc88-purity").select_option("custom")
        expect(custom).to_be_visible()
        custom.fill("50")
        page.locator("#calc88-weight").fill("2")
        self.check(page, melt="USD 4,000.00", final="USD 4,000.00")
        self.assertEqual(self.errors, [])

    def test_invalid_entries(self):
        page, _ = self.open_calculator()
        notes = page.locator("#calc88-notes")
        weight = page.locator("#calc88-weight")
        for value in ("", "0", "-1"):
            with self.subTest(weight=value):
                weight.fill(value)
                self.check(page, melt="—", final="—")
                expect(notes).to_contain_text("Enter a weight above 0.")
        weight.fill("1")
        page.locator("#calc88-premium").fill("-101")
        self.check(page, melt="USD 3,996.00", final="—")
        expect(notes).to_contain_text("Enter a premium or discount of -100 or higher.")
        page.locator("#calc88-premium").fill("0")
        page.locator("#calc88-purity").select_option("custom")
        for value in ("", "0", "101"):
            with self.subTest(purity=value):
                page.locator("#calc88-custom").fill(value)
                self.check(page, melt="—", final="—")
                expect(notes).to_contain_text("Enter a purity above 0 and up to 100.")
        self.assertEqual(self.errors, [])

    def test_currency(self):
        page, _ = self.open_calculator()
        site = page.locator("#currency-select")
        currency = page.locator("#calc88-currency")
        site.select_option("CAD")
        expect(currency).to_have_value("CAD")
        self.check(page, spot="CAD 5,600.00", melt="CAD 5,594.40")
        expect(page.locator("#calc88-notes")).to_contain_text("1 USD = 1.4000 CAD")
        currency.select_option("USD")
        self.check(page, melt="USD 3,996.00")
        expect(site).to_have_value("CAD")
        self.assertEqual(self.errors, [])

    def test_missing_data(self):
        sample = sample_prices()
        sample["gold.json"] = None
        del sample["exchange-rates.json"]["rates"]["CAD"]
        page, _ = self.open_calculator(sample=sample)
        notes = page.locator("#calc88-notes")
        self.check(page, spot="Unavailable", melt="Unavailable", final="Unavailable")
        expect(notes).to_contain_text("Gold price unavailable. No estimate is shown.")
        page.locator("#calc88-metal").select_option("silver")
        self.check(page, melt="USD 49.95")
        page.locator("#calc88-currency").select_option("CAD")
        self.check(page, melt="Unavailable", final="Unavailable")
        expect(notes).to_contain_text("CAD exchange rate unavailable.")
        self.assertEqual(self.errors, [])

    def test_price_notes_and_refresh(self):
        page, sample = self.open_calculator()
        notes = page.locator("#calc88-notes")
        expect(notes).to_contain_text("Price date: 2026-12-31 · Source: Test source")
        expect(notes).to_contain_text("Delayed price: 4 days old.")
        sample["gold.json"].update(price=5000, refresh_failed=True)
        page.locator("#refresh-button").click()
        self.check(page, spot="USD 5,000.00", melt="USD 4,995.00")
        expect(notes).to_contain_text("The latest refresh failed.")
        self.assertEqual(self.errors, [])

    def test_navigation(self):
        page, _ = self.open_calculator()
        calculator = page.locator("#calc88")
        current = page.locator("#market-nav a[aria-current]")
        cards = page.locator(".commodity-card:visible")
        before_news = page.locator('#market-nav a[href="news.html"]').evaluate(
            "el => el.previousElementSibling.textContent"
        )
        self.assertEqual(before_news, "Calculator")
        expect(current).to_have_text(["Calculator"])
        expect(cards).to_have_count(0)

        self.nav(page, "Heatmap").click()
        expect(calculator).to_be_hidden()
        expect(page.locator("#heatmap88")).to_be_visible()
        expect(current).to_have_text(["Heatmap"])
        page.go_back()
        expect(calculator).to_be_visible()
        expect(page.locator("#heatmap88")).to_be_hidden()

        for view, count in base.VIEWS.items():
            with self.subTest(view=view):
                self.nav(page, view).click()
                expect(calculator).to_be_hidden()
                expect(cards).to_have_count(count)
                expect(current).to_have_text([view])
                page.go_back()
                expect(calculator).to_be_visible()
                expect(cards).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_direct_link(self):
        page = self.new_page(sample=sample_prices())
        page.clock.set_fixed_time(base.NOW)
        page.goto(self.url + "#view-calculator")
        self.wait_loaded(page)
        expect(page.locator("#calc88")).to_be_visible()
        self.check(page, melt="USD 3,996.00")
        expect(page.locator(".commodity-card:visible")).to_have_count(0)
        self.assertEqual(self.errors, [])

    def test_layout_with_sample_and_real_prices(self):
        for size in SIZES:
            for real in (False, True):
                kind = "real" if real else "sample"
                with self.subTest(size=size, prices=kind):
                    page, _ = self.open_calculator(size, real=real)
                    page.locator("#calc88-purity").select_option("custom")
                    page.locator("#calc88-custom").fill("99.9")
                    page.locator("#calc88-weight").fill("1000")
                    page.locator("#calc88-unit").select_option("kg")
                    page.screenshot(
                        path=str(base.SHOTS / f"calculator-{kind}-{size}.png"),
                        full_page=True,
                    )
                    problems = page.evaluate(
                        """() => {
                          const found = [], root = document.documentElement;
                          if (root.scrollWidth > root.clientWidth + 1)
                            found.push('page is too wide');
                          for (const el of document.querySelectorAll(
                              '#calc88 .panel, #calc88 input, #calc88 select, #calc88 .calc88-row')) {
                            const r = el.getBoundingClientRect();
                            const name = el.id || el.className;
                            if (!r.width || r.left < -1 || r.right > root.clientWidth + 1)
                              found.push('off screen: ' + name);
                            if (el.matches('.panel, .calc88-row') && el.scrollWidth > el.clientWidth + 1)
                              found.push('text does not fit: ' + name);
                          }
                          const [form, result] = [...document.querySelectorAll('#calc88 .panel')]
                            .map(el => el.getBoundingClientRect());
                          const stacked = result.top >= form.bottom - 1;
                          if (stacked !== (innerWidth <= 700))
                            found.push('panels are arranged incorrectly');
                          return found;
                        }"""
                    )
                    self.assertEqual(problems, [])
                    self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
