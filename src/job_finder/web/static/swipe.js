// Drag the top card: right = interested, left = not for me. Past THRESHOLD of the
// card's width a release decides (jfFeed, detail.js); otherwise the card springs back.
// A tap opens the card's details.
(() => {
  const stack = document.querySelector(".jf-stack");
  const feed = window.jfFeed;
  if (!stack || !feed) return;
  const THRESHOLD = 0.3; // of the card's width
  const INTENT_PX = 40; // from here the head row says what a release would do
  const MAX_TILT = 3; // degrees
  // iOS's back swipe starts at the screen's left edge: a press there is left to it.
  const EDGE_PX = 24;
  // A tap: released within TAP_MS, having moved under TAP_PX either way. A small
  // wobble still opens; a slow, deliberate drag never does.
  const TAP_PX = 10;
  const TAP_MS = 500;
  const still = window.matchMedia("(prefers-reduced-motion: reduce)");

  function place(card, dx) {
    const tilt = still.matches ? 0 : Math.max(-MAX_TILT, Math.min(MAX_TILT, dx / 20));
    card.style.transform = dx ? `translateX(${dx}px) rotate(${tilt}deg)` : "";
    // The card behind grows towards full size as the drag nears the deciding line
    // (as Android's Swiping.kt): app.css turns --grow (0-1) into its scale.
    const behind = card.nextElementSibling;
    if (behind) {
      const grow = still.matches ? 0 : Math.min(1, Math.abs(dx) / (card.offsetWidth * THRESHOLD));
      if (grow) behind.style.setProperty("--grow", grow.toFixed(3));
      else behind.style.removeProperty("--grow");
    }
    // Touch the attribute only when the intent changes: each change restyles the card.
    const intent = Math.abs(dx) < INTENT_PX ? undefined : dx > 0 ? "like" : "pass";
    if (card.dataset.drag !== intent) {
      if (intent) card.dataset.drag = intent;
      else delete card.dataset.drag;
    }
  }

  stack.addEventListener("pointerdown", (event) => {
    const card = feed.top();
    if (!card || card.dataset.leave || !card.contains(event.target)) return;
    if (event.clientX < EDGE_PX) {
      // No drag from the edge (iOS's back swipe), but a tap there still opens the job.
      const x = event.clientX;
      const y = event.clientY;
      const at = event.timeStamp;
      card.addEventListener(
        "pointerup",
        (e) => {
          const still = Math.abs(e.clientX - x) < TAP_PX && Math.abs(e.clientY - y) < TAP_PX;
          if (still && e.timeStamp - at < TAP_MS) feed.open(card);
        },
        { once: true },
      );
      return;
    }
    const startX = event.clientX;
    const startY = event.clientY;
    const startTime = event.timeStamp;
    let dx = 0;
    let dy = 0;
    let frame = 0; // a pending requestAnimationFrame: at most one move per screen frame
    card.setPointerCapture(event.pointerId);
    card.classList.add("is-dragging");

    const move = (e) => {
      dx = e.clientX - startX;
      dy = e.clientY - startY;
      if (!frame) {
        frame = requestAnimationFrame(() => {
          frame = 0;
          place(card, dx);
        });
      }
    };
    const end = (e) => {
      cancelAnimationFrame(frame);
      frame = 0;
      card.removeEventListener("pointermove", move);
      card.removeEventListener("pointerup", end);
      card.removeEventListener("pointercancel", end);
      card.classList.remove("is-dragging");
      const tap =
        e.type === "pointerup" &&
        Math.abs(dx) < TAP_PX &&
        Math.abs(dy) < TAP_PX &&
        e.timeStamp - startTime < TAP_MS;
      if (tap) {
        place(card, 0);
        feed.open(card);
        return;
      }
      // pointercancel: the browser took over (a vertical scroll), so spring back.
      const far = e.type === "pointerup" && Math.abs(dx) > card.offsetWidth * THRESHOLD;
      if (far) {
        card.nextElementSibling?.style.removeProperty("--grow");
        feed.decide(card, dx > 0 ? "like" : "pass");
      } else {
        place(card, 0);
      }
    };
    card.addEventListener("pointermove", move);
    card.addEventListener("pointerup", end);
    card.addEventListener("pointercancel", end);
  });
})();
