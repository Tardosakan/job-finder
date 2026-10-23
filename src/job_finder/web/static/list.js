// List: a tap on a row opens its detail (detail.js); Enter and Space already do.
// Deciding there removes the row, as a swipe removes a card.
"use strict";

(() => {
  const list = document.querySelector(".jf-list");
  const feed = window.jfFeed;
  if (!list || !feed) return;
  list.addEventListener("click", (event) => {
    const row = event.target.closest(".jf-row");
    if (row) feed.open(row);
  });
})();
