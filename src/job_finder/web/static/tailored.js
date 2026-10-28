// The tailored CV's check screen: save a field when it changes, confirm a yellow mark,
// remove an item, approve. Every answer changes the marks, so the page reloads after
// each write. While the PDF is being drawn the page asks every few seconds.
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

  async function run(action) {
    showError("");
    try {
      await action();
      location.reload();
    } catch (error) {
      showError(error instanceof TypeError ? jfText("offline") : error.message);
    }
  }

  function valueOf(input) {
    if (input.hasAttribute("data-lines")) {
      return input.value.split("\n").map((line) => line.trim()).filter(Boolean);
    }
    return input.value.trim();
  }

  for (const input of document.querySelectorAll("[data-path]")) {
    input.addEventListener("change", () => {
      run(() => post("field", { path: input.dataset.path, value: valueOf(input) }));
    });
  }

  for (const button of document.querySelectorAll("[data-confirm]")) {
    button.addEventListener("click", () => {
      run(() => post("confirm", { path: button.dataset.confirm }));
    });
  }

  for (const button of document.querySelectorAll("[data-remove]")) {
    button.addEventListener("click", () => {
      if (!confirm(jfText("confirm_remove"))) return;
      run(() => post("remove", { path: button.dataset.remove }));
    });
  }

  for (const button of document.querySelectorAll("[data-approve]")) {
    button.addEventListener("click", () => {
      button.disabled = true;
      run(() => post("approve", {}));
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
