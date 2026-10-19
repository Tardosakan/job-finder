// Swipe the top card: right = interested, left = not for me. The buttons do the
// same without gestures. The server ranks the job again and stores the snapshot;
// all we send is which job and which way.
(() => {
  const stack = document.querySelector(".stack");
  if (!stack) return;
  const errorLine = document.querySelector(".swipe-error");
  const doneLine = document.querySelector("[data-done]");
  const undoButton = document.querySelector("[data-undo]");
  const hintLine = document.querySelector(".swipe-hint");
  // The Hidden tab has no ✕ button: there, a left swipe only shows a hint.
  const canPass = Boolean(document.querySelector('[data-swipe="pass"]'));
  const THRESHOLD = 0.3; // of the card's width
  const HINT_MS = 2000;
  let hintTimers = [];
  let last = null; // { card, decisionId } of the latest swipe, for Undo
  let busy = false;

  const topCard = () => stack.querySelector(".card");
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  function showError(text) {
    errorLine.textContent = text;
    errorLine.hidden = !text;
  }

  function showHint(text) {
    if (!hintLine) return;
    hintTimers.forEach(clearTimeout);
    hintLine.textContent = text;
    hintLine.classList.remove("fading");
    hintLine.hidden = false;
    hintTimers = [
      setTimeout(() => hintLine.classList.add("fading"), HINT_MS),
      setTimeout(() => { hintLine.hidden = true; }, HINT_MS + 400), // after the fade
    ];
  }

  function place(card, dx) {
    card.style.transform = dx ? `translateX(${dx}px) rotate(${dx / 20}deg)` : "";
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || `Couldn't save (${response.status})`);
    }
    return data;
  }

  async function decide(card, swipe) {
    if (busy) return;
    busy = true;
    showError("");
    card.classList.remove("dragging");
    place(card, (swipe === "like" ? 1 : -1) * window.innerWidth * 1.2);
    try {
      const [data] = await Promise.all([
        post("/decisions", { posting_id: Number(card.dataset.postingId), swipe }),
        wait(200), // let the card fly off first
      ]);
      card.remove();
      last = { card, decisionId: data.decision_id };
      undoButton.disabled = false;
      doneLine.hidden = Boolean(topCard());
    } catch (error) {
      place(card, 0);
      showError(error.message || "Can't reach the Asus. Try again.");
    } finally {
      busy = false;
    }
  }

  async function undo() {
    if (busy || !last) return;
    busy = true;
    showError("");
    try {
      await post(`/decisions/${last.decisionId}/undo`);
      place(last.card, 0);
      stack.prepend(last.card);
      doneLine.hidden = true;
      last = null;
      undoButton.disabled = true;
    } catch (error) {
      showError(error.message || "Can't reach the Asus. Try again.");
    } finally {
      busy = false;
    }
  }

  stack.addEventListener("pointerdown", (event) => {
    const card = topCard();
    if (busy || !card || !card.contains(event.target)) return;
    const startX = event.clientX;
    let dx = 0;
    card.setPointerCapture(event.pointerId);
    card.classList.add("dragging");

    const move = (e) => {
      dx = e.clientX - startX;
      place(card, dx);
    };
    const end = (e) => {
      card.removeEventListener("pointermove", move);
      card.removeEventListener("pointerup", end);
      card.removeEventListener("pointercancel", end);
      card.classList.remove("dragging");
      // pointercancel: the browser took over (a vertical scroll), so spring back.
      const far = e.type === "pointerup" && Math.abs(dx) > card.offsetWidth * THRESHOLD;
      if (far && (dx > 0 || canPass)) {
        decide(card, dx > 0 ? "like" : "pass");
      } else {
        if (far) showHint("Hidden jobs can only be rescued");
        place(card, 0);
      }
    };
    card.addEventListener("pointermove", move);
    card.addEventListener("pointerup", end);
    card.addEventListener("pointercancel", end);
  });

  for (const button of document.querySelectorAll("[data-swipe]")) {
    button.addEventListener("click", () => {
      const card = topCard();
      if (card) decide(card, button.dataset.swipe);
    });
  }
  undoButton.addEventListener("click", undo);
})();
