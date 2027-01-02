(() => {
  'use strict';
  const HASH = '#view-calculator';
  const GRAMS = {ozt: 31.1034768, g: 1, kg: 1000, dwt: 1.55517384};
  const PURITY = {
    gold: [['24K / .999', 0.999], ['.9999 fine', 0.9999], ['22K (91.67%)', 22 / 24], ['18K (75%)', 0.75], ['14K (58.33%)', 14 / 24], ['10K (41.67%)', 10 / 24]],
    silver: [['.999 fine', 0.999], ['.9999 fine', 0.9999], ['Sterling .925', 0.925], ['Coin .900', 0.9], ['.800 silver', 0.8]]
  };

  function start() {
    const nav = document.getElementById('market-nav');
    const main = document.querySelector('main');
    if (!nav || !main || document.getElementById('calc88')) return;

    const make = (tag, cls, text) => {
      const el = document.createElement(tag);
      if (cls) el.className = cls;
      if (text != null) el.textContent = text;
      return el;
    };

    const style = make('style');
    style.textContent = `
body.calc88-on #core88,body.calc88-on #agriculture,body.calc88-on .dashboard-grid{display:none!important}
#calc88{margin-bottom:32px}
.calc88-layout{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin-top:15px}
.calc88-form{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-content:start}
.calc88-form label{display:block;margin-bottom:5px;color:#a6b4c5;font-size:13px}
#calc88 input,#calc88 select{width:100%;min-width:0;min-height:44px;padding:9px 12px;font:16px system-ui,sans-serif;color:#f1f5fa;border:1px solid #344151;border-radius:9px;background:#18222e}
#calc88 input:focus-visible{outline:3px solid #f2c476;outline-offset:2px}
.calc88-row{display:flex;flex-wrap:wrap;justify-content:space-between;gap:4px 12px;padding:10px 0;border-bottom:1px solid #283444}
.calc88-total{font-size:20px}
.calc88-notes{margin-top:12px}
.calc88-notes p{margin:0 0 8px}
@media(max-width:700px){.calc88-layout{grid-template-columns:minmax(0,1fr)}}`;
    document.head.append(style);

    const section = make('section');
    section.id = 'calc88';
    section.hidden = true;
    section.setAttribute('aria-labelledby', 'calc88-title');
    const title = make('h2', '', 'Gold and silver calculator');
    title.id = 'calc88-title';
    const layout = make('div', 'calc88-layout');
    const form = make('div', 'panel calc88-form');
    const output = make('div', 'panel');
    layout.append(form, output);
    section.append(title, make('p', 'muted small', 'Estimated melt value from the latest available price. This is not a dealer quote.'), layout);

    function field(id, text, control) {
      const box = make('div');
      const label = make('label', '', text);
      control.id = 'calc88-' + id;
      label.htmlFor = control.id;
      box.append(label, control);
      form.append(box);
      return control;
    }
    function choices(options) {
      const el = make('select');
      for (const [text, value] of options) el.append(new Option(text, value));
      return el;
    }
    function number(value) {
      const el = make('input');
      el.type = 'number';
      el.step = 'any';
      el.value = value;
      return el;
    }

    const metal = field('metal', 'Metal', choices([['Gold', 'gold'], ['Silver', 'silver']]));
    const currency = field('currency', 'Currency', choices([['USD', 'USD'], ['CAD', 'CAD']]));
    const weight = field('weight', 'Weight', number('1'));
    const unit = field('unit', 'Unit', choices([['Troy ounces', 'ozt'], ['Grams', 'g'], ['Kilograms', 'kg'], ['Pennyweight', 'dwt']]));
    const purity = field('purity', 'Purity', make('select'));
    const custom = field('custom', 'Custom purity (%)', number(''));
    const premium = field('premium', 'Premium or discount (%)', number('0'));
    form.append(make('p', 'muted small', 'Use a minus sign for a discount, such as -5.'));

    const results = make('div');
    results.setAttribute('aria-live', 'polite');
    function row(id, text, cls) {
      const line = make('div', 'calc88-row' + (cls ? ' ' + cls : ''));
      const value = make('strong', '', '—');
      value.id = 'calc88-' + id;
      line.append(make('span', '', text), value);
      results.append(line);
      return value;
    }
    const spotOut = row('spot', 'Price per troy ounce');
    const pureOut = row('pure', 'Pure metal');
    const meltOut = row('melt', 'Melt value');
    const finalOut = row('final', 'With premium or discount', 'calc88-total');
    const notes = make('div', 'calc88-notes');
    notes.id = 'calc88-notes';
    output.append(results, notes);

    main.querySelector('.tools')?.after(section);
    if (!section.isConnected) main.append(section);

    const link = make('a', '', 'Calculator');
    link.href = HASH;
    const news = nav.querySelector('a[href="news.html"]');
    if (news) news.before(link);
    else nav.append(link);

    const data = {gold: null, silver: null, fx: null};
    let loading = true;
    let request = 0;
    const positive = n => typeof n === 'number' && Number.isFinite(n) && n > 0;
    const money = n => new Intl.NumberFormat('en-CA', {style: 'currency', currency: currency.value, currencyDisplay: 'code'}).format(n);

    function fillPurity() {
      purity.replaceChildren(...PURITY[metal.value].map(([text, value]) => new Option(text, value)), new Option('Custom', 'custom'));
    }

    function calculate() {
      custom.parentElement.hidden = purity.value !== 'custom';
      const messages = [];
      const quote = data[metal.value];
      const name = metal.value === 'gold' ? 'Gold' : 'Silver';
      const validQuote = quote && positive(quote.price) && quote.currency === 'USD' && quote.unit === 'troy oz' && quote.status !== 'unavailable';
      const rate = currency.value === 'USD' ? 1 : data.fx?.base === 'USD' ? data.fx.rates?.CAD : null;

      let spot = null;
      if (loading) messages.push(['Loading prices…']);
      else if (!validQuote) messages.push([name + ' price unavailable. No estimate is shown.', true]);
      else {
        if (positive(rate)) spot = quote.price * rate;
        else messages.push(['CAD exchange rate unavailable. Choose USD instead.', true]);
        messages.push(['Price date: ' + (quote.date || 'unknown') + ' · Source: ' + (quote.source || 'unknown')]);
        if (currency.value === 'CAD' && positive(rate)) messages.push(['Exchange rate: 1 USD = ' + rate.toFixed(4) + ' CAD · ' + (data.fx.date || 'date unknown')]);
        const age = Math.floor((Date.now() - Date.parse(quote.date + 'T00:00:00Z')) / 86400000);
        if (quote.refresh_failed) messages.push(['The latest refresh failed. This is the last available price.', true]);
        else if (age > 1) messages.push(['Delayed price: ' + age + ' days old.', true]);
      }

      const amount = weight.value === '' ? NaN : Number(weight.value);
      const fineness = purity.value !== 'custom' ? Number(purity.value) : custom.value === '' ? NaN : Number(custom.value) / 100;
      const percent = premium.value === '' ? 0 : Number(premium.value);
      const validWeight = positive(amount);
      const validPurity = positive(fineness) && fineness <= 1;
      const validPremium = !premium.validity.badInput && Number.isFinite(percent) && percent >= -100;
      if (!validWeight) messages.push(['Enter a weight above 0.', true]);
      if (!validPurity) messages.push(['Enter a purity above 0 and up to 100.', true]);
      if (!validPremium) messages.push(['Enter a premium or discount of -100 or higher.', true]);

      const grams = validWeight && validPurity ? amount * GRAMS[unit.value] * fineness : null;
      const melt = grams !== null && spot !== null ? grams / GRAMS.ozt * spot : null;
      const missing = !loading && spot === null ? 'Unavailable' : '—';
      spotOut.textContent = spot === null ? missing : money(spot);
      pureOut.textContent = grams === null ? '—' : grams.toFixed(3) + ' g (' + (grams / GRAMS.ozt).toFixed(4) + ' troy oz)';
      meltOut.textContent = melt === null ? missing : money(melt);
      finalOut.textContent = melt === null || !validPremium ? missing : money(melt * (1 + percent / 100));
      notes.replaceChildren(...messages.map(([text, warning]) => make('p', warning ? 'warning-box' : 'muted small', text)));
    }

    async function read(file) {
      const response = await fetch(file + '?v=' + Date.now(), {cache: 'no-store', signal: AbortSignal.timeout(15000)});
      if (!response.ok) throw new Error(file);
      return response.json();
    }
    async function load() {
      const id = ++request;
      const [gold, silver, fx] = await Promise.allSettled(['gold.json', 'silver.json', 'exchange-rates.json'].map(read));
      if (id !== request) return;
      data.gold = gold.value ?? null;
      data.silver = silver.value ?? null;
      data.fx = fx.value ?? null;
      loading = false;
      calculate();
    }

    function sync() {
      const on = location.hash === HASH;
      document.body.classList.toggle('calc88-on', on);
      section.hidden = !on;
      if (on) {
        nav.querySelectorAll('a[aria-current]').forEach(a => {
          if (a !== link) a.removeAttribute('aria-current');
        });
        if (link.getAttribute('aria-current') !== 'page') link.setAttribute('aria-current', 'page');
      } else if (link.hasAttribute('aria-current')) {
        link.removeAttribute('aria-current');
      }
    }

    link.addEventListener('click', event => {
      if (event.ctrlKey || event.metaKey || event.altKey || event.shiftKey || event.button !== 0) return;
      event.preventDefault();
      if (location.hash !== HASH) history.pushState(null, '', HASH);
      window.scrollTo(0, 0);
    });
    nav.addEventListener('click', sync);
    window.addEventListener('hashchange', sync);
    window.addEventListener('popstate', sync);
    new MutationObserver(sync).observe(nav, {subtree: true, attributes: true, attributeFilter: ['aria-current']});

    metal.addEventListener('change', () => { fillPurity(); calculate(); });
    form.addEventListener('input', calculate);
    const siteCurrency = document.getElementById('currency-select');
    function followSite() {
      if (['USD', 'CAD'].includes(siteCurrency?.value)) currency.value = siteCurrency.value;
      calculate();
    }
    siteCurrency?.addEventListener('change', followSite);
    document.getElementById('refresh-button')?.addEventListener('click', load);

    fillPurity();
    followSite();
    sync();
    load();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
