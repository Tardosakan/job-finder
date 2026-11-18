// Me → My searches: type a few letters, tap one of the list's jobs to add it, tap a chip
// to remove it. Suggestions come from the list embedded in the page (#jf-job-list), the
// way jobs.suggest() finds them: a name, or a word of a name, starting with what was
// typed, case and accents ignored, whole-name starts first. Free text is never sent.
// Each change posts JSON and redraws the chips from the answer (MyJobsOut); a refusal
// shows the server's own words.
"use strict";

(() => {
  const root = document.querySelector("[data-searches]");
  if (!root) return;
  const jobs = JSON.parse(document.getElementById("jf-job-list").textContent);
  const hungarian = root.dataset.language === "hu";
  const list = root.querySelector("[data-searches-list]");
  const empty = root.querySelector("[data-searches-empty]");
  const chip = root.querySelector("[data-search-chip]");
  const form = root.querySelector("[data-search-add]");
  const field = form.elements.job;
  const box = root.querySelector("[data-suggestions]");
  const message = root.querySelector("[data-searches-message]");
  const next = root.querySelector("[data-searches-next]");
  const LIMIT = 8;
  let busy = false;

  // As job_finder.geo.fold + jobs._words: lower case, no accents, plain words.
  const words = (text) =>
    text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().match(/[0-9a-z+#]+/g) || [];
  const folded = jobs.map((job) =>
    [job.hu, job.en, ...job.also].map((name) => words(name).join(" ")),
  );

  const picked = () => new Set([...list.querySelectorAll("[data-remove-job]")].map((b) => b.dataset.removeJob));

  const suggest = (query) => {
    const q = words(query).join(" ");
    if (!q) return [];
    const mine = picked();
    const first = [];
    const later = [];
    jobs.forEach((job, i) => {
      if (mine.has(job.id)) return;
      if (folded[i].some((name) => name.startsWith(q))) first.push(job);
      else if (folded[i].some((name) => name.split(" ").some((w) => w.startsWith(q)))) later.push(job);
    });
    return [...first, ...later].slice(0, LIMIT);
  };

  const post = async (url, body) => {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(data.detail || jfText("save_failed", { status: response.status }));
      error.status = response.status;
      throw error;
    }
    return data;
  };

  const showError = (error) => {
    message.textContent = error instanceof TypeError ? jfText("offline") : error.message;
  };

  const draw = (state) => {
    list.replaceChildren(
      ...state.jobs.map((job) => {
        const item = chip.content.firstElementChild.cloneNode(true);
        const button = item.querySelector("button");
        button.dataset.removeJob = job.id;
        button.setAttribute("aria-label", button.getAttribute("aria-label").replace("{keyword}", job.name));
        button.querySelector("span").textContent = job.name;
        return item;
      }),
    );
    empty.hidden = state.jobs.length > 0;
  };

  let shown = [];
  const showSuggestions = () => {
    shown = suggest(field.value);
    box.replaceChildren(
      ...shown.map((job) => {
        const option = document.createElement("li");
        option.setAttribute("role", "option");
        option.dataset.job = job.id;
        const main = hungarian ? job.hu : job.en;
        const other = hungarian ? job.en : job.hu;
        option.append(main);
        if (other.toLowerCase() !== main.toLowerCase()) {
          const small = document.createElement("small");
          small.textContent = other;
          option.append(small);
        }
        return option;
      }),
    );
    box.hidden = shown.length === 0;
    field.setAttribute("aria-expanded", String(!box.hidden));
    const typed = words(field.value).length > 0;
    message.textContent = typed && shown.length === 0 ? root.querySelector("[data-no-match]").dataset.noMatch : "";
  };

  const pick = async (id) => {
    if (busy) return;
    busy = true;
    message.textContent = "";
    try {
      draw(await post("/api/searches", { job: id }));
      field.value = "";
      showSuggestions();
      next.hidden = false;
    } catch (error) {
      showError(error);
    } finally {
      busy = false;
    }
  };

  field.addEventListener("input", showSuggestions);

  // Enter takes the first suggestion; with none, nothing is sent (the no-match line shows).
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (shown.length > 0) pick(shown[0].id);
    else showSuggestions();
  });

  box.addEventListener("click", (event) => {
    const option = event.target.closest("[data-job]");
    if (option) pick(option.dataset.job);
  });

  list.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-remove-job]");
    if (!button) return;
    button.disabled = true;
    message.textContent = "";
    try {
      draw(await post(`/api/searches/${encodeURIComponent(button.dataset.removeJob)}/remove`, {}));
      showSuggestions();
    } catch (error) {
      // 404: already removed (on another phone); read the list again instead.
      const fresh = error.status === 404 ? await fetch("/api/searches").catch(() => null) : null;
      if (fresh && fresh.ok) {
        draw(await fresh.json());
        showSuggestions();
        return;
      }
      showError(error);
      button.disabled = false;
    }
  });
})();
