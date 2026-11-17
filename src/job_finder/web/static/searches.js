// Me → My searches: add a profession.hu keyword (and its pages) or remove one. Each
// change posts JSON and redraws the list from the answer (SearchesOut); a refusal shows
// the server's own words under the form.
"use strict";

(() => {
  const root = document.querySelector("[data-searches]");
  if (!root) return;
  const list = root.querySelector("[data-searches-list]");
  const empty = root.querySelector("[data-searches-empty]");
  const chip = root.querySelector("[data-search-chip]");
  const form = root.querySelector("[data-search-add]");
  const message = root.querySelector("[data-searches-message]");
  const next = root.querySelector("[data-searches-next]");
  const pageChoices = root.querySelectorAll("[data-pages-choice]");

  const post = async (url, body) => {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || jfText("save_failed", { status: response.status }));
    }
    return data;
  };

  const showError = (error) => {
    message.textContent = error instanceof TypeError ? jfText("offline") : error.message;
  };

  const draw = (state) => {
    list.replaceChildren(
      ...state.searches.map((search) => {
        const item = chip.content.firstElementChild.cloneNode(true);
        const button = item.querySelector("button");
        button.dataset.removeSearch = String(search.id);
        button.setAttribute(
          "aria-label",
          button.getAttribute("aria-label").replace("{keyword}", search.keyword),
        );
        button.querySelector("span").textContent = search.keyword;
        return item;
      }),
    );
    empty.hidden = state.searches.length > 0;
  };

  for (const button of pageChoices) {
    button.addEventListener("click", () => {
      for (const other of pageChoices) {
        other.setAttribute("aria-pressed", String(other === button));
      }
    });
  }
  const pages = () =>
    Number([...pageChoices].find((b) => b.getAttribute("aria-pressed") === "true").dataset.pagesChoice);

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const field = form.elements.keyword;
    const button = form.querySelector("button[type=submit]");
    button.disabled = true;
    message.textContent = "";
    try {
      draw(await post("/api/searches", { keyword: field.value, pages: pages() }));
      field.value = "";
      next.hidden = false;
    } catch (error) {
      showError(error);
    } finally {
      button.disabled = false;
    }
  });

  list.addEventListener("click", async (event) => {
    const button = event.target.closest("[data-remove-search]");
    if (!button) return;
    button.disabled = true;
    message.textContent = "";
    try {
      draw(await post(`/api/searches/${button.dataset.removeSearch}/remove`, {}));
    } catch (error) {
      showError(error);
      button.disabled = false;
    }
  });
})();
