// Filters: each change sends the whole form (POST /api/filters/form) and reloads, so the
// server shows the truth (chips, the years line, the hidden count). As Android's
// FiltersViewModel: one save at a time; a refusal shows under its section, and the page
// stays as it was (a typed word stays in its field).
"use strict";

(() => {
  const root = document.querySelector("[data-filters]");
  if (!root) return;
  const form = JSON.parse(document.getElementById("jf-filters-form").textContent);
  const controls = () => root.querySelectorAll("button, input");
  let saving = false;

  const message = (section) =>
    root.querySelector(`[data-section="${section}"] [data-filters-message]`);

  // The section a list or field belongs to (for the message under it).
  const SECTION = { places: "where", job_types: "job_types", languages: "languages",
    hide_titles: "hide_titles" };

  const save = async (section, url, body) => {
    if (saving) return;
    saving = true;
    for (const control of controls()) control.disabled = true;
    for (const line of root.querySelectorAll("[data-filters-message]")) line.textContent = "";
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (response.ok) {
        location.reload();
        return;
      }
      let text = jfText("filters_save_failed");
      if (response.status < 500) {
        const data = await response.json().catch(() => ({}));
        if (typeof data.detail === "string") text = data.detail;
      }
      message(section).textContent = text;
    } catch (error) {
      message(section).textContent = jfText("filters_save_failed");
    }
    for (const control of controls()) control.disabled = false;
    saving = false;
  };

  const saveForm = (section, changes) =>
    save(section, "/api/filters/form", { ...form, ...changes });

  // Add: spaces tidied; a blank word or one already there (any case) does nothing.
  for (const adder of root.querySelectorAll("[data-add]")) {
    adder.addEventListener("submit", (event) => {
      event.preventDefault();
      const list = adder.dataset.add;
      const word = adder.elements.word.value.trim().replace(/\s+/g, " ");
      const words = form[list];
      if (!word || words.some((w) => w.toLowerCase() === word.toLowerCase())) return;
      saveForm(SECTION[list], { [list]: [...words, word] });
    });
  }

  // Remove: any chip can go, the last one too.
  for (const chip of root.querySelectorAll("[data-remove]")) {
    chip.addEventListener("click", () => {
      const list = chip.dataset.remove;
      saveForm(SECTION[list], { [list]: form[list].filter((w) => w !== chip.dataset.word) });
    });
  }

  const remote = root.querySelector("[data-remote-ok]");
  remote.addEventListener("click", () => {
    saveForm("where", { remote_ok: remote.getAttribute("aria-pressed") !== "true" });
  });

  // A level: the picked one again unpicks it; Medior and Senior drop the years limit.
  for (const button of root.querySelectorAll("[data-level]")) {
    button.addEventListener("click", () => {
      const level = button.dataset.level === form.level ? null : button.dataset.level;
      const asksYears = level === "entry" || level === "junior";
      saveForm("level", { level, max_years: asksYears ? form.max_years : null });
    });
  }

  // The years: empty is no limit; the server checks the range.
  const years = root.querySelector("[data-max-years]");
  if (years) {
    years.addEventListener("submit", (event) => {
      event.preventDefault();
      const typed = years.elements.years.value.trim();
      // Not a number: sent as typed, so the server refuses it (not "no limit").
      const value = typed === "" ? null : /^\d+$/.test(typed) ? Number(typed) : typed;
      if (value === form.max_years) return;
      saveForm("level", { max_years: value });
    });
  }

  const looksRight = root.querySelector("[data-looks-right]");
  if (looksRight) {
    looksRight.addEventListener("click", () => save("check", "/api/filters/confirm"));
  }
})();
