export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Live Yahoo Finance quote proxy endpoint: /api/quote?symbol=TECK-B.TO
    if (url.pathname === "/api/quote") {
      const symbol = (url.searchParams.get("symbol") || "").trim();
      if (!symbol) {
        return new Response(JSON.stringify({ error: "Missing symbol" }), {
          status: 400,
          headers: {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
          },
        });
      }

      const yahooUrl =
        "https://query1.finance.yahoo.com/v8/finance/chart/" +
        encodeURIComponent(symbol) +
        "?range=10d&interval=1d";

      const upstream = await fetch(yahooUrl, {
        headers: { "User-Agent": "Mozilla/5.0" },
      });
      const body = await upstream.text();

      return new Response(body, {
        status: upstream.status,
        headers: {
          "Content-Type": "application/json",
          "Access-Control-Allow-Origin": "*",
          "Cache-Control": "public, max-age=60",
        },
      });
    }

    // Everything else serves your static Track88 files (index.html, sw.js, *.json, etc.)
    return env.ASSETS.fetch(request);
  },
};
