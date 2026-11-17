// The Master CV page, one language at a time: upload a PDF, approve, send a failed
// update of the other language again (Retry). Items are edited on their own page
// (cv_item.js). Reading and translating happen in the worker; while a request is open the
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

  const retry = document.querySelector("[data-mirror-retry]");
  if (retry) {
    retry.addEventListener("click", () => {
      retry.disabled = true;
      run(async () => {
        await post("/api/cv/mirror/retry", {});
        location.reload();
      }).finally(() => {
        retry.disabled = false;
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
