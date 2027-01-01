"""Run python3 scripts/preview_twelve_metals.py. Generates preview only, never publishes."""
import csv, json, math, html, io
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
TODAY = datetime.now(timezone.utc).date()
ORDER = 'Gold Silver Copper Nickel Platinum Palladium Aluminium Zinc Cobalt Lithium Uranium Tin'.split()
EXTRA = {
    'Silver': ('Solar panels, electronics and investor demand; by-product mine output.', ['PAAS','HL','AG']),
    'Lithium': ('EV battery orders, cathode chemistry and refinery capacity.', ['ALB','SQM','LAC']),
    'Uranium': ('Reactor demand, utility contracts and mine production.', ['CCJ','NXE','UEC']),
    'Tin': ('Electronics solder demand, smelter output and export restrictions.', ['AFM.V','MLX.AX','TINS.JK'])}
SERIES = {
    'Cobalt': ('PCOBALTUSDM','tonne'),
    'Tin': ('PTINUSDM','metric tonne'),
    'Uranium': ('PURANUSDM','pound')
}

def get(url):
    with urlopen(Request(url, headers={'User-Agent':'Mozilla/5.0 Track88/1.0'}),timeout=25) as response:
        return response.read().decode('utf-8-sig')

def positive(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0: raise ValueError('Invalid price')
    return n

def benchmark(name):
    monthly = name in SERIES
    if monthly:
        code, unit = SERIES[name]
        rows = csv.DictReader(io.StringIO(get('https://fred.stlouisfed.org/graph/fredgraph.csv?id='+code)))
        points = {date.fromisoformat(r.get('observation_date') or r['DATE']):positive(r[code]) for r in rows if r[code] not in ('','.')} 
        source = 'IMF via FRED · '+code
    else:
        result = json.loads(get('https://query1.finance.yahoo.com/v8/finance/chart/LTH%3DF?interval=1d&range=3mo'))['chart']['result'][0]
        meta = result['meta']
        if meta['symbol'] != 'LTH=F' or meta['currency'] != 'USD' or meta['instrumentType'] != 'FUTURE': raise ValueError('Unexpected lithium instrument')
        tz = ZoneInfo(meta['exchangeTimezoneName'])
        points = {datetime.fromtimestamp(t,tz).date():positive(p) for t,p in zip(result['timestamp'],result['indicators']['quote'][0]['close'],strict=True) if p is not None}
        source,unit = 'Yahoo Finance · Lithium hydroxide futures LTH=F','kg'
    history = sorted(points.items())[-36:]
    (prev,v),(day,p) = history[-2:]
    if monthly and (day.year-prev.year)*12+day.month-prev.month != 1: raise ValueError('Missing previous month')
    if not monthly and (day-prev).days > 7: raise ValueError('Missing prior session')
    return dict(price=p,date=day.isoformat(),unit=unit,currency='USD',source=source,period='monthly' if monthly else 'session',change=100*(p/v-1),history=[(d.isoformat(),x) for d,x in history])

def card(name):
    if name in SERIES or name == 'Lithium':
        q = benchmark(name)
    else:
        q = json.loads((ROOT/(name.lower()+'.json')).read_text())
        if q['currency'] != 'USD' or q['commodity'].lower() not in [name.lower(), 'aluminum' if name=='Aluminium' else name.lower()]: raise ValueError('Unexpected local quote')
        q.update(period='daily',change=q.get('daily_change_percent'),history=[])
    q['price'] = positive(q['price'])
    day = date.fromisoformat(q['date'][:10])
    age = (TODAY-day).days
    if age < 0 or (name in EXTRA and (q.get('refresh_failed') or age > (100 if q['period']=='monthly' else 10))): raise ValueError('Stale, failed or future quote')
    if name in EXTRA:
        drivers, stocks = EXTRA[name]
    else:
        f = q.get('fundamentals') or {}
        drivers = ' '.join(str(f.get(k,'')) for k in ('supply','demand')).strip()
        path = ROOT/(name.lower()+'-stocks.json')
        data = json.loads(path.read_text()) if path.exists() else []
        rows = data.get('stocks',data.get('watchlist',[])) if isinstance(data,dict) else data
        stocks = [s.get('symbol') or s.get('ticker') if isinstance(s,dict) else s for s in rows]
    return dict(q,commodity=name,drivers=drivers,related=[s for s in stocks if s])

def render(q):
    esc = lambda x: html.escape(str(x))
    day = q['date'][:7 if q['period']=='monthly' else 10]
    n = q['change']
    change = '' if n is None else f"{float(n):+.2f}% {q['period']}"
    source = q.get('change_source')
    if source and change: change += ' · '+source+' '+str(q.get('change_date',''))
    trend = ''
    if q['history']:
        values = [p for d,p in q['history']]
        low, high = min(values),max(values)
        pts = ' '.join(f'{i*300/(len(values)-1):.1f},{30 if high==low else 55-50*(p-low)/(high-low):.1f}' for i,p in enumerate(values))
        trend = f'<svg viewBox="0 0 300 60"><title>{q["history"][0][0]} to {day} · USD</title><polyline points="{pts}" stroke="#f2c476" stroke-width="2" fill="none"/></svg>'
    warning = 'Last valid quote · refresh failed' if q.get('refresh_failed') else ''
    details = ''
    if q['drivers']: details += '<details><summary>Market drivers</summary>'+esc(q['drivers'])+'</details>'
    if q['related']: details += '<details><summary>Related stocks</summary>'+esc(' · '.join(map(str,q['related'])))+'</details>'
    return f'''<article><h2>{esc(q['commodity'])}</h2><b>USD {q['price']:,.2f} / {esc(q['unit'])}</b><p>{esc(change)}</p><div>{trend}</div><small>{esc(day)} · {esc(q['source'])} {warning}</small><footer>{details}</footer></article>'''

PAGE = '''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>88Track88 Metals preview</title><style>body{margin:4% auto;padding:0 16px;max-width:1140px;background:#0b1016;color:#eef4ff;font:15px/1.5 system-ui}main{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));grid-auto-rows:1fr;gap:16px}article{background:#161f2b;border:1px solid #344151;border-radius:16px;padding:18px;display:flex;flex-direction:column;overflow-wrap:anywhere}h2{margin:0 0 12px}b{font-size:19px}small{color:#bac8da}footer{margin-top:auto;padding-top:12px}summary,h1{color:#f2c476}summary{cursor:pointer}svg{width:100%;height:60px}@media(max-width:900px){main{grid-template-columns:repeat(2,minmax(0,1fr))}}@media(max-width:580px){main{grid-template-columns:minmax(0,1fr)}}</style><body><h1>88Track88 · Metals preview</h1><p>Snapshot only. Monthly changes compare consecutive monthly averages.</p><main>'''

if __name__ == '__main__':
    quotes = []
    for name in ORDER:
        try:
            q = card(name)
            print(name,q['date'],q['price'],q['unit'])
            quotes.append(q)
        except Exception as exc:
            print(name,'FAILED:',exc)
    if len(quotes)!=12: raise SystemExit('Incomplete quotes. No preview written.')
    page = PAGE + ''.join(map(render,quotes)) + '</main></body></html>'
    out = ROOT/'preview-metals'
    out.mkdir(exist_ok=True)
    (out/'quotes.json').write_text(json.dumps(quotes,indent=2,allow_nan=False),encoding='utf-8')
    (out/'metals.html').write_text(page,encoding='utf-8')
