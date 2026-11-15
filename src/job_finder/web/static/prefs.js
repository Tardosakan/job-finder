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

  // Me → CV: whether a like starts a tailored CV. The button shows the saved choice.
  const cvSwitch = document.querySelector("[data-cv-after-like]");
  if (cvSwitch) {
    cvSwitch.addEventListener("click", async () => {
      const want = cvSwitch.getAttribute("aria-pressed") !== "true";
      cvSwitch.disabled = true;
      try {
        const response = await fetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ cv_after_like: want }),
        });
        if (!response.ok) throw new Error(String(response.status));
        const data = await response.json();
        cvSwitch.setAttribute("aria-pressed", String(data.cv_after_like));
      } catch (error) {
        // Left as it was: the button shows what the server has.
      } finally {
        cvSwitch.disabled = false;
      }
    });
  }

  // Me → Pay: how salaries are shown, saved on the server. Pressed at once; a failed
  // save puts the old choice back and says so.
  const pays = [...document.querySelectorAll("[data-pay-choice]")];
  const payMessage = document.querySelector("[data-pay-message]");
  const press = (choice) => {
    for (const button of pays) {
      button.setAttribute("aria-pressed", String(button.dataset.payChoice === choice));
    }
  };
  for (const button of pays) {
    button.addEventListener("click", async () => {
      const before = pays.find((b) => b.getAttribute("aria-pressed") === "true");
      const want = button.dataset.payChoice;
      press(want);
      payMessage.textContent = "";
      try {
        const response = await fetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ pay_period: want }),
        });
        if (!response.ok) throw new Error(String(response.status));
        press((await response.json()).pay_period);
      } catch (error) {
        press(before ? before.dataset.payChoice : "month");
        payMessage.textContent = jfText("not_saved");
      }
    });
  }

  for (const link of document.querySelectorAll("[data-view-choice]")) {
    link.addEventListener("click", () => remember("jf_view", link.dataset.viewChoice));
  }
})();
