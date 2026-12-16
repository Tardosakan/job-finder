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

  // Settings → CV: Yes | No switches, each one setting (cv_after_like: a like starts a
  // tailored CV; auto_approve_cv: a CV with no red mark approves itself). The pressed
  // button shows the saved choice (what the server answers, not what was tapped).
  const yesNo = (attribute, field) => {
    const choices = document.querySelectorAll(`[${attribute}]`);
    const message = document.querySelector(`[${attribute}-message]`);
    const show = (on) => {
      choices.forEach((b) => b.setAttribute("aria-pressed", String((b.getAttribute(attribute) === "true") === on)));
    };
    choices.forEach((button) => {
      button.addEventListener("click", async () => {
        if (button.getAttribute("aria-pressed") === "true") return;
        const want = button.getAttribute(attribute) === "true";
        choices.forEach((b) => { b.disabled = true; });
        message.textContent = "";
        try {
          const response = await fetch("/api/settings", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ [field]: want }),
          });
          if (!response.ok) throw new Error(String(response.status));
          const data = await response.json();
          show(data[field]);
        } catch (error) {
          // Left as it was: the buttons show what the server has.
          message.textContent = jfText("not_saved");
        } finally {
          choices.forEach((b) => { b.disabled = false; });
        }
      });
    });
  };
  yesNo("data-cv-after-like", "cv_after_like");
  yesNo("data-auto-approve", "auto_approve_cv");

  // Settings → Pay: how salaries are shown, saved on the server. Pressed at once; the saves go
  // one at a time in tap order (so the server ends on the last tap), and only the last
  // tap's answer reaches the switch: a failed last save goes back to what the server has.
  const pays = [...document.querySelectorAll("[data-pay-choice]")];
  const payMessage = document.querySelector("[data-pay-message]");
  const pressed = () => pays.find((b) => b.getAttribute("aria-pressed") === "true");
  const press = (choice) => {
    for (const button of pays) {
      button.setAttribute("aria-pressed", String(button.dataset.payChoice === choice));
    }
  };
  let onServer = pressed() ? pressed().dataset.payChoice : "month";
  let latest = 0;
  let saves = Promise.resolve();
  const save = async (want, ticket) => {
    try {
      const response = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pay_period: want }),
      });
      if (!response.ok) throw new Error(String(response.status));
      onServer = (await response.json()).pay_period;
      if (ticket === latest) press(onServer);
    } catch (error) {
      if (ticket === latest) {
        press(onServer);
        payMessage.textContent = jfText("not_saved");
      }
    }
  };
  for (const button of pays) {
    button.addEventListener("click", () => {
      const want = button.dataset.payChoice;
      if (pressed() === button) return;
      press(want);
      payMessage.textContent = "";
      const ticket = ++latest;
      saves = saves.then(() => save(want, ticket));
    });
  }

  // Settings → Language: saved on the server, which writes every page's words, so a saved
  // choice reloads the page. A failed save goes back to the server's choice.
  const languages = [...document.querySelectorAll("[data-language-choice]")];
  const languageMessage = document.querySelector("[data-language-message]");
  const pressLanguage = (choice) => {
    for (const button of languages) {
      button.setAttribute("aria-pressed", String(button.dataset.languageChoice === choice));
    }
  };
  const spoken = document.documentElement.lang;
  for (const button of languages) {
    button.addEventListener("click", async () => {
      const want = button.dataset.languageChoice;
      if (want === spoken) return;
      pressLanguage(want);
      languageMessage.textContent = "";
      try {
        const response = await fetch("/api/settings", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ language: want }),
        });
        if (!response.ok) throw new Error(String(response.status));
        location.reload();
      } catch (error) {
        pressLanguage(spoken);
        languageMessage.textContent = jfText("not_saved");
      }
    });
  }

  for (const link of document.querySelectorAll("[data-view-choice]")) {
    link.addEventListener("click", () => remember("jf_view", link.dataset.viewChoice));
  }
})();

// Apply details (docs/plan-one-tap-apply.md): the three texts in one POST.
(() => {
  const form = document.querySelector("[data-apply-details]");
  if (!form) return;
  const message = form.querySelector("[data-apply-message]");
  // The two switches set their hidden field; the start's switch shows its one box.
  const pick = (attribute, name, after) => {
    for (const button of form.querySelectorAll(`[${attribute}]`)) {
      button.addEventListener("click", () => {
        for (const other of form.querySelectorAll(`[${attribute}]`)) {
          other.setAttribute("aria-pressed", String(other === button));
        }
        const value = button.getAttribute(attribute);
        form.elements[name].value = value;
        if (after) after(value);
      });
    }
  };
  pick("data-salary-mode", "apply_salary_mode");
  pick("data-start-mode", "apply_start_mode", (mode) => {
    for (const box of form.querySelectorAll("[data-start-for]")) {
      box.hidden = box.dataset.startFor !== mode;
    }
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    const data = Object.fromEntries(new FormData(form));
    data.apply_start_weeks = Number(data.apply_start_weeks || 0);
    data.apply_start_date = data.apply_start_date || null;
    try {
      const response = await fetch("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
      });
      const answer = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(answer.detail || jfText("save_failed", { status: response.status }));
      }
      message.textContent = jfText("saved");
    } catch (error) {
      message.textContent = error instanceof TypeError ? jfText("offline") : error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
