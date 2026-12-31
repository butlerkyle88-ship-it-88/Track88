import datetime
import json
import os
import re
import requests

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

NICKEL_FILE = "nickel.json"


def load_existing():
    if os.path.exists(NICKEL_FILE):
        with open(NICKEL_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "commodity": "Nickel",
        "price": 14681.5,
        "daily_change_percent": 0.9,
        "currency": "USD",
        "unit": "tonne",
        "status": "available",
        "date": "2026-12-31",
        "source": "Westmetall / LME Nickel Cash-Settlement",
        "group": "metals",
        "refresh_failed": False,
        "stale_days": 0,
        "session_date": "2026-12-31",
    }


def fetch_from_westmetall():
    """Fetch LME Nickel Cash-Settlement price from Westmetall (no API key)."""
    year = datetime.datetime.now(datetime.timezone.utc).year
    url = f"https://www.westmetall.com/en/markdaten.php?action=table&field=LME_Ni_stock&year={year}"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()

    # Match table rows containing: date | stock | Cash-Settlement | 3-month
    rows = re.findall(
        r"<tr[^>]*>\s*<td[^>]*>\s*([^<]+?)\s*</td>\s*<td[^>]*>[^<]+</td>\s*<td[^>]*>\s*([0-9,]+\.[0-9]+)\s*</td>",
        resp.text,
    )
    if not rows:
        raise RuntimeError("No valid LME Nickel rows found on Westmetall.")

    # Rows are newest-first; grab the latest and previous valid closing prices
    latest_price = float(rows[0][1].replace(",", ""))
    prev_price = float(rows[1][1].replace(",", "")) if len(rows) > 1 else None
    daily_change = (
        ((latest_price - prev_price) / prev_price) * 100
        if prev_price and prev_price > 0
        else 0.0
    )
    return latest_price, daily_change, "Westmetall / LME Nickel Cash-Settlement"


def fetch_from_trading_economics(prev_price):
    """Fallback: fetch Nickel reference price from Trading Economics."""
    url = "https://tradingeconomics.com/commodity/nickel"
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()

    match = re.search(r'"price"\s*:\s*([0-9]+(?:\.[0-9]+)?)', resp.text)
    if not match:
        match = re.search(
            r'id="p"[^>]*>\s*([0-9,]+(?:\.[0-9]+)?)', resp.text
        )
    if not match:
        raise RuntimeError("Could not parse Nickel price from Trading Economics.")

    price = float(match.group(1).replace(",", ""))
    daily_change = (
        ((price - prev_price) / prev_price) * 100
        if isinstance(prev_price, (int, float)) and prev_price > 0
        else 0.0
    )
    return price, daily_change, "Trading Economics / LME nickel reference"


def main():
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    existing = load_existing()
    prev_price = existing.get("price")

    data = None
    errors = []

    for fetcher in (
        fetch_from_westmetall,
        lambda: fetch_from_trading_economics(prev_price),
    ):
        try:
            price, daily_change, source = fetcher()
            data = {
                "commodity": "Nickel",
                "price": round(price, 2),
                "daily_change_percent": round(daily_change, 2),
                "currency": "USD",
                "unit": "tonne",
                "status": "available",
                "date": today,
                "source": source,
                "group": "metals",
                "refresh_failed": False,
                "stale_days": 0,
                "session_date": today,
            }
            print(
                f"Updated nickel.json from {source}: "
                f"{data['price']} USD/tonne ({data['daily_change_percent']:+.2f}%)"
            )
            break
        except Exception as exc:
            errors.append(str(exc))

    if data is None:
        print("Nickel update failed across all sources: " + " | ".join(errors))
        data = {**existing, "refresh_failed": True}

    with open(NICKEL_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
