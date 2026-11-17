// The tailored CV's check screen, folded like the master CV: a field opens one editor
// dialog (as Android's field tap), confirm a yellow mark, remove an item, approve.
// Every answer changes the marks, so the page reloads after each write, with the
// section it happened in open. While the PDF is being drawn the page asks every few
// seconds.
"use strict";

(() => {
  const root = document.querySelector("[data-tailored]");
  if (!root) return;
  const id = root.dataset.tailored;
  const errorLine = document.querySelector(".cv-error");
  const POLL_MS = 3000;

  function showError(text) {
    errorLine.textContent = text;
    errorLine.hidden = !text;
  }

  async function post(action, body) {
    const response = await fetch(`/api/tailored/${id}/${action}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || jfText("save_failed", { status: response.status }));
    }
    return data;
  }

  // The page again, with the section `from` sits in open (?open=).
  function reloadAt(from) {
    const section = from?.closest("[data-section]")?.dataset.section;
    const url = new URL(location.href);
    if (section) url.searchParams.set("open", section);
    else url.searchParams.delete("open");
    location.replace(url);
  }

  function failure(error) {
    return error instanceof TypeError ? jfText("offline") : error.message;
  }

  async function run(from, action) {
    showError("");
    try {
      await action();
      reloadAt(from);
    } catch (error) {
      showError(failure(error));
    }
  }

  // The dialog's text as the field's value: one entry per line for a list.
  function valueOf(input, kind) {
    if (kind === "lines") {
      return input.value.split("\n").map((line) => line.trim()).filter(Boolean);
    }
    return input.value.trim();
  }

  const dialog = document.querySelector("dialog.tedit");
  if (dialog) {
    const label = dialog.querySelector("#tedit-label");
    const [line, area] = dialog.querySelectorAll("[data-dialog-input]");
    const hint = dialog.querySelector("[data-lines-hint]");
    const dialogError = dialog.querySelector(".cv-error");
    let editing = null; // the field's button

    for (const button of document.querySelectorAll("[data-edit]")) {
      button.addEventListener("click", () => {
        editing = button;
        const { kind } = button.dataset;
        const value = JSON.parse(button.dataset.value);
        label.textContent = button.dataset.label;
        line.hidden = kind !== "text";
        area.hidden = kind === "text";
        hint.hidden = kind !== "lines";
        const input = kind === "text" ? line : area;
        input.value = Array.isArray(value) ? value.join("\n") : value;
        dialogError.hidden = true;
        dialog.returnValue = ""; // Escape keeps the last value in some browsers
        dialog.showModal();
        input.focus();
      });
    }

    dialog.addEventListener("close", () => {
      if (dialog.returnValue !== "save" || !editing) return;
      const { kind } = editing.dataset;
      const input = kind === "text" ? line : area;
      const value = valueOf(input, kind);
      const before = JSON.parse(editing.dataset.value);
      if (JSON.stringify(value) === JSON.stringify(before)) return; // nothing changed
      post("field", { path: editing.dataset.edit, value })
        .then(() => reloadAt(editing))
        .catch((error) => {
          dialogError.textContent = failure(error);
          dialogError.hidden = false;
          dialog.showModal(); // the typed text stays
        });
    });
  }

  for (const button of document.querySelectorAll("[data-confirm]")) {
    button.addEventListener("click", () => {
      run(button, () => post("confirm", { path: button.dataset.confirm }));
    });
  }

  for (const button of document.querySelectorAll("[data-remove]")) {
    button.addEventListener("click", () => {
      if (!confirm(jfText("confirm_remove"))) return;
      run(button, () => post("remove", { path: button.dataset.remove }));
    });
  }

  for (const button of document.querySelectorAll("[data-approve]")) {
    button.addEventListener("click", () => {
      button.disabled = true;
      run(null, () => post("approve", {}));
    });
  }

  if (document.querySelector("[data-waiting]")) {
    const poll = async () => {
      try {
        const response = await fetch(`/api/tailored/${id}`);
        const state = await response.json();
        if (state.status !== "rendering") {
          location.reload();
          return;
        }
      } catch {
        // Offline for a moment: ask again next time.
      }
      setTimeout(poll, POLL_MS);
    };
    setTimeout(poll, POLL_MS);
  }
})();
