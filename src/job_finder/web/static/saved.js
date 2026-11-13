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

  // Jobs added by hand: a POST, then the page reloads to show the result.
  const post = async (url, body) => {
    errorLine.hidden = true;
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body || {}),
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || jfText("save_failed", { status: response.status }));
      }
      location.reload();
      return true;
    } catch (error) {
      errorLine.textContent = error.message || jfText("offline");
      errorLine.hidden = false;
      return false;
    }
  };

  for (const button of document.querySelectorAll("[data-read]")) {
    button.addEventListener("click", async () => {
      button.disabled = true;
      if (!(await post(`/api/added/${button.dataset.read}/read`))) button.disabled = false;
    });
  }

  for (const button of document.querySelectorAll("[data-remove]")) {
    button.addEventListener("click", async () => {
      if (!confirm(button.dataset.confirm)) return;
      button.disabled = true;
      if (!(await post(`/api/added/${button.dataset.remove}/remove`))) button.disabled = false;
    });
  }

  for (const button of document.querySelectorAll("[data-edit]")) {
    const form = document.querySelector(`[data-heading="${button.dataset.edit}"]`);
    button.addEventListener("click", () => {
      form.hidden = !form.hidden;
      if (!form.hidden) form.elements.title.focus();
    });
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      const save = form.querySelector("button[type=submit]");
      save.disabled = true;
      const body = { title: form.elements.title.value, company: form.elements.company.value };
      if (!(await post(`/api/added/${button.dataset.edit}/heading`, body))) save.disabled = false;
    });
  }

  // While an added job is being read, ask every 3 s; reload when its state changed.
  if (document.querySelector("[data-read-poll]")) {
    const readTimer = setInterval(async () => {
      try {
        const response = await fetch("/api/saved");
        if (!response.ok) return;
        const { jobs } = await response.json();
        const changed = jobs.some((job) => {
          const row = document.querySelector(`[data-decision="${job.decision_id}"]`);
          return row && row.dataset.reading !== (job.reading || "");
        });
        if (changed) {
          clearInterval(readTimer);
          location.reload();
        }
      } catch (error) {
        // Offline for a moment: the next tick tries again.
      }
    }, 3000);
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
