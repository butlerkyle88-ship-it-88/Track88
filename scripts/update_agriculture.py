"""Run with Python 3.9+ to refresh agriculture.json independently of other feeds."""

import json
import math
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

OUTPUT = Path(__file__).resolve().parents[1] / 'agriculture.json'
GRAINS = {'corn': ('Corn', 'ZC=F'), 'wheat': ('Wheat', 'ZW=F'),
          'soybeans': ('Soybeans', 'ZS=F')}
# Yahoo stamps these daily bars at midnight New York time.
NEW_YORK = ZoneInfo('America/New_York')


def fetch(symbol, today):
    url = ('https://query1.finance.yahoo.com/v8/finance/chart/' + quote(symbol, safe='')
           + '?range=1mo&interval=1d')
    request = Request(url, headers={'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'})
    with urlopen(request, timeout=20) as response:
        chart = json.load(response)['chart']
    if chart.get('error') or not chart.get('result'):
        raise ValueError('No chart data')
    result = chart['result'][0]
    meta = result['meta']
    if meta['symbol'] != symbol or meta['instrumentType'] != 'FUTURE':
        raise ValueError('Unexpected instrument')
    # These CBOT contracts are quoted in US cents per bushel. Reject ambiguous units.
    if meta['currency'] not in ('USX', 'USc', 'US¢'):
        raise ValueError(f"Unexpected quote unit: {meta['currency']}")
    stamps = result['timestamp']
    closes = result['indicators']['quote'][0]['close']
    if len(stamps) != len(closes):
        raise ValueError('Mismatched daily bars')
    bars = {}
    for stamp, value in zip(stamps, closes):
        if value is None:
            continue
        if type(value) not in (float, int) or not math.isfinite(value) or value <= 0:
            raise ValueError('Invalid price')
        day = datetime.fromtimestamp(stamp, NEW_YORK).date()
        if day > today:
            raise ValueError('Future date')
        bars[day] = value / 100
    if len(bars) < 2:
        raise ValueError('Need two daily bars')
    prior, latest = sorted(bars)[-2:]
    price, previous = bars[latest], bars[prior]
    return {'price': round(price, 6), 'previous_close': round(previous, 6),
            'daily_change': round(price - previous, 6),
            'daily_change_percent': round((price / previous - 1) * 100, 2),
            'date': latest.isoformat(), 'session_date': latest.isoformat(),
            'refresh_failed': False}


def main():
    today = datetime.now(NEW_YORK).date()
    cached = json.loads(OUTPUT.read_text(encoding='utf-8')) if OUTPUT.exists() else {}
    if not isinstance(cached, dict) or not set(cached).issubset(GRAINS):
        raise ValueError('Unexpected agriculture.json structure; leaving it untouched')
    data = {}
    successes = 0
    for key, (name, symbol) in GRAINS.items():
        row = {'commodity': name, 'symbol': symbol, 'group': 'agriculture',
               'currency': 'USD', 'unit': 'bushel', 'source': 'Yahoo Finance / CBOT futures',
               'price': None, 'daily_change': None, 'daily_change_percent': None,
               'session_date': None, 'date': None, **cached.get(key, {})}
        try:
            fresh = fetch(symbol, today)
            if fresh['session_date'] < (row['session_date'] or ''):
                raise ValueError('Quote predates cached session')
            row.update(fresh)
            row['fetched_at'] = datetime.now(timezone.utc).isoformat()
            successes += 1
            print(f"{name}: {row['price']} USD/bushel ({row['session_date']})")
        except Exception as exc:
            row['refresh_failed'] = True
            print(f'::warning::{name} refresh failed: {exc}')
        if row['session_date'] and row['price'] is not None:
            age = (today - datetime.fromisoformat(row['session_date']).date()).days
            row['stale_days'] = age
            row['status'] = 'stale' if row['refresh_failed'] or age > 4 else 'available'
        else:
            row.update(status='unavailable', stale_days=None)
        data[key] = row
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=OUTPUT.parent,
                                     delete=False) as handle:
        temp = Path(handle.name)
        try:
            json.dump(data, handle, indent=2, allow_nan=False)
            handle.write('\n')
        except Exception:
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, OUTPUT)
    finally:
        temp.unlink(missing_ok=True)
    if not successes:
        raise SystemExit('All agriculture quotes failed; no prices replaced')


if __name__ == '__main__':
    main()
