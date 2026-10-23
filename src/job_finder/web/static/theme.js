// Me → Appearance: switch the theme now and remember it in a cookie, which the
// server reads to render <html data-theme="…"> on every later page (no flash).
"use strict";

(() => {
  const buttons = document.querySelectorAll("[data-theme-choice]");
  const bar = document.querySelector('meta[name="theme-color"]');
  const YEAR = 60 * 60 * 24 * 365;

  for (const button of buttons) {
    button.addEventListener("click", () => {
      const theme = button.dataset.themeChoice;
      document.cookie = `jf_theme=${theme}; Path=/; SameSite=Strict; Max-Age=${YEAR}`;
      document.documentElement.dataset.theme = theme;
      for (const other of buttons) {
        other.setAttribute("aria-pressed", String(other === button));
      }
      // The browser's bar follows the page: app.css's --surface for this theme.
      const surface = getComputedStyle(document.documentElement).getPropertyValue("--surface");
      bar.content = surface.trim();
    });
  }
})();
