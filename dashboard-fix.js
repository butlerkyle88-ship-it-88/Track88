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
