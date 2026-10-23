// The Feed's decisions: the detail dialog a tap opens, the decision bars (under the
// cards and in the dialog), Undo and the "to decide" count. A job is any element with
// data-posting-id and a <template class="job-detail"> inside; in Cards the first card
// in the stack is the one the bar under it decides. swipe.js (the drag) calls
// jfFeed.decide() and jfFeed.open(). The server ranks the job again and stores the
// snapshot; all we send is which job and which way.
window.jfFeed = (() => {
  const view = document.querySelector(".detail-view");
  if (!view) return null;
  const content = view.querySelector(".detail-content");
  const stack = document.querySelector(".jf-stack");
  const errorLine = document.querySelector(".swipe-error");
  const doneLine = document.querySelector("[data-done]");
  const countLine = document.querySelector("[data-to-decide]");
  const LEAVE_MS = 200; // the fly-out (or the fade, with reduced motion) in app.css
  let last = null; // { item, parent, next, decisionId } of the latest decision
  let busy = false;
  let shown = null; // the job the dialog shows

  const top = () => (stack ? stack.querySelector(".jf-card") : null);
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));

  function showError(text) {
    errorLine.textContent = text;
    errorLine.hidden = !text;
  }

  // The buttons and the done line follow what is left; only the top card is focusable.
  function refresh() {
    const first = top();
    for (const button of document.querySelectorAll("[data-decide]")) {
      if (!view.contains(button)) button.disabled = !first;
    }
    for (const button of document.querySelectorAll("[data-undo]")) {
      button.disabled = !last;
    }
    if (stack) {
      for (const card of stack.querySelectorAll(".jf-card")) {
        card.tabIndex = card === first ? 0 : -1;
      }
    }
    if (doneLine) doneLine.hidden = Boolean(first);
  }

  function count(by) {
    if (!countLine) return;
    const n = Number(countLine.dataset.toDecide) + by;
    countLine.dataset.toDecide = String(n);
    countLine.textContent = jfTextN("to_decide", n);
  }

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(data.detail || jfText("save_failed", { status: response.status }));
    }
    return data;
  }

  function settle(item) {
    item.style.transform = "";
    delete item.dataset.leave;
    delete item.dataset.drag;
  }

  async function decide(item, swipe) {
    if (busy) return;
    busy = true;
    showError("");
    item.style.transform = ""; // from where the drag left it, app.css takes it off
    item.dataset.leave = swipe;
    const parent = item.parentNode;
    const next = item.nextSibling;
    try {
      const [data] = await Promise.all([
        post("/decisions", { posting_id: Number(item.dataset.postingId), swipe }),
        wait(LEAVE_MS),
      ]);
      item.remove();
      settle(item);
      last = { item, parent, next, decisionId: data.decision_id };
      count(-1);
    } catch (error) {
      settle(item);
      showError(error.message || jfText("offline"));
    } finally {
      busy = false;
      refresh();
    }
  }

  async function undo() {
    if (busy || !last) return;
    busy = true;
    showError("");
    try {
      await post(`/decisions/${last.decisionId}/undo`);
      last.parent.insertBefore(last.item, last.next);
      last = null;
      count(1);
    } catch (error) {
      showError(error.message || jfText("offline"));
    } finally {
      busy = false;
      refresh();
    }
  }

  function open(item) {
    const template = item.querySelector("template.job-detail");
    content.replaceChildren(template.content.cloneNode(true));
    shown = item;
    view.showModal(); // closes on Esc and, in Chrome on Android, on the back gesture
    content.querySelector(".jf-detail__body").scrollTop = 0;
  }

  for (const button of document.querySelectorAll("[data-decide]")) {
    button.addEventListener("click", () => {
      const inView = view.contains(button);
      const item = inView ? shown : top();
      if (inView) view.close();
      if (item) decide(item, button.dataset.decide);
    });
  }
  for (const button of document.querySelectorAll("[data-undo]")) {
    button.addEventListener("click", undo);
  }

  document.addEventListener("keydown", (event) => {
    const item = event.target.closest("[data-posting-id]");
    if (item && !view.open && (event.key === "Enter" || event.key === " ")) {
      event.preventDefault();
      open(item);
    }
  });
  view.addEventListener("click", (event) => {
    // The back button, or a tap on the backdrop.
    if (event.target === view || event.target.closest("[data-close]")) view.close();
  });
  view.addEventListener("close", () => {
    shown = null;
  });

  refresh();
  return { decide, open, top };
})();
