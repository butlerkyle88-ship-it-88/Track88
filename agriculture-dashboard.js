document.head.append(Object.assign(document.createElement('script'), { src: 'market-heatmap.js' }));
document.head.append(Object.assign(document.createElement('script'), { src: 'metals-calculator.js' }));
(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const core = byId('commodity-grid')?.closest('section');
  const selector = byId('currency-select');
  if (!core || !selector || byId('agriculture')) return;
  function node(tag, cls, text) {
    const el = document.createElement(tag);
    el.className = cls;
    if (text != null) el.textContent = text;
    return el;
  }
  const grains = [
    ['corn','Corn','ZC=F','#facc15','Feed demand, ethanol production and US yields',['ADM','DE','CF','NTR']],
    ['wheat','Wheat','ZW=F','#fbbf24','Export flows, rainfall and milling demand',['BG','ADM','NTR','DE']],
    ['soybeans','Soybeans','ZS=F','#86efac','Crushing margins, exports and South American harvests',['BG','ADM','MOS','DE']]
  ];
  const companies = {ADM:'Archer-Daniels-Midland · Grain processing',BG:'Bunge · Grain trading and oilseeds',DE:'Deere & Company · Farm equipment',CF:'CF Industries · Nitrogen fertilizer',NTR:'Nutrien · Crop inputs',MOS:'The Mosaic Company · Phosphate and potash'};
  const section = node('section','panel');
  section.id = 'agriculture';
  section.setAttribute('aria-labelledby','agriculture-heading');
  const title = node('h2','','Agriculture');
  title.id = 'agriculture-heading';
  const status = node('p','muted small','Loading grain prices…');
  status.setAttribute('role','status');
  const grid = node('div','commodity-grid');
  section.append(node('p','eyebrow','Grain futures'),title,status,grid);
  const performance = node('div','performance-list');
  performance.style.marginTop = '1rem';
  const cards = grains.map(([key,name,symbol,color,drivers,tickers]) => {
    const card = node('article','commodity-card');
    card.style.setProperty('--card-accent',color);
    const header = node('div','card-header');
    header.append(node('h3','',name),node('span','card-unit',symbol+' · per bushel'));
    const quote = node('div','price','—');
    const move = node('div','change');
    const note = node('div','');
    const date = node('div','card-date');
    const list = node('details','');
    list.style.marginTop = 'auto';
    const summary = node('summary','button','Related stocks');
    summary.setAttribute('aria-label',name+' related stocks');
    list.append(summary,node('p','muted small','Related businesses, not direct price trackers.'));
    for (const ticker of tickers) {
      const item = node('div','watchlist-row');
      item.append(node('strong','stock-name',ticker),node('p','',companies[ticker]));
      list.append(item);
    }
    card.append(header,quote,move,note,node('strong','driver-heading88','Market drivers'),node('div','muted small driver-text88',drivers),date,list);
    grid.append(card);
    return {key,name,symbol,quote,move,note,date};
  });
  core.after(section);
  (byId('performance') || grid).after(performance);
  let data = {}, rates = {}, failed = false, busy = false;
  const positive = x => Number.isFinite(x) && x > 0;
  const tone = x => x > 0 ? 'positive' : x < 0 ? 'negative' : 'neutral';
  const pct = x => (x > 0 ? '+' : '') + x.toFixed(2) + '%';
  function render() {
    const selected = selector.value;
    const currency = positive(rates[selected]) ? selected : 'USD';
    const factor = currency === 'USD' ? 1 : rates[currency];
    const money = x => currency+' '+(x*factor).toFixed(4);
    const rows = [];
    for (const c of cards) {
      const d = data[c.key];
      c.note.className = ''; c.note.textContent = c.move.textContent = c.date.textContent = '';
      if (!positive(d?.price) || d.currency !== 'USD' || d.unit !== 'bushel' || d.symbol !== c.symbol || d.status === 'unavailable') {
        c.quote.textContent = 'Unavailable'; continue;
      }
      c.quote.textContent = money(d.price);
      const change = d.daily_change_percent;
      c.move.className = 'change '+tone(change);
      const amount = Number.isFinite(d.daily_change) ? (d.daily_change > 0 ? '+' : d.daily_change < 0 ? '−' : '')+money(Math.abs(d.daily_change))+' · ' : '';
      c.move.textContent = amount+(Number.isFinite(change) ? pct(change)+' daily' : 'Daily % unavailable');
      const session = d.session_date || d.date;
      c.date.textContent = 'Session: '+(session || 'unknown');
      const age = Math.floor(Date.now()/86400000)-Date.parse(session+'T00:00:00Z')/86400000;
      if (failed || d.refresh_failed || age > 1 || d.stale_days > 1) {
        c.note.className = 'warning-box';
        c.note.textContent = failed || d.refresh_failed ? 'Refresh failed. Last available quote.' : 'Delayed quote. Check the session date.';
      }
      if (Number.isFinite(change)) rows.push({name:c.name,change});
    }
    status.textContent = (failed ? 'Grain refresh failed. ' : '')+'Yahoo Finance / CBOT futures · Latest available sessions.'+(currency !== selected ? ' Exchange rate unavailable; showing USD.' : '');
    performance.replaceChildren(node('h3','','Agriculture · Daily moves'));
    if (!rows.length) performance.append(node('span','muted small','No grain changes available.'));
    const max = Math.max(.01,...rows.map(r=>Math.abs(r.change)));
    for (const {name,change} of rows.sort((a,b)=>b.change-a.change)) {
      const row = node('div','performance-row');
      const track = node('span','performance-track');
      const fill = node('span','performance-fill '+tone(change));
      fill.style.width = Math.abs(change)/max*100+'%';
      track.append(fill);
      row.append(node('span','',name),track,node('span','performance-value '+tone(change),pct(change)));
      performance.append(row);
    }
  }
  async function read(path) {
    const response = await fetch(path+'?v='+Date.now(),{cache:'no-store',signal:AbortSignal.timeout(15000)});
    if (!response.ok) throw new Error(path);
    return response.json();
  }
  async function refresh() {
    if (busy) return;
    busy = true;
    try {
      const [quotes,fx] = await Promise.allSettled([read('agriculture.json'),read('exchange-rates.json')]);
      failed = !cards.some(c=>positive(quotes.value?.[c.key]?.price));
      if (!failed) data = quotes.value;
      rates = fx.value?.base === 'USD' ? fx.value.rates || {} : {};
      render();
    } finally { busy = false; }
  }
  selector.addEventListener('change',render);
  byId('refresh-button')?.addEventListener('click',refresh);
  setInterval(refresh,3600000);
  refresh();
})();

// Data reliability badges and market-hours correction (Priority #1).
(() => {
  const script = document.createElement('script');
  script.src = 'data-reliability.js';
  document.head.append(script);
})();
