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
})();
