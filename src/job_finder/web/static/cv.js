// The Master CV page: upload a PDF, save each field as it changes, remove an item,
// approve. Reading and translating happen in the worker; while a request is open the
// page asks /api/cv every few seconds and reloads when it is done.
"use strict";

(() => {
  const errorLine = document.querySelector(".cv-error");
  const POLL_MS = 3000;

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

  async function run(action) {
    showError("");
    try {
      return await action();
    } catch (error) {
      showError(error instanceof TypeError ? jfText("offline") : error.message);
      return null;
    }
  }

  const upload = document.querySelector("[data-upload]");
  if (upload) {
    upload.addEventListener("change", () => {
      const file = upload.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        // A data: URL; the part after the comma is the base64 file.
        const pdf = String(reader.result).split(",", 2)[1] || "";
        run(async () => {
          await post("/api/cv/import", { filename: file.name, pdf_base64: pdf });
          location.reload();
        });
      };
      reader.readAsDataURL(file);
    });
  }

  function valueOf(input) {
    if (input.type === "checkbox") return input.checked ? "true" : "false";
    if (input.hasAttribute("data-lines")) {
      return input.value.split("\n").map((line) => line.trim()).filter(Boolean);
    }
    return input.value.trim();
  }

  for (const input of document.querySelectorAll("[data-path]")) {
    input.addEventListener("change", () => {
      const cv = input.closest("[data-cv]").dataset.cv;
      run(async () => {
        await post(`/api/cv/${cv}/field`, { path: input.dataset.path, value: valueOf(input) });
        const field = input.closest(".cv-field");
        field.classList.remove("cv-field--flag");
        field.querySelector(".cv-field__flag")?.remove();
      });
    });
  }

  for (const button of document.querySelectorAll("[data-remove]")) {
    button.addEventListener("click", () => {
      if (!confirm(jfText("confirm_remove"))) return;
      const cv = button.closest("[data-cv]").dataset.cv;
      run(async () => {
        await post(`/api/cv/${cv}/remove`, { path: button.dataset.remove });
        location.reload(); // later items move up: their paths change
      });
    });
  }

  for (const button of document.querySelectorAll("[data-approve]")) {
    button.addEventListener("click", () => {
      button.disabled = true;
      run(async () => {
        await post(`/api/cv/${button.dataset.approve}/approve`, {});
        location.reload();
      }).finally(() => {
        button.disabled = false;
      });
    });
  }

  if (document.querySelector("[data-waiting]")) {
    const poll = async () => {
      try {
        const response = await fetch("/api/cv");
        const state = await response.json();
        if (!state.requests.some((r) => r.open)) {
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
