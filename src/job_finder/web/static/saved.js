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
        if (!response.ok) throw new Error(data.detail || `Couldn't save (${response.status})`);
        const line = document.createElement("p");
        line.className = "applied";
        line.textContent = `Applied on ${data.applied_at.slice(0, 10)}`;
        button.replaceWith(line);
      } catch (error) {
        button.disabled = false;
        errorLine.textContent = error.message || "Can't reach the Asus. Try again.";
        errorLine.hidden = false;
      }
    });
  }
})();
