"""Browser test for the Heatmap tab. It never changes the repository or live site.

Run: python -m unittest -v tests.test_heatmap_browser
"""

import copy
import re
import unittest

from playwright.sync_api import expect

from tests import test_reliability_browser as base


Helpers = base.ReliabilityBrowserTest


def sample_prices():
    data = copy.deepcopy(base.SAMPLE)
    moves = {
        "gold": 2.5, "prices": -1.5, "natural-gas": 0.4, "nickel": -3.2,
        "platinum": 0, "palladium": 1.1, "aluminium": -0.2, "uranium": 4.0,
    }
    for name, move in moves.items():
        data[name + ".json"]["daily_change_percent"] = move
    data["agriculture.json"]["wheat"].update(
        daily_change=-0.1, daily_change_percent=-2.0
    )
    return data


MOVES = [
    ("Uranium", "+4.00%"), ("Gold", "+2.50%"), ("Palladium", "+1.10%"),
    ("Corn", "+1.00%"), ("Natural Gas", "+0.40%"), ("Platinum", "0.00%"),
    ("Aluminium", "-0.20%"), ("Crude Oil", "-1.50%"), ("Wheat", "-2.00%"),
    ("Nickel", "-3.20%"),
]
MISSING = {"Copper", "Zinc", "Cobalt", "Soybeans"}


class HeatmapBrowserTest(unittest.TestCase):
    setUpClass = classmethod(Helpers.setUpClass.__func__)
    new_page = Helpers.new_page
    wait_loaded = Helpers.wait_loaded
    card = Helpers.card

    def open_heatmap(self, size="desktop", real=False):
        sample = None if real else sample_prices()
        page = self.new_page(size, sample)
        if not real:
            page.clock.set_fixed_time(base.NOW)
        page.goto(self.url)
        self.wait_loaded(page)
        self.nav(page, "Heatmap").click()
        expect(page.locator("#heatmap88")).to_be_visible()
        expect(page.locator(".heat88-tile")).to_have_count(14)
        return page, sample

    def nav(self, page, name):
        return page.locator("#market-nav").get_by_role("link", name=name, exact=True)

    def tile(self, page, name):
        return page.locator(".heat88-tile").filter(
            has=page.get_by_text(name, exact=True)
        )

    def movers(self, page, heading):
        box = page.locator(".heat88-box").filter(
            has=page.get_by_role("heading", name=heading)
        )
        return box.locator(".heat88-row span")

    def test_tiles_and_movers(self):
        page, _ = self.open_heatmap()
        expect(page.locator(".heat88-tile b")).to_have_text(
            [move for _, move in MOVES] + ["No daily data"] * 4
        )
        names = page.locator(".heat88-tile > span").all_text_contents()
        self.assertEqual(names[:10], [name for name, _ in MOVES])
        self.assertEqual(set(names[10:]), MISSING)
        expect(self.tile(page, "Cobalt")).to_contain_text("Monthly figure only")
        expect(self.movers(page, "Top gainers")).to_have_text(
            ["Uranium", "Gold", "Palladium"]
        )
        expect(self.movers(page, "Top losers")).to_have_text(
            ["Nickel", "Wheat", "Crude Oil"]
        )
        self.assertEqual(self.errors, [])

    def test_colours(self):
        page, _ = self.open_heatmap()
        expect(self.tile(page, "Gold").locator("b")).to_have_text("+2.50%")
        for name, move in MOVES + [(name, "") for name in sorted(MISSING)]:
            with self.subTest(tile=name):
                tile = self.tile(page, name)
                if move.startswith(("+", "-")):
                    colour = tile.evaluate("el => getComputedStyle(el).backgroundColor")
                    start = "rgba(34, 150, 100" if move[0] == "+" else "rgba(200, 60, 70"
                    self.assertTrue(colour.startswith(start), colour)
                else:
                    self.assertEqual(tile.evaluate("el => el.style.background"), "")

    def test_currency_and_refresh(self):
        page, sample = self.open_heatmap()
        page.locator("#currency-select").select_option("CAD")
        gold = self.tile(page, "Gold")
        expect(gold).to_contain_text(re.compile(r"CAD\s*5,600\.00"))
        expect(gold.locator("b")).to_have_text("+2.50%")
        sample["gold.json"]["daily_change_percent"] = -5
        page.locator("#refresh-button").click()
        self.wait_loaded(page)
        expect(gold.locator("b")).to_have_text("-5.00%")
        expect(self.movers(page, "Top losers")).to_have_text(
            ["Gold", "Nickel", "Wheat"]
        )
        expect(page.locator("#heatmap88")).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_change_date(self):
        page, sample = self.open_heatmap()
        gold = self.tile(page, "Gold")
        change_lines = page.locator(".heat88-tile small").filter(has_text="Change on")
        expect(change_lines).to_have_count(0)

        # The price is newer than its daily change, so the tile shows both dates.
        sample["gold.json"].update(date="2027-01-01", change_date="2026-12-31")
        page.locator("#refresh-button").click()
        self.wait_loaded(page)
        expect(gold.get_by_text("2027-01-01", exact=True)).to_be_visible()
        expect(gold.get_by_text("Change on 2026-12-31", exact=True)).to_be_visible()
        expect(change_lines).to_have_count(1)

        # Once the dates match, the extra line goes away.
        sample["gold.json"]["change_date"] = "2027-01-01"
        page.locator("#refresh-button").click()
        self.wait_loaded(page)
        expect(change_lines).to_have_count(0)
        expect(gold.get_by_text("2027-01-01", exact=True)).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_navigation(self):
        page, _ = self.open_heatmap()
        for name, view in (("Gold", "Metals"), ("Crude Oil", "Energy"),
                           ("Corn", "Agriculture")):
            with self.subTest(tile=name):
                expect(page.locator(".commodity-card:visible")).to_have_count(0)
                expect(page.locator("#market-nav a[aria-current]")).to_have_text(
                    ["Heatmap"]
                )
                self.tile(page, name).click()
                expect(page.locator("#heatmap88")).to_be_hidden()
                expect(self.card(page, name)).to_be_visible()
                expect(self.nav(page, view)).to_have_attribute("aria-current", "page")
                page.go_back()
                expect(page.locator("#heatmap88")).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_layout_with_sample_and_real_prices(self):
        for size in base.SIZES:
            for real in (False, True):
                kind = "real" if real else "sample"
                with self.subTest(size=size, prices=kind):
                    page, _ = self.open_heatmap(size, real)
                    page.screenshot(
                        path=str(base.SHOTS / f"heatmap-{kind}-{size}.png"),
                        full_page=True,
                    )
                    problems = page.evaluate(
                        """() => {
                          const found = [], root = document.documentElement;
                          if (root.scrollWidth > root.clientWidth + 1)
                            found.push('page is too wide');
                          for (const el of document.querySelectorAll('.heat88-tile, .heat88-box')) {
                            const r = el.getBoundingClientRect();
                            if (!r.width || r.left < -1 || r.right > root.clientWidth + 1)
                              found.push('off screen: ' + el.textContent);
                            if (el.scrollWidth > el.clientWidth + 1)
                              found.push('text does not fit: ' + el.textContent);
                          }
                          return found;
                        }"""
                    )
                    self.assertEqual(problems, [])
                    self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
