// Track88 Worker — serves the static site and refreshes market data on demand.

const YAHOO = (symbol) =>
  "https://query1.finance.yahoo.com/v8/finance/chart/" +
  encodeURIComponent(symbol) +
  "?range=10d&interval=1d";

const FRANKFURTER =
  "https://api.frankfurter.dev/v1/latest?base=USD&symbols=CAD,EUR,GBP,AUD,JPY";

const GOLD_API = "https://api.gold-api.com/price/";

/* ------------------------------------------------------------------ */
/* Upstream helpers                                                     */
/* ------------------------------------------------------------------ */

async function getJSON(url) {
  const res = await fetch(url, {
    headers: { "User-Agent": "Mozilla/5.0" },
    cf: { cacheTtl: 0, cacheEverything: false },
  });
  if (!res.ok) throw new Error(url + " -> HTTP " + res.status);
  return res.json();
}

function dayFromTimestamp(ts) {
  return new Date(ts * 1000).toISOString().slice(0, 10);
}

function yahooDays(chart) {
  const result =
    chart && chart.chart && chart.chart.result && chart.chart.result[0];
  if (!result) return { days: [], meta: {} };
  const closes =
    (result.indicators &&
      result.indicators.quote &&
      result.indicators.quote[0] &&
      result.indicators.quote[0].close) ||
    [];
  const timestamps = result.timestamp || [];
  const days = [];
  for (let i = 0; i < timestamps.length; i++) {
    const close = closes[i];
    if (typeof close === "number" && Number.isFinite(close) && close > 0) {
      days.push({ date: dayFromTimestamp(timestamps[i]), close });
    }
  }
  days.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  return { days, meta: result.meta || {} };
}

function change(days) {
  if (days.length < 2) return null;
  const prev = days[days.length - 2].close;
  const cur = days[days.length - 1].close;
  if (!(prev > 0)) return null;
  return Number((((cur - prev) / prev) * 100).toFixed(4));
}

async function quoteFromYahoo(symbol) {
  const { days, meta } = yahooDays(await getJSON(YAHOO(symbol)));
  if (!days.length) throw new Error("No Yahoo prices for " + symbol);
  const last = days[days.length - 1];
  return {
    price: last.close,
    date: last.date,
    daily_change_percent: change(days),
    currency: meta.currency || (/\.(TO|V)$/.test(symbol) ? "CAD" : "USD"),
  };
}

/* ------------------------------------------------------------------ */
/* Live price endpoints                                                 */
/* ------------------------------------------------------------------ */

// /api/quote?symbol=TECK-B.TO — raw Yahoo chart proxy (existing behaviour)
async function handleQuote(url) {
  const symbol = (url.searchParams.get("symbol") || "").trim();
  if (!symbol) {
    return new Response(JSON.stringify({ error: "Missing symbol" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }
  try {
    const body = await getJSON(YAHOO(symbol));
    return jsonResponse(body, 200, 60);
  } catch (error) {
    return new Response(JSON.stringify({ error: String(error.message) }), {
      status: 502,
      headers: { "Content-Type": "application/json" },
    });
  }
}

// /api/live?u=gold — one-shot fresh quote for a commodity
The market map is mirrored from the GitHub Actions update-prices.yml sources.
const LIVE_MAP = {
  gold: { spot: "XAU", futures: "GC=F" },
  silver: { spot: "XAG", futures: "SI=F" },
  copper: { futures: "HG=F" },
  oil: { futures: "CL=F" },
  gas: { futures: "NG=F" },
  nickel: { futures: "NI=F" },
  platinum: { futures: "PL=F" },
  palladium: { futures: "PA=F" },
  aluminium: { futures: "ALI=F" },
  zinc: { futures: "ZN=F" },
  cobalt: { futures: "37C.F" },
  uranium: { spot: "URA", futures: "URA" },
};

async function handleLive(url) {
  const key = (url.searchParams.get("u") || "").toLowerCase();
  const spec = LIVE_MAP[key];
  if (!spec) {
    return new Response(JSON.stringify({ error: "Unknown commodity" }), {
      status: 400,
      headers: { "Content-Type": "application/json" },
    });
  }
  try {
    let quote = null;
    if (spec.spot) {
      try {
        const spot = await getJSON(GOLD_API + spec.spot);
        const price = Number(spot.price);
        if (Number.isFinite(price) && price > 0 && spot.updatedAt) {
          quote = {
            price,
            date: String(spot.updatedAt).slice(0, 10),
            source: "Gold-API spot",
            daily_change_percent: null,
            currency: "USD",
          };
        }
      } catch (e) {
        /* fall through to futures */
      }
    }
    if (!quote && spec.futures) {
      const q = await quoteFromYahoo(spec.futures);
      quote = {
        price: q.price,
        date: q.date,
        source: "Yahoo Finance futures",
        daily_change_percent: q.daily_change_percent,
        currency: q.currency,
      };
    }
    if (!quote) throw new Error("No price source available");
    return jsonResponse(quote, 200, 60);
  } catch (error) {
    return new Response(JSON.stringify({ error: String(error.message) }), {
      status: 502,
      headers: { "Content-Type": "application/json" },
    });
  }
}

// /api/fx — latest ECB reference rates
async function handleFx() {
  try {
    const fx = await getJSON(FRANKFURTER);
    return jsonResponse({ base: "USD", date: fx.date, rates: fx.rates }, 200, 60);
  } catch (error) {
    return new Response(JSON.stringify({ error: String(error.message) }), {
      status: 502,
      headers: { "Content-Type": "application/json" },
    });
  }
}

function jsonResponse(body, status, ttlSeconds) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json",
      "Access-Control-Allow-Origin": "*",
      "Cache-Control": "public, max-age=" + ttlSeconds,
    },
  });
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.pathname === "/api/quote") return handleQuote(url);
    if (url.pathname === "/api/live") return handleLive(url);
    if (url.pathname === "/api/fx") return handleFx();

    // Everything else serves the static Track88 files.
    return env.ASSETS.fetch(request);
  },
};
