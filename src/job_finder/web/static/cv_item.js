// One master CV item on its own page (cv_item.html). Save sends only the fields that
// changed: a list item through /item, a new one through /add, contact or summary one
// /field per field. Nothing changed: back without a request (no AI cost). A refusal
// shows under the form and the typed values stay.
"use strict";

(() => {
  const form = document.querySelector("[data-edit]");
  if (!form) return;
  const { cv, kind, back, item, section } = form.dataset;
  const errorLine = form.querySelector(".cv-error");
  const save = form.querySelector("[data-save]");
  const inputs = [...form.querySelectorAll("[data-path]")];

  function valueOf(input) {
    if (input.type === "checkbox") return input.checked;
    if (input.hasAttribute("data-lines")) {
      return input.value.split("\n").map((line) => line.trim()).filter(Boolean);
    }
    return input.value.trim();
  }

  // What the page was drawn with, to send only what the person changed.
  const before = new Map(inputs.map((input) => [input, JSON.stringify(valueOf(input))]));

  function showError(text) {
    errorLine.textContent = text;
    errorLine.hidden = !text;
  }

  async function post(url, body) {
    const response = await fetch(url, {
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

  async function run(button, action) {
    showError("");
    button.disabled = true;
    try {
      await action();
      location.replace(back); // the CV with this section open
    } catch (error) {
      showError(error instanceof TypeError ? jfText("offline") : error.message);
      button.disabled = false;
    }
  }

  form.addEventListener("submit", (event) => {
    event.preventDefault();
    const changed = inputs.filter((input) => JSON.stringify(valueOf(input)) !== before.get(input));
    if (!changed.length) {
      location.replace(back);
      return;
    }
    const values = Object.fromEntries(changed.map((input) => [input.dataset.path, valueOf(input)]));
    run(save, async () => {
      if (kind === "add") {
        await post(`/api/cv/${cv}/add`, { section, values });
      } else if (kind === "list") {
        await post(`/api/cv/${cv}/item`, { item, values });
      } else {
        for (const [path, value] of Object.entries(values)) {
          await post(`/api/cv/${cv}/field`, { path, value });
        }
      }
    });
  });

  const remove = form.querySelector("[data-remove]");
  if (remove) {
    remove.addEventListener("click", () => {
      if (!confirm(jfText("confirm_remove"))) return;
      run(remove, () => post(`/api/cv/${cv}/remove`, { path: item }));
    });
  }
})();
