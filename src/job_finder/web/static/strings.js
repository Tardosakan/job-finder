// The app's words for the scripts, from the same catalogue as the pages
// (web/strings/en.toml, the [js] table; base.html puts them in #jf-strings).
// jfText("save_failed", { status: 500 }) → "Couldn't save (500)".
// jfTextN("to_decide", 3) → "3 to decide": the plural form, as strings.tn() picks it.
"use strict";

window.jfText = (() => {
  const texts = JSON.parse(document.getElementById("jf-strings").textContent);
  return (key, values = {}) =>
    texts[key].replace(/\{(\w+)\}/g, (_, name) => String(values[name]));
})();

window.jfTextN = (key, n, values = {}) =>
  jfText(`${key}.${n === 1 ? "one" : "other"}`, { ...values, n });
