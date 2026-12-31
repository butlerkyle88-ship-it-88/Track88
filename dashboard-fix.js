/* Emergency recovery for the current dashboard. Loaded before index.html's main script. */
(() => {
  "use strict";

  const showRecoveryError = (message) => {
    const show = () => {
      const status = document.getElementById("connection-status");
      if (status) status.textContent = message;
    };
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", show, { once: true });
    } else {
      show();
    }
  };

  window.addEventListener("error", (event) => {
    showRecoveryError(`Dashboard error: ${event.message || "JavaScript failed to initialize"}`);
  });
})();

// Hide standalone quotes panels, not the commodity cards or their watchlists.
(() => {
  const hidePanels = () => {
    const heading = document.getElementById('oil-stocks-heading');
    const panel = heading?.closest('section');
    if (panel && panel.querySelector('#oil-stocks') && !panel.closest('dialog') && !panel.querySelector('button, dialog')) {
      panel.style.setProperty('display', 'none', 'important');
    }

    for (const title of document.querySelectorAll('section h2')) {
      if (title.textContent.trim() !== 'Gold Mining Stocks') continue;
      const gold = title.closest('section');
      if (!/Related\s+equities/i.test(gold.textContent) || gold.closest('dialog, [role="dialog"]') ||
          gold.querySelector('button, dialog, [role="dialog"], h2:not(:first-of-type)') ||
          gold.querySelectorAll('h2').length !== 1 || /watchlist/i.test(gold.textContent)) continue;
      gold.style.setProperty('display', 'none', 'important');
    }
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', hidePanels, { once: true });
  } else {
    hidePanels();
  }
})();
