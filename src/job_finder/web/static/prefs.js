// The two choices the server reads from cookies, so a page never flashes the wrong
// one: Me → Appearance (the theme, switched now) and the Feed's Cards | List (the
// link goes on; ?view= renders it, the cookie keeps it for the next visit).
"use strict";

(() => {
  const YEAR = 60 * 60 * 24 * 365;
  const remember = (name, value) => {
    document.cookie = `${name}=${value}; Path=/; SameSite=Strict; Max-Age=${YEAR}`;
  };

  const themes = document.querySelectorAll("[data-theme-choice]");
  const bar = document.querySelector('meta[name="theme-color"]');
  for (const button of themes) {
    button.addEventListener("click", () => {
      const theme = button.dataset.themeChoice;
      remember("jf_theme", theme);
      document.documentElement.dataset.theme = theme;
      for (const other of themes) {
        other.setAttribute("aria-pressed", String(other === button));
      }
      // The browser's bar follows the page: app.css's --surface for this theme.
      const surface = getComputedStyle(document.documentElement).getPropertyValue("--surface");
      bar.content = surface.trim();
    });
  }

  for (const link of document.querySelectorAll("[data-view-choice]")) {
    link.addEventListener("click", () => remember("jf_view", link.dataset.viewChoice));
  }
})();
