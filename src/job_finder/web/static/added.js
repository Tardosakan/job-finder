// Add a job by hand: paste the whole ad, Save, back to Saved where it is read.
(() => {
  const form = document.querySelector("[data-added]");
  if (!form) return;
  const text = form.elements.text;
  const count = form.querySelector("[data-count]");
  const short = form.querySelector("[data-short]");
  const errorLine = form.querySelector(".cv-error");
  const tooLong = form.querySelector("[data-too-long]");
  const paste = form.querySelector("[data-paste]");
  const save = form.querySelector("button[type=submit]");
  const min = Number(form.dataset.min);
  const max = Number(form.dataset.max);

  // The CV maker counts characters without spaces; so does the warning. The server's
  // limit counts the trimmed text (spaces inside count), as Android's PasteHint does.
  // Save is off while the box is blank or too long.
  const update = () => {
    // [...text] counts characters (code points) as Python's len() does; .length would
    // count an emoji twice.
    const chars = [...text.value.replace(/\s/g, "")].length;
    const over = [...text.value.trim()].length > max;
    count.textContent = jfText("added_chars", { n: chars });
    count.hidden = over;
    short.hidden = over || chars === 0 || chars >= min;
    tooLong.hidden = !over;
    save.disabled = over || chars === 0;
  };
  text.addEventListener("input", update);
  update();

  // Reads the clipboard only when tapped; a refused read changes nothing. The paste
  // replaces the box's contents, as on Android.
  if (navigator.clipboard?.readText) {
    paste.hidden = false;
    paste.addEventListener("click", async () => {
      let pasted;
      try {
        pasted = await navigator.clipboard.readText();
      } catch {
        return;
      }
      if (!pasted) return;
      text.value = pasted;
      update();
      text.focus();
    });
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    save.disabled = true;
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
      update();
      errorLine.textContent = error instanceof TypeError ? jfText("offline") : error.message;
      errorLine.hidden = false;
    }
  });
})();
