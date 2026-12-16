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
  const SECTION = { places: "where", languages: "languages", hide_titles: "hide_titles", student_words: "students" };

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
        // A new word comes in place, without a reload: the box keeps its focus, so the
        // keyboard stays open and the new word shows right above the box.
        if (!same && !(await showAdded(added))) {
          location.reload();
          return;
        }
        added.field.value = "";
        hold(false);
        saving = false;
        jfKeepAboveKeyboard(added.field);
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

  // After an add: the page as the server now draws it, and from it the list's chips, the
  // hidden count and the form. False when more changed than that (the check banner went,
  // say), or the page couldn't be read: the caller reloads then.
  const showAdded = async (added) => {
    try {
      const response = await fetch(location.href, { headers: { Accept: "text/html" } });
      if (!response.ok) return false;
      const fresh = new DOMParser().parseFromString(await response.text(), "text/html");
      const banner = (doc) => doc.querySelector('[data-section="check"]') !== null;
      if (banner(fresh) !== banner(document)) return false;
      const chipsBefore = (adder) => {
        const before = adder.previousElementSibling;
        return before && before.matches(".filter-chips") ? before : null;
      };
      const adder = added.field.form;
      const freshAdder = fresh.querySelector(`[data-add="${added.list}"]`);
      if (!freshAdder) return false;
      const oldChips = chipsBefore(adder);
      const newChips = chipsBefore(freshAdder);
      if (newChips) {
        const chips = document.importNode(newChips, true);
        if (oldChips) oldChips.replaceWith(chips);
        else adder.before(chips);
      } else if (oldChips) {
        oldChips.remove();
      }
      const count = fresh.querySelector("[data-hidden-now]");
      const shown = root.querySelector("[data-hidden-now]");
      if (count && shown) shown.replaceWith(document.importNode(count, true));
      const freshForm = JSON.parse(fresh.getElementById("jf-filters-form").textContent);
      for (const key of Object.keys(form)) delete form[key];
      Object.assign(form, freshForm);
      return true;
    } catch (error) {
      return false;
    }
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

  // Remove: any chip can go, the last one too. One listener on the form, so a chip added
  // in place (showAdded) works as well.
  root.addEventListener("click", (event) => {
    const chip = event.target.closest("[data-remove]");
    if (!chip || chip.disabled) return;
    const list = chip.dataset.remove;
    saveForm(SECTION[list], { [list]: form[list].filter((w) => w !== chip.dataset.word) });
  });

  const remote = root.querySelector("[data-remote-ok]");
  remote.addEventListener("click", () => {
    saveForm("where", { remote_ok: remote.getAttribute("aria-pressed") !== "true" });
  });

  const students = root.querySelector("[data-hide-students]");
  students.addEventListener("click", () => {
    saveForm("students", { hide_students: students.getAttribute("aria-pressed") !== "true" });
  });

  // A level: the picked one again unpicks it; Entry and Junior can be on together
  // ("entry_junior"); Medior and Senior drop the years limit.
  const early = ["entry", "junior"];
  const nextLevel = (tapped, now) => {
    if (tapped === now) return null;
    if (!early.includes(tapped)) return tapped;
    if (now === "entry_junior") return early.find((l) => l !== tapped);
    if (early.includes(now)) return "entry_junior";
    return tapped;
  };
  for (const button of root.querySelectorAll("[data-level]")) {
    button.addEventListener("click", () => {
      const level = nextLevel(button.dataset.level, form.level);
      const asksYears = level === "entry" || level === "junior" || level === "entry_junior";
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
