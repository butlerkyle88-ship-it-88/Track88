import datetime as dt
import json
import math
import os
import urllib.request
from pathlib import Path

PATH = Path("uranium.json")
URL = "https://api.metalcharts.org/v1/prices?symbols=UXA"


def fetch():
    request = urllib.request.Request(URL, headers={
        "Authorization": "Bearer " + os.environ["METALCHARTS_API_KEY"],
        "User-Agent": "Track88/1.0",
    })
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["data"]["UXA"]


def build(quote, old, now):
    if (quote["symbol"], quote["currency"], quote["unit"]) != ("UXA", "USD", "lb"):
        raise ValueError("Unexpected symbol, currency or unit")
    price = float(quote["price"])
    change = float(quote["changePercent24h"])
    if not math.isfinite(price) or price <= 0 or not math.isfinite(change):
        raise ValueError("Invalid price or daily change")
    updated = dt.datetime.fromisoformat(quote["timestamp"].replace("Z", "+00:00"))
    age = now - updated
    if age < dt.timedelta(minutes=-10) or age > dt.timedelta(days=4):
        raise ValueError("Price date is too old or in the future")
    if old.get("source") == "MetalCharts":
        gap = (updated.date() - dt.date.fromisoformat(old["date"])).days
        if gap < 0:
            raise ValueError("Price is older than the saved one")
        if gap < 7 and abs(price / old["price"] - 1) > 0.25:
            raise ValueError("Price moved more than 25%; check the feed")
    return {
        "name": "Uranium spot price",
        "price": round(price, 2),
        "currency": "USD",
        "unit": "pound",
        "daily_change_percent": round(change, 2),
        "date": updated.date().isoformat(),
        "source": "MetalCharts",
    }


def main():
    old = json.loads(PATH.read_text(encoding="utf-8")) if PATH.exists() else {}
    record = build(fetch(), old, dt.datetime.now(dt.timezone.utc))
    PATH.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Uranium: US${record['price']} per pound, {record['date']}")


if __name__ == "__main__":
    main()
