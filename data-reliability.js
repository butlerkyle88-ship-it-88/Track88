/*
 * 88Track88 - data reliability badges and US market-hours correction.
 * Reads what each card already displays. It never fetches or changes prices.
 * To remove: delete this file and the loader at the end of agriculture-dashboard.js.
 */
(() => {
  'use strict';
  if (window.reliability88) return;
  window.reliability88 = true;

  const DAY = 86400000;
  const iso = time => new Date(time).toISOString().slice(0, 10);
  const weekday = time => new Date(time).getUTCDay();

  /* ---------- US stock market calendar ---------- */

  function nthWeekday(year, month, day, n) {
    const first = Date.UTC(year, month, 1);
    return first + ((day - weekday(first) + 7) % 7 + (n - 1) * 7) * DAY;
  }

  function lastWeekday(year, month, day) {
    const last = Date.UTC(year, month + 1, 0);
    return last - ((weekday(last) - day + 7) % 7) * DAY;
  }

  function easter(year) {
    const a = year % 19, b = Math.floor(year / 100), c = year % 100;
    const d = Math.floor(b / 4), e = b % 4;
    const g = Math.floor((8 * b + 13) / 25);
    const h = (19 * a + b - d - g + 15) % 30;
    const i = Math.floor(c / 4), k = c % 4;
    const l = (32 + 2 * e + 2 * i - h - k) % 7;
    const m = Math.floor((a + 11 * h + 22 * l) / 451);
    const n = h + l - 7 * m + 114;
    return Date.UTC(year, Math.floor(n / 31) - 1, n % 31 + 1);
  }

  const calendars = new Map();
  function holidays(year) {
    if (calendars.has(year)) return calendars.get(year);
    const days = new Map();
    const observed = (month, day, name) => {
      const time = Date.UTC(year, month, day);
      const shift = weekday(time) === 6 ? -1 : weekday(time) === 0 ? 1 : 0;
      days.set(iso(time + shift * DAY), name);
    };
    // New Year's Day is not moved to Friday when it falls on a Saturday.
    if (weekday(Date.UTC(year, 0, 1)) !== 6) observed(0, 1, "New Year's Day");
    days.set(iso(nthWeekday(year, 0, 1, 3)), 'Martin Luther King Jr. Day');
    days.set(iso(nthWeekday(year, 1, 1, 3)), "Presidents' Day");
    days.set(iso(easter(year) - 2 * DAY), 'Good Friday');
    days.set(iso(lastWeekday(year, 4, 1)), 'Memorial Day');
    observed(5, 19, 'Juneteenth');
    observed(6, 4, 'Independence Day');
    days.set(iso(nthWeekday(year, 8, 1, 1)), 'Labor Day');
    days.set(iso(nthWeekday(year, 10, 4, 4)), 'Thanksgiving');
    observed(11, 25, 'Christmas');
    calendars.set(year, days);
    return days;
  }

  const holidayName = date => holidays(Number(date.slice(0, 4))).get(date) || '';
  function isTradingDay(date) {
    const day = weekday(Date.parse(date + 'T00:00:00Z'));
    return day !== 0 && day !== 6 && !holidayName(date);
  }

  // Scheduled 1:00 p.m. Eastern closes.
  function closesEarly(date) {
    const year = Number(date.slice(0, 4));
    return date === iso(nthWeekday(year, 10, 4, 4) + DAY) ||
      date.endsWith('-07-03') || date.endsWith('-12-24');
  }

  const easternFormat = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', hourCycle: 'h23'
  });
  function eastern(now = new Date()) {
    const p = {};
    for (const { type, value } of easternFormat.formatToParts(now)) p[type] = value;
    return { date: `${p.year}-${p.month}-${p.day}`, minutes: Number(p.hour) * 60 + Number(p.minute) };
  }

  function marketStatus(now) {
    const { date, minutes } = eastern(now);
    const holiday = holidayName(date);
    const open = isTradingDay(date) && minutes >= 570 && minutes < (closesEarly(date) ? 780 : 960);
    return { open, text: open ? 'US market open' : 'US market closed' + (holiday ? ' · ' + holiday : '') };
  }

  /* ---------- Badge rules ---------- */

  const badges = {
    delayed: ['Delayed', 'Recent price from the supplied feed. Not a real-time quote.'],
    last: ['Last available', 'Older price, or the latest refresh failed.'],
    unavailable: ['Unavailable', 'No valid price is currently supplied.'],
    unverified: ['Unverified', 'The source or price date is missing or invalid.']
  };

  // Trading days that have fully passed since the quote date.
  function missedSessions(quoteDate, today) {
    let missed = 0;
    const end = Date.parse(today + 'T00:00:00Z');
    for (let t = Date.parse(quoteDate + 'T00:00:00Z') + DAY; t < end && missed < 2; t += DAY) {
      if (isTradingDay(iso(t))) missed++;
    }
    return missed;
  }

  function classify({ price, date, source, failed, monthly }, today = eastern().date) {
    if (!price) return 'unavailable';
    const time = /^\d{4}-\d{2}-\d{2}$/.test(date) ? Date.parse(date + 'T00:00:00Z') : NaN;
    const now = Date.parse(today + 'T00:00:00Z');
    // Feeds dated in UTC can be one day ahead of New York.
    if (!source || Number.isNaN(time) || time > now + DAY) return 'unverified';
    if (failed) return 'last';
    if (monthly) return (now - time) / DAY > 62 ? 'last' : 'delayed';
    return missedSessions(date, today) > 0 ? 'last' : 'delayed';
  }

  function readCard(card, agriculture) {
    const text = selector => card.querySelector(selector)?.textContent.trim() || '';
    const price = text('.price');
    if (!price || price === '—' || /^Loading/.test(text('.error-box'))) return null;
    return {
      price: /\d/.test(price) && !/unavailable/i.test(price),
      date: text('.card-date').replace(/^Session:\s*/, ''),
      source: agriculture || [...card.querySelectorAll('p')].some(p => /^Source:\s*\S/.test(p.textContent.trim())),
      failed: /refresh failed/i.test([...card.querySelectorAll('.warning-box')].map(x => x.textContent).join(' ')),
      monthly: /monthly/i.test(text('.change'))
    };
  }

  function updateCards() {
    for (const card of document.querySelectorAll('.commodity-card')) {
      const record = readCard(card, Boolean(card.closest('#agriculture')));
      let badge = card.querySelector('.reliability88');
      if (!record) { badge?.remove(); continue; }
      const state = classify(record);
      if (badge?.dataset.state === state) continue;
      if (!badge) {
        badge = document.createElement('span');
        badge.className = 'reliability88';
        card.querySelector('.card-header')?.after(badge);
      }
      badge.dataset.state = state;
      badge.textContent = badges[state][0];
      badge.title = badges[state][1];
    }
  }

  function updateMarket() {
    const target = document.getElementById('market-status');
    if (!target) return;
    const status = marketStatus();
    if (target.textContent !== status.text) target.textContent = status.text;
    if (target.classList.contains('open') !== status.open) target.classList.toggle('open', status.open);
  }

  /* ---------- Start ---------- */

  const style = document.createElement('style');
  style.textContent = `
    .hero88 .status-panel{max-width:100%}
    .reliability88{display:inline-flex;align-items:center;align-self:flex-start;gap:.35rem;padding:.1rem .5rem;border:1px solid currentColor;border-radius:999px;font-size:.68rem;font-weight:650;line-height:1.5;color:#a7b5c8}
    .reliability88::before{content:"";width:.4rem;height:.4rem;border-radius:50%;background:currentColor}
    .reliability88[data-state=delayed]{color:#8fbaff}
    .reliability88[data-state=last]{color:#fbbf24}
    .reliability88[data-state=unavailable]{color:#ff9192}
  `;
  document.head.append(style);

  const watch = (element, callback, options) => {
    if (element) new MutationObserver(callback).observe(element, options);
  };
  watch(document.getElementById('commodity-grid'), updateCards, { childList: true });
  watch(document.getElementById('agriculture'), updateCards, { childList: true, subtree: true });
  // The homepage clock rewrites this label every minute; correct it each time.
  watch(document.getElementById('market-status'), updateMarket,
    { childList: true, attributes: true, attributeFilter: ['class'] });

  updateCards();
  updateMarket();
  setInterval(() => { updateCards(); updateMarket(); }, 60000);
})();
