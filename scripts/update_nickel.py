import datetime
import html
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

# Nickel in USD/tonne. Anything outside this range is a misread page.
MIN_PRICE = 5000
MAX_PRICE = 60000

# Largest accepted move from the last good price. A bigger move keeps the old
# price, marked refresh_failed, until someone checks it and edits nickel.json.
MAX_MOVE = 0.25


def utc_today():
    return datetime.datetime.now(datetime.timezone.utc).date()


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
        "source": "Manually entered reference price",
        "group": "metals",
        "refresh_failed": True,
        "stale_days": 0,
        "session_date": "2026-12-31",
    }


def parse_quote_date(text):
    """Parse '23. December 2026' or '23.12.2026'; return None for anything else."""
    for date_format in ("%d. %B %Y", "%d.%m.%Y"):
        try:
            return datetime.datetime.strptime(text, date_format).date()
        except ValueError:
            continue
    return None


def parse_westmetall_rows(page):
    """Return {date: cash settlement price} from a Westmetall nickel table."""
    prices = {}
    cash_column = 2  # date | stock | Cash-Settlement | 3-month
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.DOTALL | re.IGNORECASE):
        cells = [
            " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())
            for cell in re.findall(
                r"<t[dh]\b[^>]*>(.*?)</t[dh]>", row, re.DOTALL | re.IGNORECASE
            )
        ]
        if not cells:
            continue

        quote_date = parse_quote_date(cells[0])
        if quote_date is None:
            # Header rows say which column holds the cash settlement price.
            for index, cell in enumerate(cells):
                if "cash" in cell.lower():
                    cash_column = index
                    break
            continue

        try:
            prices[quote_date] = float(cells[cash_column].replace(",", ""))
        except (IndexError, ValueError):
            continue
    return prices


def fetch_from_westmetall():
    """Fetch LME Nickel Cash-Settlement price from Westmetall (no API key)."""
    today = utc_today()
    prices = {}
    errors = []

    # Early in January the new year's page is missing or has too few rows,
    # so last year's page supplies the latest and previous prices.
    for year in (today.year, today.year - 1):
        url = (
            "https://www.westmetall.com/en/markdaten.php"
            f"?action=table&field=LME_Ni_stock&year={year}"
        )
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.raise_for_status()
            for quote_date, price in parse_westmetall_rows(resp.text).items():
                if quote_date <= today:
                    prices[quote_date] = price
        except Exception as exc:
            errors.append(f"{year}: {exc}")
        if len(prices) >= 2:
            break

    if not prices:
        raise RuntimeError(
            "No valid LME Nickel rows found on Westmetall. " + " | ".join(errors)
        )

    dates = sorted(prices, reverse=True)
    latest_price = prices[dates[0]]
    prev_price = prices[dates[1]] if len(dates) > 1 else None
    daily_change = (
        ((latest_price - prev_price) / prev_price) * 100
        if prev_price and prev_price > 0
        else None
    )
    return (
        latest_price,
        daily_change,
        "Westmetall / LME Nickel Cash-Settlement",
        dates[0],
    )


def fetch_from_trading_economics():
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
    return price, None, "Trading Economics / LME nickel reference", utc_today()


def check_quote(price, quote_date, existing):
    """Raise ValueError if a fetched quote should not replace the saved one."""
    if not MIN_PRICE <= price <= MAX_PRICE:
        raise ValueError(f"{price} USD/tonne is not a plausible nickel price")

    try:
        last_price = float(existing["price"])
    except (KeyError, TypeError, ValueError):
        return
    if not MIN_PRICE <= last_price <= MAX_PRICE:
        return  # The saved price is itself bad, so don't compare against it.

    move = abs(price - last_price) / last_price
    if move > MAX_MOVE:
        raise ValueError(
            f"{price} is {move:.0%} away from the last good price {last_price}"
        )

    try:
        last_date = datetime.date.fromisoformat(str(existing["date"])[:10])
    except (KeyError, ValueError):
        return
    if quote_date < last_date:
        raise ValueError(f"quote from {quote_date} is older than {last_date}")


def main():
    today = utc_today()
    existing = load_existing()
    data = None
    errors = []

    for fetcher in (
        fetch_from_westmetall,
        fetch_from_trading_economics,
    ):
        try:
            price, daily_change, source, quote_date = fetcher()
            check_quote(price, quote_date, existing)
            data = {
                "commodity": "Nickel",
                "price": round(price, 2),
                "daily_change_percent": (
                    round(daily_change, 2) if daily_change is not None else None
                ),
                "currency": "USD",
                "unit": "tonne",
                "status": "available",
                "date": quote_date.isoformat(),
                "source": source,
                "group": "metals",
                "refresh_failed": False,
                "stale_days": (today - quote_date).days,
                "session_date": quote_date.isoformat(),
            }
            change_label = (
                f"{daily_change:+.2f}%"
                if daily_change is not None
                else "daily change unavailable"
            )
            print(
                f"Updated nickel.json from {source}: "
                f"{data['price']} USD/tonne on {quote_date} ({change_label})"
            )
            break
        except Exception as exc:
            errors.append(f"{fetcher.__name__}: {exc}")

    if errors:
        print("Nickel sources skipped: " + " | ".join(errors))
    if data is None:
        print("No usable nickel price; keeping the last saved one.")
        data = {**existing, "refresh_failed": True}

    with open(NICKEL_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
