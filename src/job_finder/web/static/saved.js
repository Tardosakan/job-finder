// Mark applied: the server sets the date once and sends it back; a second tap
// (another tab, an old page) gets the first date.
(() => {
  const errorLine = document.querySelector(".swipe-error");

  for (const button of document.querySelectorAll("[data-applied]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      errorLine.hidden = true;
      try {
        const response = await fetch(`/decisions/${button.dataset.applied}/applied`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(data.detail || jfText("save_failed", { status: response.status }));
        }
        // Marked earlier (another tab, an old page): the server's page has that date.
        const now = new Date();
        const today = [now.getFullYear(), now.getMonth() + 1, now.getDate()]
          .map((n) => String(n).padStart(2, "0"))
          .join("-");
        if (!data.applied_at.startsWith(today)) {
          location.reload();
          return;
        }
        // The same stage line the server renders, saying "today" (it just happened).
        const line = document.createElement("p");
        line.className = "saved-stage";
        const icon = document.createElement("span");
        icon.className = "jf-icon";
        icon.setAttribute("aria-hidden", "true");
        icon.textContent = "check_circle";
        line.append(icon, jfText("applied_today"));
        button.replaceWith(line);
      } catch (error) {
        button.disabled = false;
        errorLine.textContent = error.message || jfText("offline");
        errorLine.hidden = false;
      }
    });
  }

  // Make CV / Try again: the server queues it; the page reloads to show "Writing…".
  for (const button of document.querySelectorAll("[data-make-cv]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      errorLine.hidden = true;
      try {
        const response = await fetch(`/api/decisions/${button.dataset.makeCv}/cv`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          throw new Error(data.detail || jfText("save_failed", { status: response.status }));
        }
        location.reload();
      } catch (error) {
        button.disabled = false;
        errorLine.textContent = error.message || jfText("offline");
        errorLine.hidden = false;
      }
    });
  }

  // While a CV is being written, ask every 5 s; reload when any row's stage changed.
  const list = document.querySelector("[data-cv-poll]");
  if (list) {
    const timer = setInterval(async () => {
      try {
        const response = await fetch("/api/tailored");
        if (!response.ok) return;
        const states = await response.json();
        const changed = states.some((state) => {
          const row = document.querySelector(`[data-decision="${state.decision_id}"]`);
          return row && row.dataset.cvStage !== state.stage;
        });
        if (changed) {
          clearInterval(timer);
          location.reload();
        }
      } catch (error) {
        // Offline for a moment: the next tick tries again.
      }
    }, 5000);
  }
})();
