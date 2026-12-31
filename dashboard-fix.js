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

// Hide the standalone quotes panel, not the commodity card or its watchlist.
(() => {
  const hideOilPanel = () => {
    const heading = document.getElementById('oil-stocks-heading');
    const panel = heading?.closest('section');
    if (panel && panel.querySelector('#oil-stocks') && !panel.closest('dialog') && !panel.querySelector('button, dialog')) {
      panel.style.setProperty('display', 'none', 'important');
    }
  };
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', hideOilPanel, { once: true });
  } else {
    hideOilPanel();
  }
})();
