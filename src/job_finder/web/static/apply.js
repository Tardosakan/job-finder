// The apply page (docs/plan-one-tap-apply.md): Copy puts one answer on the clipboard;
// a route button picks the route by hand (an empty one lets the app pick again);
// Yes, mark applied marks the job and goes to Saved's Applied tab.
(() => {
  const errorLine = document.querySelector(".swipe-error");

  const post = async (url, body) => {
    errorLine.hidden = true;
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || jfText("save_failed", { status: response.status }));
    }
    return data;
  };

  const fail = (button, error) => {
    button.disabled = false;
    errorLine.textContent = error instanceof TypeError ? jfText("offline") : error.message;
    errorLine.hidden = false;
  };

  for (const button of document.querySelectorAll("[data-copy]")) {
    const label = button.textContent;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(button.dataset.copy);
        button.textContent = jfText("copied");
        setTimeout(() => {
          button.textContent = label;
        }, 1500);
      } catch {
        fail(button, new Error(jfText("copy_failed")));
      }
    });
  }

  const section = document.querySelector("[data-decision]");
  for (const button of document.querySelectorAll("[data-route]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await post(`/api/decisions/${section.dataset.decision}/route`, {
          route: button.dataset.route || null,
        });
        location.reload();
      } catch (error) {
        fail(button, error);
      }
    });
  }

  for (const button of document.querySelectorAll("[data-applied]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      try {
        await post(`/api/decisions/${button.dataset.applied}/applied`);
        location.href = "/saved?tab=applied";
      } catch (error) {
        fail(button, error);
      }
    });
  }
})();
