// Add a job by hand: paste the whole ad, Save, back to Saved where it is read.
(() => {
  const form = document.querySelector("[data-added]");
  if (!form) return;
  const text = form.elements.text;
  const count = form.querySelector("[data-count]");
  const short = form.querySelector("[data-short]");
  const errorLine = form.querySelector(".cv-error");
  const min = Number(form.dataset.min);

  // The CV maker counts characters without spaces; so does the warning.
  const update = () => {
    const chars = text.value.replace(/\s/g, "").length;
    count.textContent = jfText("added_chars", { n: chars });
    short.hidden = chars === 0 || chars >= min;
  };
  text.addEventListener("input", update);
  update();

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    errorLine.hidden = true;
    try {
      const response = await fetch("/api/added", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text.value, link: form.elements.link.value || null }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.detail || jfText("save_failed", { status: response.status }));
      }
      location.href = "/saved";
    } catch (error) {
      button.disabled = false;
      errorLine.textContent = error.message || jfText("offline");
      errorLine.hidden = false;
    }
  });
})();
