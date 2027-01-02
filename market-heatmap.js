(() => {
  'use strict';
  const HASH = '#view-heatmap';
  function start() {
    const nav = document.getElementById('market-nav');
    const core = document.getElementById('commodity-grid');
    const main = document.querySelector('main');
    if (!nav || !core || !main || document.getElementById('heatmap88')) return;
    const ag = document.getElementById('agriculture');

    const make = (tag, cls, text) => {
      const el = document.createElement(tag);
      if (cls) el.className = cls;
      if (text != null) el.textContent = text;
      return el;
    };

    const style = make('style');
    style.textContent = `
body.heat88-on #core88,body.heat88-on #agriculture,body.heat88-on .dashboard-grid{display:none!important}
#heatmap88{margin-bottom:32px}
.heat88-movers{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:15px;margin:15px 0}
.heat88-box{padding:16px;border:1px solid #283444;border-radius:16px;background:#161f2b}
.heat88-box h3{margin:0 0 8px;font-size:15px}
.heat88-row{display:flex;justify-content:space-between;gap:10px;padding:6px 0}
.heat88-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(155px,1fr));gap:10px}
.heat88-tile{display:grid;gap:4px;min-height:125px;padding:14px;text-align:left;color:#fff;border:1px solid #344151;border-radius:12px;background:#26303c;cursor:pointer;font:inherit;overflow-wrap:anywhere}
.heat88-tile:hover{border-color:#f2c476}
.heat88-tile b{font-size:20px}
.heat88-tile small{font-size:12px;color:#e6ebf2}
@media(max-width:560px){.heat88-movers{grid-template-columns:1fr}.heat88-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}`;
    document.head.append(style);

    const section = make('section');
    section.id = 'heatmap88';
    section.hidden = true;
    section.setAttribute('aria-labelledby', 'heatmap88-title');
    const title = make('h2', '', 'Market heatmap');
    title.id = 'heatmap88-title';
    const movers = make('div', 'heat88-movers');
    const grid = make('div', 'heat88-grid');
    const credit = make('p', 'muted small', 'Uranium data: ');
    const creditLink = make('a', '', 'MetalCharts');
    creditLink.href = 'https://metalcharts.org';
    creditLink.target = '_blank';
    creditLink.rel = 'noopener';
    credit.append(creditLink);
    section.append(
      title,
      make('p', 'muted small', 'Latest available daily moves. Green is up, red is down, grey is unchanged or unavailable. Dates can differ. Select a tile to open its card.'),
      movers,
      grid,
      credit
    );
    main.querySelector('.tools')?.after(section);
    if (!section.isConnected) main.append(section);

    const link = make('a', '', 'Heatmap');
    link.href = HASH;
    nav.prepend(link);

    const signed = n => (n > 0 ? '+' : '') + n.toFixed(2) + '%';

    function readCards() {
      return [...document.querySelectorAll('#commodity-grid .commodity-card, #agriculture .commodity-card')].map(card => {
        const name = (card.querySelector('h3')?.textContent || '').split(' ·')[0].trim();
        const text = card.querySelector('.change')?.textContent || '';
        const match = text.match(/([+-]?\d+(?:\.\d+)?)%\s*(daily|monthly)/i);
        const daily = match && match[2].toLowerCase() === 'daily';
        const view = ag?.contains(card) ? 'agriculture'
          : /oil|gas|uranium/i.test(name) ? 'energy' : 'metals';
        return {
          card, name, view,
          change: daily ? Number(match[1]) : null,
          monthly: Boolean(match && !daily),
          price: card.querySelector('.price')?.textContent || '',
          date: card.querySelector('.card-date')?.textContent || '',
          warning: Boolean(card.querySelector('.warning-box'))
        };
      });
    }

    function openCard(name, view) {
      nav.querySelector('a[href="#view-' + view + '"]')?.click();
      readCards().find(item => item.name === name)?.card.scrollIntoView({block: 'center'});
    }

    function moverBox(heading, items, empty) {
      const box = make('div', 'heat88-box');
      box.append(make('h3', '', heading));
      if (!items.length) box.append(make('p', 'muted small', empty));
      for (const item of items) {
        const row = make('div', 'heat88-row');
        row.append(
          make('span', '', item.name),
          make('strong', item.change > 0 ? 'positive' : 'negative', signed(item.change))
        );
        box.append(row);
      }
      return box;
    }

    // Some prices are newer than their daily change. Read both dates from the saved files.
    const savedFiles = {Gold: 'gold.json', Platinum: 'platinum.json', Palladium: 'palladium.json'};
    const saved = {};
    async function loadChangeDates() {
      await Promise.all(Object.entries(savedFiles).map(async ([name, file]) => {
        try {
          const response = await fetch(file + '?v=' + Date.now(), {cache: 'no-store'});
          saved[name] = response.ok ? await response.json() : null;
        } catch {
          saved[name] = null;
        }
      }));
      render();
    }

    function changeDate(item) {
      const data = saved[item.name];
      if (!data || item.change === null || data.date !== item.date) return '';
      if (typeof data.daily_change_percent !== 'number') return '';
      if (Number(data.daily_change_percent.toFixed(2)) !== item.change) return '';
      if (!/^\d{4}-\d{2}-\d{2}$/.test(data.change_date || '')) return '';
      return data.change_date === item.date ? '' : data.change_date;
    }

    function render() {
      const items = readCards();
      const known = items.filter(i => i.change !== null).sort((a, b) => b.change - a.change);
      const missing = items.filter(i => i.change === null);
      movers.replaceChildren(
        moverBox('Top gainers', known.filter(i => i.change > 0).slice(0, 3), 'No gainers available.'),
        moverBox('Top losers', known.filter(i => i.change < 0).reverse().slice(0, 3), 'No losers available.')
      );
      grid.replaceChildren(...[...known, ...missing].map(item => {
        const tile = make('button', 'heat88-tile');
        tile.type = 'button';
        if (item.change) {
          const alpha = 0.2 + Math.min(Math.abs(item.change) / 3, 1) * 0.55;
          tile.style.background = item.change > 0
            ? 'rgba(34,150,100,' + alpha + ')'
            : 'rgba(200,60,70,' + alpha + ')';
        }
        tile.append(
          make('span', '', item.name),
          make('b', '', item.change === null ? 'No daily data' : signed(item.change)),
          make('small', '', item.price),
          make('small', '', item.monthly ? 'Monthly figure only' : item.date)
        );
        const changedOn = changeDate(item);
        if (changedOn) tile.append(make('small', '', 'Change on ' + changedOn));
        if (item.warning) tile.append(make('small', '', 'Older or unrefreshed price'));
        tile.addEventListener('click', () => openCard(item.name, item.view));
        return tile;
      }));
    }

    function sync() {
      const on = location.hash === HASH;
      document.body.classList.toggle('heat88-on', on);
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

    let timer;
    const observer = new MutationObserver(() => {
      clearTimeout(timer);
      timer = setTimeout(render, 60);
    });
    observer.observe(core, {childList: true, subtree: true});
    if (ag) observer.observe(ag, {childList: true, subtree: true});
    document.getElementById('refresh-button')?.addEventListener('click', loadChangeDates);
    render();
    sync();
    loadChangeDates();
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start);
  else start();
})();
