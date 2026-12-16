// The Feed's decisions: the detail dialog a tap opens, the decision bars (under the
// cards and in the dialog), Undo and the "to decide" count. A job is any element with
// data-posting-id and a <template class="job-detail"> inside: a card or a List row
// (list.js opens a row); in Cards the first card in the stack is the one the bar under
// it decides. swipe.js (the drag) calls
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
  // List only: "Liked" / "Passed" with Undo after a decision, for NOTICE_MS (as on
  // Android); with no job left it stays, being the only Undo on the page.
  const notice = document.querySelector("[data-notice]");
  const noticeText = notice ? notice.querySelector("[data-notice-text]") : null;
  const NOTICE_MS = 4000;
  let noticeTimer = 0;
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
    // Done when no job is left: a card in the stack or a row in the list.
    if (doneLine) doneLine.hidden = Boolean(document.querySelector("main [data-posting-id]"));
  }

  function say(swipe) {
    if (!notice) return;
    clearTimeout(noticeTimer);
    noticeText.textContent = swipe === "like" ? jfText("liked") : jfText("passed");
    notice.hidden = false;
    if (document.querySelector("main [data-posting-id]")) {
      noticeTimer = setTimeout(hush, NOTICE_MS);
    }
  }

  function hush() {
    if (!notice) return;
    clearTimeout(noticeTimer);
    notice.hidden = true;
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

  // The next job shows as soon as this one has left, without waiting for the server
  // (over Tailscale a save can take a second); if the save fails, it comes back.
  async function decide(item, swipe) {
    if (busy) {
      settle(item); // the previous save is still running: spring back, try again
      return;
    }
    busy = true;
    showError("");
    item.style.transform = ""; // from where the drag left it, app.css takes it off
    item.dataset.leave = swipe;
    const parent = item.parentNode;
    const next = item.nextSibling;
    const saved = post("/decisions", {
      posting_id: Number(item.dataset.postingId),
      swipe,
    }).then(
      (data) => ({ data }),
      (error) => ({ error }),
    );
    await wait(LEAVE_MS);
    item.remove();
    settle(item);
    count(-1);
    refresh();
    const { data, error } = await saved;
    if (error) {
      parent.insertBefore(item, next);
      count(1);
      // The earlier decision's message stays: its Undo still takes that one back.
      showError(error instanceof TypeError ? jfText("offline") : error.message);
    } else {
      last = { item, parent, next, decisionId: data.decision_id };
      say(swipe);
    }
    busy = false;
    refresh();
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
      hush();
    } catch (error) {
      showError(error instanceof TypeError ? jfText("offline") : error.message);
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
