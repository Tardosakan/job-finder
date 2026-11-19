// Keeps the text box being typed in above the on-screen keyboard, on every page (an
// iPhone's Safari and Android's Chrome alike). The keyboard covers the bottom of the page
// without making it shorter; only the "visual viewport" (the part still visible) shrinks.
// The box's row (its [data-keyboard-row], e.g. Filters' field and Add button, else the box
// itself) goes just above the keyboard when it is under it, so the space above shows what
// belongs to it (Filters: the words of its list, the newest right above the box).
"use strict";

// The part of the page the keyboard leaves visible, in the page's own coordinates.
const jfVisibleArea = () => {
  const view = window.visualViewport;
  return view
    ? { top: view.offsetTop, bottom: view.offsetTop + view.height }
    : { top: 0, bottom: window.innerHeight };
};

// Scrolls so `el`'s row ends 8 px above `visible.bottom` (or starts below `visible.top`).
// A row taller than the visible part is left to the browser (it follows the cursor).
window.jfKeepAboveKeyboard = (el, visible = jfVisibleArea()) => {
  const row = el.closest("[data-keyboard-row]") || el;
  const box = row.getBoundingClientRect();
  const gap = 8;
  if (box.height > visible.bottom - visible.top - 2 * gap) return;
  if (box.bottom > visible.bottom - gap) window.scrollBy(0, box.bottom - (visible.bottom - gap));
  else if (box.top < visible.top + gap) window.scrollBy(0, box.top - (visible.top + gap));
};

(() => {
  const typing = () => {
    const active = document.activeElement;
    return active && active.matches("textarea, input:not([type=checkbox]):not([type=radio]):not([type=file]):not([type=button]):not([type=submit])")
      ? active
      : null;
  };
  // The keyboard slides up after the focus: follow the visible part as it shrinks.
  window.visualViewport?.addEventListener("resize", () => {
    const box = typing();
    if (box) jfKeepAboveKeyboard(box);
  });
  document.addEventListener("focusin", () => {
    const box = typing();
    if (box) requestAnimationFrame(() => jfKeepAboveKeyboard(box));
  });
})();
