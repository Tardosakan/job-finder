// Mark applied: the server sets the date once (a second tap from another tab or an
// old page gets the first date); the page reloads so the row shows under Applied.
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
        // The row moves under Applied: the server's page has it there, with its date.
        location.reload();
      } catch (error) {
        button.disabled = false;
        errorLine.textContent = error instanceof TypeError ? jfText("offline") : error.message;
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
        errorLine.textContent = error instanceof TypeError ? jfText("offline") : error.message;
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
      errorLine.textContent = error instanceof TypeError ? jfText("offline") : error.message;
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
      if (!(await post(`/api/decisions/${button.dataset.remove}/remove`))) button.disabled = false;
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

  // Applied's search, for when a company calls: every word typed must be in the row's
  // title (either language) or company. The words are folded as geo.fold folds the rows'.
  // The text stays in the address (?q=), so Back from a job and a reload keep it.
  const search = document.querySelector("[data-saved-search]");
  if (search) {
    const rows = [...document.querySelectorAll("[data-search]")];
    const none = document.querySelector("[data-saved-none]");
    const filter = () => {
      const typed = search.value.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();
      const words = typed.split(/\s+/).filter(Boolean);
      let found = 0;
      for (const row of rows) {
        row.hidden = !words.every((word) => row.dataset.search.includes(word));
        if (!row.hidden) found += 1;
      }
      none.hidden = found > 0;
    };
    search.value = new URLSearchParams(location.search).get("q") || "";
    search.closest("search").hidden = false; // useless without this script
    filter();
    search.addEventListener("input", () => {
      filter();
      const url = new URL(location.href);
      if (search.value.trim()) url.searchParams.set("q", search.value);
      else url.searchParams.delete("q");
      url.hash = "";
      history.replaceState(history.state, "", url);
    });
    // Enter only closes the phone's keyboard: the list is filtered already.
    search.addEventListener("keydown", (event) => {
      if (event.key === "Enter") search.blur();
    });
  }

  // ⋮ menus: one open at a time; a tap elsewhere closes it.
  const menus = document.querySelectorAll(".saved-more");
  document.addEventListener("click", (event) => {
    for (const menu of menus) if (!menu.contains(event.target)) menu.open = false;
  });
  // Edit's form shows under the row: the menu closes as it opens.
  for (const button of document.querySelectorAll(".saved-more__menu [data-edit]")) {
    button.addEventListener("click", () => { button.closest(".saved-more").open = false; });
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
