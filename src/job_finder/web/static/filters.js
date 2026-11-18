// Filters: each change sends the whole form (POST /api/filters/form) and reloads, so the
// server shows the truth (chips, the years line, the hidden count). As Android's
// FiltersViewModel: one save at a time; a refusal shows under its section, and the page
// stays as it was (a typed word stays in its field).
"use strict";

(() => {
  const root = document.querySelector("[data-filters]");
  if (!root) return;
  const form = JSON.parse(document.getElementById("jf-filters-form").textContent);
  let saving = false;

  // While a save runs: buttons off, fields read-only. A disabled field would lose its
  // focus, and on an iPhone the keyboard would close after a refused save.
  const hold = (held) => {
    for (const button of root.querySelectorAll("button")) button.disabled = held;
    for (const input of root.querySelectorAll("input")) input.readOnly = held;
  };

  const message = (section) =>
    root.querySelector(`[data-section="${section}"] [data-filters-message]`);

  // The section a list or field belongs to (for the message under it).
  const SECTION = { places: "where", languages: "languages", hide_titles: "hide_titles" };

  // `added`: the add field and its list, when the save adds a word. A word already
  // there by another name ("angol" beside English) changes nothing: no reload then.
  const save = async (section, url, body, added) => {
    if (saving) return;
    saving = true;
    hold(true);
    for (const line of root.querySelectorAll("[data-filters-message]")) line.textContent = "";
    try {
      const response = await fetch(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      if (response.ok) {
        const data = added ? await response.json().catch(() => null) : null;
        const same = data && JSON.stringify(data.form[added.list]) === JSON.stringify(form[added.list]);
        if (!same) {
          location.reload();
          return;
        }
        added.field.value = "";
        hold(false);
        saving = false;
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
    hold(false);
    saving = false;
  };

  const saveForm = (section, changes, added) =>
    save(section, "/api/filters/form", { ...form, ...changes }, added);

  // Add: spaces tidied; a blank word or one already there (any case) does nothing.
  for (const adder of root.querySelectorAll("[data-add]")) {
    adder.addEventListener("submit", (event) => {
      event.preventDefault();
      const list = adder.dataset.add;
      const word = adder.elements.word.value.trim().replace(/\s+/g, " ");
      const words = form[list];
      if (!word || words.some((w) => w.toLowerCase() === word.toLowerCase())) return;
      saveForm(SECTION[list], { [list]: [...words, word] }, { list, field: adder.elements.word });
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
