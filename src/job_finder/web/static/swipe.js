// Swipe the top card: right = interested, left = not for me. The buttons do the
// same without gestures. A tap opens the card's details in a dialog, whose buttons
// decide too. The server ranks the job again and stores the snapshot; all we send
// is which job and which way.
(() => {
  const stack = document.querySelector(".stack");
  if (!stack) return;
  const errorLine = document.querySelector(".swipe-error");
  const doneLine = document.querySelector("[data-done]");
  const undoButton = document.querySelector("[data-undo]");
  const hintLine = document.querySelector(".swipe-hint");
  // The Hidden tab has no ✕ button: there, a left swipe only shows a hint.
  const canPass = Boolean(document.querySelector('[data-swipe="pass"]'));
  const view = document.querySelector(".detail-view");
  const viewBody = view.querySelector(".detail-body");
  const THRESHOLD = 0.3; // of the card's width
  // A tap: released within TAP_MS, having moved under TAP_PX either way. A small
  // wobble still opens; a slow, deliberate drag never does.
  const TAP_PX = 10;
  const TAP_MS = 500;
  const HINT_MS = 2000;
  let hintTimers = [];
  let last = null; // { card, decisionId } of the latest swipe, for Undo
  let busy = false;
  let shown = null; // the card whose details the dialog shows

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

  function openDetails(card) {
    const front = card.querySelector(".front").cloneNode(true);
    const detail = card.querySelector(".detail").cloneNode(true);
    detail.hidden = false;
    viewBody.replaceChildren(front, detail);
    viewBody.scrollTop = 0;
    shown = card;
    view.showModal(); // closes on Esc and, in Chrome on Android, on the back gesture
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
    const startY = event.clientY;
    const startTime = event.timeStamp;
    let dx = 0;
    let dy = 0;
    card.setPointerCapture(event.pointerId);
    card.classList.add("dragging");

    const move = (e) => {
      dx = e.clientX - startX;
      dy = e.clientY - startY;
      place(card, dx);
    };
    const end = (e) => {
      card.removeEventListener("pointermove", move);
      card.removeEventListener("pointerup", end);
      card.removeEventListener("pointercancel", end);
      card.classList.remove("dragging");
      const tap =
        e.type === "pointerup" &&
        Math.abs(dx) < TAP_PX &&
        Math.abs(dy) < TAP_PX &&
        e.timeStamp - startTime < TAP_MS;
      if (tap) {
        place(card, 0);
        openDetails(card);
        return;
      }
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

  stack.addEventListener("keydown", (event) => {
    const card = event.target.closest(".card");
    if (card && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      openDetails(card);
    }
  });
  view.querySelector("[data-close]").addEventListener("click", () => view.close());
  view.addEventListener("click", (event) => {
    if (event.target === view) view.close(); // a tap on the backdrop
  });
  view.addEventListener("close", () => { shown = null; });
  for (const button of view.querySelectorAll("[data-detail-swipe]")) {
    button.addEventListener("click", () => {
      const card = shown;
      view.close();
      if (card) decide(card, button.dataset.detailSwipe);
    });
  }
})();
